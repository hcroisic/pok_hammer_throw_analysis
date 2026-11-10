"""Lecture des métadonnées d'une vidéo avec le `cv2` fourni par mediapipe.

Hors pipeline : utilisé par la CLI (`hammer info`) et, plus tard, par l'API.
Unités SI (secondes). Règle R8 : la durée réelle se calcule avec la cadence de capture
déclarée, jamais avec la cadence du fichier.
"""

import math
from dataclasses import dataclass
from pathlib import Path

import cv2


class VideoError(Exception):
    """Vidéo absente ou illisible."""


@dataclass(frozen=True)
class VideoInfo:
    frames: int
    file_fps: float
    file_duration_s: float
    capture_fps: float | None
    real_duration_s: float | None


def read_video_info(path: Path, capture_fps: float | None = None) -> VideoInfo:
    """Lit images et cadence du fichier ; durée réelle si `capture_fps` est donnée."""
    if capture_fps is not None and not (math.isfinite(capture_fps) and capture_fps > 0):
        raise ValueError(f"capture_fps doit être fini et > 0, reçu {capture_fps}")
    if not path.is_file():
        raise VideoError(f"fichier introuvable : {path}")

    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise VideoError(f"vidéo illisible : {path}")
        # Estimation du conteneur (MP4/MOV) : le pipeline comptera les images réellement lues.
        raw_frames = float(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        frames = int(raw_frames) if math.isfinite(raw_frames) else 0
        file_fps = float(capture.get(cv2.CAP_PROP_FPS))
    finally:
        capture.release()

    if frames <= 0:
        raise VideoError(f"aucune image lisible : {path}")

    file_duration_s = frames / file_fps if math.isfinite(file_fps) and file_fps > 0 else math.nan
    real_duration_s = frames / capture_fps if capture_fps is not None else None
    return VideoInfo(
        frames=frames,
        file_fps=file_fps,
        file_duration_s=file_duration_s,
        capture_fps=capture_fps,
        real_duration_s=real_duration_s,
    )
