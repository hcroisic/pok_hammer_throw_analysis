"""Métadonnées des analyses dans SQLite (T10, cadrage §7.3), sans ORM.

Une connexion par appel : la tâche de fond tourne dans un autre thread que les requêtes. Chaque
transition de statut est gardée par `WHERE status = <précédent>` : R4, un seul statut à la fois,
sans retour en arrière (`queued` → `processing` → `done` | `failed`).
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id           TEXT PRIMARY KEY,
    status       TEXT NOT NULL CHECK (status IN ('queued', 'processing', 'done', 'failed')),
    progress     REAL NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    started_at   TEXT,
    finished_at  TEXT,
    video_path   TEXT NOT NULL,
    capture_fps  REAL NOT NULL,
    file_fps     REAL,
    frames       INTEGER,
    handedness   TEXT NOT NULL,
    params       TEXT,
    kpis         TEXT,
    quality      TEXT,
    error        TEXT
);
CREATE INDEX IF NOT EXISTS idx_analyses_created_at ON analyses (created_at);
"""

INTERRUPTED = "analyse interrompue par un redémarrage du serveur ; relance l'envoi"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class AnalysisStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as con:
            con.row_factory = sqlite3.Row
            with con:  # transaction : commit, ou rollback sur exception
                yield con

    def _update(self, sql: str, params: tuple[Any, ...]) -> int:
        with self._connect() as con:
            return con.execute(sql, params).rowcount

    def init_db(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript(_SCHEMA)

    def create(
        self,
        analysis_id: str,
        video_path: str,
        capture_fps: float,
        file_fps: float | None,
        frames: int,
        handedness: str,
        params: dict[str, Any],
    ) -> None:
        with self._connect() as con:
            con.execute(
                "INSERT INTO analyses (id, status, progress, created_at, video_path, capture_fps,"
                " file_fps, frames, handedness, params)"
                " VALUES (?, 'queued', 0, ?, ?, ?, ?, ?, ?, ?)",
                (
                    analysis_id,
                    _now(),
                    video_path,
                    capture_fps,
                    file_fps,
                    frames,
                    handedness,
                    json.dumps(params),
                ),
            )

    def get(self, analysis_id: str) -> dict[str, Any] | None:
        with self._connect() as con:
            row = con.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        return None if row is None else dict(row)

    def list_recent(self, limit: int) -> list[dict[str, Any]]:
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM analyses ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_processing(self, analysis_id: str, progress: float = 0.0) -> bool:
        return 1 == self._update(
            "UPDATE analyses SET status = 'processing', started_at = ?, progress = ?"
            " WHERE id = ? AND status = 'queued'",
            (_now(), progress, analysis_id),
        )

    def set_progress(self, analysis_id: str, progress: float) -> bool:
        return 1 == self._update(
            "UPDATE analyses SET progress = ? WHERE id = ? AND status = 'processing'",
            (progress, analysis_id),
        )

    def mark_done(self, analysis_id: str, kpis: dict[str, Any], quality: dict[str, Any]) -> bool:
        return 1 == self._update(
            "UPDATE analyses SET status = 'done', progress = 1, finished_at = ?, kpis = ?,"
            " quality = ? WHERE id = ? AND status = 'processing'",
            (_now(), json.dumps(kpis), json.dumps(quality), analysis_id),
        )

    def mark_failed(self, analysis_id: str, error: str) -> bool:
        return 1 == self._update(
            "UPDATE analyses SET status = 'failed', finished_at = ?, error = ?"
            " WHERE id = ? AND status IN ('queued', 'processing')",
            (_now(), error, analysis_id),
        )

    def fail_interrupted(self) -> int:
        """Au démarrage : les tâches de fond (en mémoire) sont mortes avec le serveur (§7.1)."""
        return self._update(
            "UPDATE analyses SET status = 'failed', finished_at = ?, error = ?"
            " WHERE status IN ('queued', 'processing')",
            (_now(), INTERRUPTED),
        )
