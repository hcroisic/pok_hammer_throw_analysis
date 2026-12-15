"""Cinématique des mains (§6.3) et rayon des bras (§6.4) — T07f."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.signal import savgol_filter

from hammer.pipeline.config import (
    HAND_SPEED_POLYORDER,
    HAND_SPEED_WINDOW_S,
    TURN_MIN_RELIABLE_RATIO,
)

LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_WRIST, RIGHT_WRIST = 15, 16


@dataclass(frozen=True)
class HandSpeed:
    """Série temporelle de vitesse des mains, fiabilité et source par image."""

    speed_mps: NDArray[np.float64]
    reliable: NDArray[np.bool_]
    wrist_source: NDArray[np.str_]


@dataclass(frozen=True)
class TurnSpeedSummary:
    """Synthèse de vitesse maximale sur un intervalle de tour `[start_frame, end_frame]`."""

    v_max_mps: float | None
    t_v_max_s: float | None
    low_confidence: bool


def _landmark_interp_mask(
    interpolated: NDArray[np.bool_], landmark_idx: int, n_frames: int
) -> NDArray[np.bool_]:
    """Extrait un masque booléen 1D `(n_frames,)` pour un repère (masque 2D ou 3D)."""
    arr = np.asarray(interpolated)
    if arr.dtype != np.bool_:
        return np.zeros(n_frames, dtype=bool)
    if arr.ndim == 3:
        return np.any(arr[:, landmark_idx, :], axis=1).reshape(n_frames)
    if arr.ndim == 2:
        return arr[:, landmark_idx].reshape(n_frames)
    raise ValueError(f"Forme inattendue pour interpolated : {arr.shape}")


def _odd_window_length(fps: float, window_s: float = HAND_SPEED_WINDOW_S) -> int:
    """Convertit une durée en secondes en longueur de fenêtre impaire (>= polyorder + 2)."""
    n = int(round(window_s * fps))
    n += 1 - n % 2
    return max(n, HAND_SPEED_POLYORDER + 2)


def _contiguous_true_runs(mask: NDArray[np.bool_]) -> list[tuple[int, int]]:
    """Renvoie les paires `(start, end)` (borne `end` exclue) des plages contiguës `True`."""
    padded = np.concatenate(([False], mask, [False]))
    starts = np.flatnonzero(padded[1:] & ~padded[:-1])
    ends = np.flatnonzero(~padded[1:] & padded[:-1])
    return [(int(s), int(e)) for s, e in zip(starts, ends, strict=True)]


def _estimate_fps(timestamps: NDArray[np.float64]) -> float:
    """Estime la cadence d'acquisition à partir des horodatages en secondes."""
    if timestamps.size < 2:
        raise ValueError("Impossible d'estimer la cadence : moins de 2 horodatages.")
    diffs = np.diff(timestamps)
    valid = diffs[np.isfinite(diffs) & (diffs > 0.0)]
    if valid.size == 0:
        raise ValueError("Impossible d'estimer la cadence : deltas temporels invalides.")
    return float(1.0 / np.median(valid))


def _savgol_segment_speed(
    pts: NDArray[np.float64],
    seg_t: NDArray[np.float64],
    win_len: int,
) -> NDArray[np.float64] | None:
    """Calcule la norme de dérivée Savitzky-Golay sur un segment contigu de longueur >= win_len."""
    seg_len = pts.shape[0]
    if seg_len < win_len or seg_t.size < 2:
        return None
    dt = float(np.median(np.diff(seg_t)))
    if not np.isfinite(dt) or dt <= 0.0:
        return None
    deriv = savgol_filter(
        pts,
        window_length=win_len,
        polyorder=HAND_SPEED_POLYORDER,
        deriv=1,
        delta=dt,
        axis=0,
        mode="interp",
    )
    out = np.full(seg_len, np.nan, dtype=np.float64)
    half_win = win_len // 2
    if half_win < seg_len - half_win:
        out[half_win : seg_len - half_win] = np.linalg.norm(
            deriv[half_win : seg_len - half_win], axis=1
        )
    return out


