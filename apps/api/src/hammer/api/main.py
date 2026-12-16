"""Application FastAPI (T10). Lancer avec `make dev` (http://localhost:8000/docs).

`hammer.api` orchestre seulement : réception de la vidéo (`uploads`), métadonnées (`store`),
tâche de fond (`worker`) qui appelle `hammer.analysis.run_analysis`. Contrat : cadrage §7.2.
"""

import json
import logging
import shutil
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

import anyio
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from hammer import __version__
from hammer.analysis import IMPRECISE_BELOW_FPS, uuid7
from hammer.api import worker
from hammer.api.settings import Settings
from hammer.api.store import AnalysisStore
from hammer.api.uploads import UploadRejected, check_video, save_upload, stored_name
from hammer.api.worker import PoseLoader
from hammer.pipeline import config as pipeline_config

log = logging.getLogger("hammer.api")
MAX_CAPTURE_FPS = 1000.0
# `Content-Length` d'un formulaire compte aussi les autres champs et les séparateurs : le contrôle
# précoce garde cette marge ; la limite exacte est appliquée à la copie (relecture T10, M3).
FORM_OVERHEAD_BYTES = 64 * 1024
# Extensions stockées par `uploads.stored_name` (R7) → type servi par `GET /analyses/{id}/video`.
VIDEO_MEDIA_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime"}


class _StderrHandler(logging.Handler):
    """Écrit sur le `sys.stderr` courant (celui d'uvicorn, ou celui capturé par pytest)."""

    def emit(self, record: logging.LogRecord) -> None:
        print(self.format(record), file=sys.stderr)


def _configure_logging(level: str) -> None:
    """uvicorn ne configure que ses loggers : `hammer.api` reçoit son propre handler (§8)."""
    log.setLevel(level.upper())
    log.propagate = False
    if not any(isinstance(h, _StderrHandler) for h in log.handlers):
        handler = _StderrHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(handler)


def _pipeline_params() -> dict[str, Any]:
    """Seuils du pipeline au moment de l'analyse (colonne `params`, §7.3)."""
    return {
        name: value
        for name, value in vars(pipeline_config).items()
        if name.isupper() and isinstance(value, int | float | str | bool)
    }


def _canonical_id(analysis_id: str) -> str:
    """404 pour tout id qui n'est pas un UUID ; les chemins sont construits depuis l'id stocké."""
    try:
        return str(UUID(analysis_id))
    except ValueError:
        raise HTTPException(404, "Analyse introuvable") from None


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def _duration_s(row: dict[str, Any]) -> float | None:
    frames = row["frames"]
    return None if frames is None else _round(frames / row["capture_fps"])


def _pending_body(row: dict[str, Any]) -> dict[str, Any]:
    """Corps de `GET /analyses/{id}` tant que l'analyse n'est pas `done` (lu dans SQLite)."""
    return {
        "id": row["id"],
        "status": row["status"],
        "progress": row["progress"],
        "video": {
            "captureFps": row["capture_fps"],
            "fileFps": _round(row["file_fps"]),
            "frames": row["frames"],
            "durationS": _duration_s(row),
        },
        "handedness": row["handedness"],
        "kpis": None,
        "turns": [],
        "quality": None,
        "error": row["error"],
    }


