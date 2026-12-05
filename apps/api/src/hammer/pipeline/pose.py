from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import cv2
import mediapipe as mp
import numpy as np
from numpy.typing import NDArray

from hammer.pipeline.config import MAX_CAPTURE_FPS
from hammer.video import VideoError

NUM_LANDMARKS = 33


@dataclass(frozen=True)
class PoseSequence:
    world_positions: NDArray[np.float64]
    image_positions: NDArray[np.float64]
    visibilities: NDArray[np.float64]
    timestamps: NDArray[np.float64]


class LandmarkLike(Protocol):
    @property
    def x(self) -> float: ...
    @property
    def y(self) -> float: ...
    @property
    def z(self) -> float: ...
    @property
    def visibility(self) -> float: ...


class PoseResultLike(Protocol):
    @property
    def pose_world_landmarks(self) -> Sequence[Sequence[LandmarkLike]]: ...
    @property
    def pose_landmarks(self) -> Sequence[Sequence[LandmarkLike]]: ...


class PoseDetector(Protocol):
    def detect_for_video(self, image: object, timestamp_ms: int) -> PoseResultLike: ...


def estimate_pose(
    video_path: Path,
    capture_fps: float,
    detector: PoseDetector,
) -> PoseSequence:
    """Estime la pose image par image et retourne les trajectoires alignées sur capture_fps (R8)."""
    if not (0 < capture_fps <= MAX_CAPTURE_FPS):
        raise ValueError(f"capture_fps doit être dans ]0, {MAX_CAPTURE_FPS}], reçu : {capture_fps}")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise VideoError(f"Impossible d'ouvrir la vidéo : {video_path}")

    world_frames: list[NDArray[np.float64]] = []
    image_frames: list[NDArray[np.float64]] = []
    vis_frames: list[NDArray[np.float64]] = []

    try:
        frame_idx = 0
        while True:
            ok, frame_bgr = cap.read()
            if not ok:
                break

            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
            timestamp_ms = int(frame_idx * 1000 / capture_fps)

            result = detector.detect_for_video(mp_image, timestamp_ms)

            world_pos = np.full((NUM_LANDMARKS, 3), np.nan, dtype=np.float64)
            image_pos = np.full((NUM_LANDMARKS, 3), np.nan, dtype=np.float64)
            vis = np.full((NUM_LANDMARKS,), np.nan, dtype=np.float64)

            if result.pose_world_landmarks and result.pose_landmarks:
                world_lm = result.pose_world_landmarks[0]
                image_lm = result.pose_landmarks[0]
                for j in range(NUM_LANDMARKS):
                    world_pos[j] = (world_lm[j].x, world_lm[j].y, world_lm[j].z)
                    image_pos[j] = (image_lm[j].x, image_lm[j].y, image_lm[j].z)
                    vis[j] = world_lm[j].visibility

            world_frames.append(world_pos)
            image_frames.append(image_pos)
            vis_frames.append(vis)
            frame_idx += 1
    finally:
        cap.release()

    n_frames = len(world_frames)
    if n_frames == 0:
        raise VideoError(f"Aucune image lisible dans la vidéo : {video_path}")

    return PoseSequence(
        world_positions=np.asarray(world_frames, dtype=np.float64),
        image_positions=np.asarray(image_frames, dtype=np.float64),
        visibilities=np.asarray(vis_frames, dtype=np.float64),
        timestamps=np.arange(n_frames, dtype=np.float64) / capture_fps,
    )


def create_detector(model_path: Path) -> mp.tasks.vision.PoseLandmarker:
    """Crée un détecteur MediaPipe PoseLandmarker en mode VIDEO à partir d'un fichier .task."""
    if not model_path.is_file():
        raise FileNotFoundError(f"Modèle MediaPipe introuvable : {model_path}")

    options = mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
    )
    return mp.tasks.vision.PoseLandmarker.create_from_options(options)