def hand_speed(
    positions: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    interpolated: NDArray[np.bool_],
) -> HandSpeed:
    """Calcule la vitesse des mains `v(t)` par filtre de Savitzky-Golay (fenêtre 0,10 s).

    - Quand les deux poignets sont valides (finis et non interpolés) : vitesse de `P_m`,
      `wrist_source = "both"`, et trames intérieures marquées `reliable = True`.
    - Quand un seul poignet est valide : vitesse de ce poignet sur ses propres segments,
      `wrist_source = "left"` ou `"right"`, et `reliable = False` (décision provisoire Q1).
    """
    n_frames = timestamps.shape[0]
    speed = np.full(n_frames, np.nan, dtype=np.float64)
    reliable = np.zeros(n_frames, dtype=bool)
    wrist_source = np.full(n_frames, "none", dtype="<U5")
    if n_frames == 0:
        return HandSpeed(speed_mps=speed, reliable=reliable, wrist_source=wrist_source)

    lw = np.asarray(positions[:, LEFT_WRIST, :], dtype=np.float64)
    rw = np.asarray(positions[:, RIGHT_WRIST, :], dtype=np.float64)
    lw_interp = _landmark_interp_mask(interpolated, LEFT_WRIST, n_frames)
    rw_interp = _landmark_interp_mask(interpolated, RIGHT_WRIST, n_frames)

    lw_valid = np.all(np.isfinite(lw), axis=1) & ~lw_interp
    rw_valid = np.all(np.isfinite(rw), axis=1) & ~rw_interp
    both_valid = lw_valid & rw_valid
    only_left = lw_valid & ~rw_valid
    only_right = rw_valid & ~lw_valid

    wrist_source[both_valid] = "both"
    wrist_source[only_left] = "left"
    wrist_source[only_right] = "right"

    fps = _estimate_fps(timestamps)
    win_len = _odd_window_length(fps, HAND_SPEED_WINDOW_S)

    p_m = 0.5 * (lw + rw)
    for start, end in _contiguous_true_runs(both_valid):
        seg_speed = _savgol_segment_speed(p_m[start:end], timestamps[start:end], win_len)
        if seg_speed is None:
            continue
        finite = np.isfinite(seg_speed)
        idxs = np.flatnonzero(finite) + start
        speed[idxs] = seg_speed[finite]
        reliable[idxs] = True

    for mask, label, pts in (
        (only_left, "left", lw),
        (only_right, "right", rw),
    ):
        for start, end in _contiguous_true_runs(mask):
            seg_speed = _savgol_segment_speed(pts[start:end], timestamps[start:end], win_len)
            if seg_speed is None:
                continue
            finite = np.isfinite(seg_speed) & (wrist_source[start:end] == label)
            idxs = np.flatnonzero(finite) + start
            speed[idxs] = seg_speed[finite]
            # Un seul poignet n'est jamais compté comme fiable (décision Q1 / H13).
            reliable[idxs] = False

    return HandSpeed(speed_mps=speed, reliable=reliable, wrist_source=wrist_source)


def arm_radius(
    positions: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    interpolated: NDArray[np.bool_],
) -> NDArray[np.float64]:
    """Calcule `R_bras(t) = ||P_m(t) - 0.5 * (P_11(t) + P_12(t))||` sur les images fiables.

    Toute image où un poignet (`15`, `16`) ou une épaule (`11`, `12`) est `NaN` ou
    marqué `interpolated` reçoit `NaN`.
    """
    del timestamps
    n_frames = positions.shape[0]
    radius = np.full(n_frames, np.nan, dtype=np.float64)
    if n_frames == 0:
        return radius

    lw = np.asarray(positions[:, LEFT_WRIST, :], dtype=np.float64)
    rw = np.asarray(positions[:, RIGHT_WRIST, :], dtype=np.float64)
    ls = np.asarray(positions[:, LEFT_SHOULDER, :], dtype=np.float64)
    rs = np.asarray(positions[:, RIGHT_SHOULDER, :], dtype=np.float64)

    valid = (
        np.all(np.isfinite(lw), axis=1)
        & np.all(np.isfinite(rw), axis=1)
        & np.all(np.isfinite(ls), axis=1)
        & np.all(np.isfinite(rs), axis=1)
        & ~_landmark_interp_mask(interpolated, LEFT_WRIST, n_frames)
        & ~_landmark_interp_mask(interpolated, RIGHT_WRIST, n_frames)
        & ~_landmark_interp_mask(interpolated, LEFT_SHOULDER, n_frames)
        & ~_landmark_interp_mask(interpolated, RIGHT_SHOULDER, n_frames)
    )

    p_m = 0.5 * (lw[valid] + rw[valid])
    s_mid = 0.5 * (ls[valid] + rs[valid])
    radius[valid] = np.linalg.norm(p_m - s_mid, axis=1)
    return radius


def turn_speed_summary(
    speed: HandSpeed,
    timestamps: NDArray[np.float64],
    start_frame: int,
    end_frame: int,
) -> TurnSpeedSummary:
    """Synthétise `(v_max_mps, t_v_max_s, low_confidence)` sur `[start_frame, end_frame]`."""
    n_frames = speed.speed_mps.shape[0]
    s = max(0, start_frame)
    e = min(n_frames - 1, end_frame)
    if n_frames == 0 or s > e:
        return TurnSpeedSummary(v_max_mps=None, t_v_max_s=None, low_confidence=True)

    win_speed = speed.speed_mps[s : e + 1]
    win_reliable = speed.reliable[s : e + 1]
    reliable_ratio = float(np.mean(win_reliable))
    low_confidence = reliable_ratio < TURN_MIN_RELIABLE_RATIO

    finite_mask = np.isfinite(win_speed)
    if not np.any(finite_mask):
        return TurnSpeedSummary(
            v_max_mps=None,
            t_v_max_s=None,
            low_confidence=low_confidence,
        )

    finite_indices = np.flatnonzero(finite_mask)
    best_rel_idx = int(finite_indices[int(np.argmax(win_speed[finite_indices]))])
    abs_idx = s + best_rel_idx
    return TurnSpeedSummary(
        v_max_mps=float(speed.speed_mps[abs_idx]),
        t_v_max_s=float(timestamps[abs_idx]),
        low_confidence=low_confidence,
    )
