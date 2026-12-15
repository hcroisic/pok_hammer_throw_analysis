"""Pose synthétique à réponse connue, partagée par les tests de `hammer.analysis` (T07g) et de
l'API (T10). Aucune vraie vidéo.

Scénario (temps en secondes, R8) : 3 tours de 0,80 s, points bas des mains en
0,4167 / 1,2167 / 2,0167 / 2,8167 s, levers du pied droit 0,25 s après chaque point bas
d'ouverture, appuis de 0,333 s ; poignets sur un cercle de 0,50 m à 1,25 tr/s dans le plan
horizontal (vitesse attendue 2π·0,5·1,25 ≈ 3,93 m/s).
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from hammer.analysis import LoadedPose
from hammer.pipeline.pose import PoseSequence

N_LANDMARKS = 33
IMAGE_SIZE = (432, 320)
TIBIA_PX = 50.0
GROUND_PX = 300.0
LOW_POINTS_S = (0.4167, 1.2167, 2.0167, 2.8167)
LIFTS_S = ((0.6667, 1.0), (1.4667, 1.8), (2.2667, 2.6))
RADIUS_M = 0.50
TURNS_PER_S = 1.25


def bump(t: NDArray[np.float64], start_s: float, end_s: float) -> NDArray[np.float64]:
    inside = (t >= start_s) & (t <= end_s)
    out = np.zeros_like(t)
    out[inside] = np.sin(np.pi * (t[inside] - start_s) / (end_s - start_s))
    return out


def synthetic_pose(
    fps: float,
    *,
    duration_s: float = 3.3,
    low_points_s: tuple[float, ...] = LOW_POINTS_S,
    wrist_gap_s: tuple[float, float] | None = None,
) -> PoseSequence:
    n = int(round(duration_s * fps))
    t = np.arange(n, dtype=np.float64) / fps
    image = np.full((n, N_LANDMARKS, 3), 0.5)
    width, height = IMAGE_SIZE
    image[:, [25, 26], 1] = (GROUND_PX - TIBIA_PX) / height  # genoux
    image[:, [27, 28, 29, 30, 31, 32], 1] = GROUND_PX / height  # chevilles, talons, pointes
    image[:, [25, 27, 29, 31], 0] = 0.45  # jambe gauche
    image[:, [26, 28, 30, 32], 0] = 0.55  # jambe droite
    image[:, [11, 15, 23], 0] = 0.47
    image[:, [12, 16, 24], 0] = 0.53
    image[:, [11, 12], 1] = 0.30
    image[:, [23, 24], 1] = 0.55
    image[:, [15, 16], 1] = 0.55
    for c in low_points_s:  # points bas des mains (+y en image)
        image[:, [15, 16], 1] += (25.0 / height) * bump(t, c - 0.146, c + 0.146)[:, None]
    for a, b in LIFTS_S:  # levers du pied droit (talon et pointe)
        image[:, [30, 32], 1] -= (25.0 / height) * bump(t, a, b)[:, None]

    world = np.zeros((n, N_LANDMARKS, 3))
    world[:, 23] = (-0.12, 0.0, 0.0)
    world[:, 24] = (0.12, 0.0, 0.0)
    world[:, 11] = (-0.18, -0.45, 0.0)
    world[:, 12] = (0.18, -0.45, 0.0)
    theta = 2.0 * np.pi * TURNS_PER_S * t
    radial = np.stack([np.cos(theta), np.zeros(n), np.sin(theta)], axis=1)
    centre = np.array([0.0, -0.45, 0.0])
    world[:, 15] = centre + (RADIUS_M - 0.05) * radial
    world[:, 16] = centre + (RADIUS_M + 0.05) * radial
    for lm, x in ((25, -0.10), (26, 0.10), (27, -0.10), (28, 0.10)):
        world[:, lm] = (x, 0.45 if lm < 27 else 0.85, 0.0)
    for lm, x in ((29, -0.10), (30, 0.10), (31, -0.10), (32, 0.10)):
        world[:, lm] = (x, 0.90, 0.05 if lm > 30 else -0.05)
    vis = np.ones((n, N_LANDMARKS))
    if wrist_gap_s is not None:
        gap = (t >= wrist_gap_s[0]) & (t <= wrist_gap_s[1])
        vis[gap, 15] = 0.0
    return PoseSequence(world, image, vis, t)


def loader(pose: PoseSequence) -> Callable[[Path, float], LoadedPose]:
    def load(_video: Path, _fps: float) -> LoadedPose:
        return LoadedPose(pose, IMAGE_SIZE, from_cache=False)

    return load


PoseLoader = Callable[[Path, float], LoadedPose]


def fake_pose_loader(_video: Path, capture_fps: float) -> LoadedPose:
    """Pose synthétique à la cadence déclarée, quelle que soit la vidéo (évite MediaPipe, T10)."""
    return LoadedPose(synthetic_pose(capture_fps), IMAGE_SIZE, from_cache=False)