def create_app(settings: Settings | None = None, pose_loader: PoseLoader | None = None) -> FastAPI:
    """Application configurée. `pose_loader` remplace MediaPipe dans les tests."""
    cfg = settings if settings is not None else Settings.from_env()
    store = AnalysisStore(cfg.database_path)
    queue: dict[str, anyio.CapacityLimiter] = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        _configure_logging(cfg.log_level)  # au démarrage, pas à l'import (relecture T10, B5)
        queue["limiter"] = anyio.CapacityLimiter(1)  # une analyse à la fois (§7.1)
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        store.init_db()
        interrupted = store.fail_interrupted()
        if interrupted:
            log.warning("%d analyse(s) interrompue(s) marquée(s) failed", interrupted)
        yield

    app = FastAPI(title="POK marteau", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.front_origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["*"],
        expose_headers=["Location"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_400(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """Contrat §7.2 : une entrée invalide est un 400 (et non le 422 de FastAPI)."""
        detail = [
            {"field": str(err["loc"][-1]) if err.get("loc") else None, "message": err["msg"]}
            for err in exc.errors()
        ]
        return JSONResponse(status_code=400, content={"detail": detail})

    @app.get("/health")
    def health() -> dict[str, str]:
        """Sonde de vie : sert au front et à Docker Compose."""
        return {"status": "ok", "version": __version__}

    @app.post("/analyses", status_code=202)
    async def create_analysis(
        background: BackgroundTasks,
        request: Request,
        video: Annotated[UploadFile, File()],
        capture_fps: Annotated[float, Form(alias="captureFps", gt=0, le=MAX_CAPTURE_FPS)],
        handedness: Annotated[Literal["right", "left"], Form()] = "right",
    ) -> JSONResponse:
        if handedness != "right":
            raise HTTPException(400, "Lanceur gaucher pas encore pris en charge")
        declared = request.headers.get("content-length")
        too_big = cfg.max_upload_bytes + FORM_OVERHEAD_BYTES
        if declared is not None and declared.isdigit() and int(declared) > too_big:
            limit_mb = cfg.max_upload_bytes / (1024 * 1024)
            raise HTTPException(413, f"Fichier trop lourd (au plus {limit_mb:g} Mo)")

        analysis_id = str(uuid7())
        folder = cfg.data_dir / analysis_id
        try:
            name = stored_name(video.filename)
        except UploadRejected as exc:
            raise HTTPException(exc.status_code, exc.detail) from None
        folder.mkdir(parents=True, exist_ok=False)  # hors du `try` : jamais le dossier d'un autre
        try:
            try:
                await save_upload(video, folder / name, cfg.max_upload_bytes)
            finally:
                await video.close()
            # OpenCV et SQLite bloquent : hors de la boucle d'événements (relecture T10, B4).
            info = await run_in_threadpool(
                check_video, folder / name, capture_fps, cfg.max_real_duration_s
            )
            await run_in_threadpool(
                store.create,
                analysis_id,
                f"{analysis_id}/{name}",
                capture_fps,
                info.file_fps,
                info.frames,
                handedness,
                {**_pipeline_params(), "impreciseBelowFps": IMPRECISE_BELOW_FPS},
            )
        except UploadRejected as exc:
            shutil.rmtree(folder, ignore_errors=True)
            raise HTTPException(exc.status_code, exc.detail) from None
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

        background.add_task(
            worker.process_queued, queue["limiter"], analysis_id, cfg, store, pose_loader
        )
        return JSONResponse(
            status_code=202,
            content={"id": analysis_id, "status": "queued"},
            headers={"Location": f"/analyses/{analysis_id}"},
        )

    @app.get("/analyses")
    def list_analyses(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": row["id"],
                "status": row["status"],
                "createdAt": row["created_at"],
                "durationS": _duration_s(row),
            }
            for row in store.list_recent(limit)
        ]

    def _row(analysis_id: str) -> dict[str, Any]:
        row = store.get(_canonical_id(analysis_id))
        if row is None:
            raise HTTPException(404, "Analyse introuvable")
        return row

    def _result_file(analysis_id: str, name: str) -> Path:
        row = _row(analysis_id)
        if row["status"] != "done":
            raise HTTPException(409, f"Analyse pas terminée (statut : {row['status']})")
        path = cfg.data_dir / row["id"] / name
        if not path.is_file():
            raise HTTPException(500, "Résultats de l'analyse introuvables")
        return path

    @app.get("/analyses/{analysis_id}")
    def get_analysis(analysis_id: str) -> Any:
        row = _row(analysis_id)
        if row["status"] != "done":
            return _pending_body(row)
        path = _result_file(analysis_id, "summary.json")
        return json.loads(path.read_text(encoding="utf-8"))

    @app.get("/analyses/{analysis_id}/series")
    def get_series(analysis_id: str) -> FileResponse:
        return FileResponse(_result_file(analysis_id, "series.json"), media_type="application/json")

    @app.get("/analyses/{analysis_id}/landmarks")
    def get_landmarks(analysis_id: str) -> FileResponse:
        path = _result_file(analysis_id, "landmarks.json")
        return FileResponse(path, media_type="application/json")

    @app.get("/analyses/{analysis_id}/video")
    def get_video(analysis_id: str) -> FileResponse:
        """Vidéo envoyée, pour le squelette (T12). Quel que soit le statut : elle existe dès
        l'envoi et reste après un échec. `FileResponse` gère `Range` (206, ou 416 hors du
        fichier), dont le lecteur du navigateur a besoin pour sauter dans la vidéo."""
        row = _row(analysis_id)
        # Chemin rebâti depuis l'id stocké et le seul nom de fichier (jamais un chemin reçu).
        name = Path(row["video_path"]).name
        path = cfg.data_dir / row["id"] / name
        if not path.is_file():
            raise HTTPException(404, "Vidéo introuvable")
        media_type = VIDEO_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
        return FileResponse(path, media_type=media_type)

    return app


app = create_app()
