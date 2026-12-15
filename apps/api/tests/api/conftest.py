"""Fixtures de l'API (T10) : réglages dans `tmp_path`, petit MP4 synthétique, pose factice.

Aucune vraie vidéo ni MediaPipe : la pose vient de `synthetic_pose` (3 tours connus).
"""

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from synthetic_mp4 import write_mp4
from synthetic_pose import PoseLoader, fake_pose_loader

from hammer.api.main import create_app
from hammer.api.settings import Settings


@pytest.fixture
def mp4_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_mp4(tmp_path_factory.mktemp("videos") / "lancer.mp4")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    return Settings(
        data_dir=data_dir,
        database_path=data_dir / "hammer.db",
        model_path=data_dir / "models" / "absent.task",
        max_upload_bytes=5 * 1024 * 1024,
        max_real_duration_s=30.0,
        front_origin="http://localhost:5173",
    )


@pytest.fixture
def make_client(settings: Settings) -> Iterator[Callable[[PoseLoader | None], TestClient]]:
    """Client avec lifespan (base créée, analyses interrompues marquées `failed`)."""
    opened: list[TestClient] = []

    def make(pose_loader: PoseLoader | None = fake_pose_loader) -> TestClient:
        client = TestClient(create_app(settings, pose_loader=pose_loader))
        client.__enter__()
        opened.append(client)
        return client

    yield make
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[[PoseLoader | None], TestClient]) -> TestClient:
    return make_client(fake_pose_loader)
