"""Réglages de l'API (T10), lus dans les variables d'environnement.

Pas de pydantic-settings (non déclaré) : `os.environ` suffit pour six valeurs. Docker fixe
`DATA_DIR=/app/data` (`compose.yaml`) ; en local, le défaut est le `data/` du dépôt.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from hammer.analysis import DEFAULT_DATA_DIR

MAX_UPLOAD_MB = 300  # R7
MAX_REAL_DURATION_S = 30.0  # R7, en secondes réelles (R8)
FRONT_ORIGIN = "http://localhost:5173"  # `make dev-front`
MODEL_FILE = Path("models") / "pose_landmarker_heavy.task"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    database_path: Path
    model_path: Path
    max_upload_bytes: int
    max_real_duration_s: float
    front_origin: str
    log_level: str = "info"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        data_dir = Path(env.get("DATA_DIR", str(DEFAULT_DATA_DIR))).resolve()
        database = env.get("DATABASE_PATH")
        return cls(
            data_dir=data_dir,
            database_path=Path(database) if database else data_dir / "hammer.db",
            model_path=data_dir / MODEL_FILE,
            max_upload_bytes=int(float(env.get("MAX_UPLOAD_MB", MAX_UPLOAD_MB)) * 1024 * 1024),
            max_real_duration_s=float(env.get("MAX_REAL_DURATION_S", MAX_REAL_DURATION_S)),
            front_origin=env.get("FRONT_ORIGIN", FRONT_ORIGIN),
            log_level=env.get("LOG_LEVEL", "info"),
        )
