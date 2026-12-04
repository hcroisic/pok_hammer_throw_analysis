from pathlib import Path

import cv2
import numpy as np
import pytest

SYNTHETIC_FRAMES = 30
SYNTHETIC_FPS = 30.0


@pytest.fixture
def synthetic_video(tmp_path: Path) -> Path:
    """Vidéo synthétique : 30 images grises 64×48 à 30 i/s (MJPG, .avi). Aucune vraie vidéo."""
    path = tmp_path / "synthetic.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"MJPG"), SYNTHETIC_FPS, (64, 48))
    assert writer.isOpened()
    for i in range(SYNTHETIC_FRAMES):
        writer.write(np.full((48, 64, 3), i * 8, dtype=np.uint8))
    writer.release()
    return path
