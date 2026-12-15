"""T10 — réglages de l'API lus dans l'environnement (Docker : `DATA_DIR=/app/data`)."""

from pathlib import Path

from hammer.analysis import DEFAULT_DATA_DIR
from hammer.api.settings import Settings


def test_defaults_follow_r7_and_repo_data_dir() -> None:
    settings = Settings.from_env({})

    assert settings.data_dir == DEFAULT_DATA_DIR.resolve()
    assert settings.database_path == settings.data_dir / "hammer.db"
    assert settings.model_path == settings.data_dir / "models" / "pose_landmarker_heavy.task"
    assert settings.max_upload_bytes == 300 * 1024 * 1024  # R7
    assert settings.max_real_duration_s == 30.0  # R7
    assert settings.front_origin == "http://localhost:5173"


def test_environment_overrides_defaults(tmp_path: Path) -> None:
    settings = Settings.from_env(
        {
            "DATA_DIR": str(tmp_path),
            "DATABASE_PATH": str(tmp_path / "autre.db"),
            "MAX_UPLOAD_MB": "2",
            "FRONT_ORIGIN": "http://front:5173",
            "LOG_LEVEL": "warning",
        }
    )

    assert settings.data_dir == tmp_path.resolve()
    assert settings.model_path == tmp_path.resolve() / "models" / "pose_landmarker_heavy.task"
    assert settings.database_path == tmp_path / "autre.db"
    assert settings.max_upload_bytes == 2 * 1024 * 1024
    assert settings.front_origin == "http://front:5173"
    assert settings.log_level == "warning"
