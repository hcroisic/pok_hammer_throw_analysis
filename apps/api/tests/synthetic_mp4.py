"""Petit MP4 synthétique (mp4v) : un vrai conteneur ISO BMFF lisible par OpenCV. Aucune vraie
vidéo (T10)."""

from pathlib import Path

import cv2
import numpy as np

MP4_FRAMES = 40
MP4_FPS = 30.0


def write_mp4(path: Path, frames: int = MP4_FRAMES, fps: float = MP4_FPS) -> Path:
    """Écrit `frames` images grises 64×48 à `fps` i/s dans `path`."""
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"mp4v"), fps, (64, 48))
    assert writer.isOpened()
    for i in range(frames):
        writer.write(np.full((48, 64, 3), (i * 5) % 255, dtype=np.uint8))
    writer.release()
    return path
