from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.signal import savgol_filter

from hammer.pipeline.config import (
    SUPPORT_FLANK_LOOKAHEAD_S,
    SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S,
    SUPPORT_GROUND_THRESHOLD_TIBIA,
    SUPPORT_HIGH_THRESHOLD_TIBIA,
    SUPPORT_LOW_THRESHOLD_TIBIA,
    SUPPORT_MIN_DOUBLE_SUPPORT_S,
    SUPPORT_MIN_DURATION_S,
    SUPPORT_PRE_LIFTOFF_WINDOW_S,
    SUPPORT_SAVGOL_WINDOW_S,
)
from hammer.pipeline.pose import validate_positions_and_timestamps

_LEFT_KNEE = 25
_RIGHT_KNEE = 26
_LEFT_ANKLE = 27
_RIGHT_ANKLE = 28
_LEFT_HEEL = 29
_RIGHT_HEEL = 30
_LEFT_FOOT_INDEX = 31
_RIGHT_FOOT_INDEX = 32
_FOOT_LANDMARKS = (_LEFT_HEEL, _RIGHT_HEEL, _LEFT_FOOT_INDEX, _RIGHT_FOOT_INDEX)
_MIN_LANDMARKS = 33

_MIN_PRE_LIFTOFF_SAMPLES = 3


@dataclass(frozen=True)
class UnreadableInterval:
    """Plage où le signal d'appui est non calculable (convention T06 : dernière/première fiable).

    Si la zone illisible touche le début ou la fin de la vidéo, la borne correspondante vaut `0`
    ou `n_frames - 1` : cette image est alors elle-même illisible (`h` ou sa pente lissée y vaut
    NaN, ou aucun tibia n'est mesurable sur la vidéo).
    """

    start_frame: int
    end_frame: int
    start_time_s: float
    end_time_s: float
    duration_s: float


@dataclass(frozen=True)
class SingleSupportPhase:
    """Phase d'appui simple détectée à partir de l'écart vertical des pieds en image."""

    liftoff_frame: int | None
    touchdown_frame: int | None
    liftoff_time_s: float | None
    touchdown_time_s: float | None
    duration_s: float | None
    peak_frame: int
    peak_time_s: float
    lifted_label: Literal["left", "right"]
    label_consistent: bool
    has_interpolated_boundary: bool


@dataclass(frozen=True)
class SupportDetectionResult:
    """Résultat de la détection des phases d'appui simple et des zones illisibles."""

    phases: list[SingleSupportPhase]
    unreadable_intervals: list[UnreadableInterval]


def _compute_median_tibia_px(
    x_px: NDArray[np.float64],
    y_px: NDArray[np.float64],
) -> float | None:
    """Calcule la longueur médiane du tibia (genou-cheville) en pixels sur la vidéo."""
    left_len = np.hypot(
        x_px[:, _LEFT_KNEE] - x_px[:, _LEFT_ANKLE],
        y_px[:, _LEFT_KNEE] - y_px[:, _LEFT_ANKLE],
    )
    right_len = np.hypot(
        x_px[:, _RIGHT_KNEE] - x_px[:, _RIGHT_ANKLE],
        y_px[:, _RIGHT_KNEE] - y_px[:, _RIGHT_ANKLE],
    )
    both = np.concatenate([left_len, right_len])
    valid = both[np.isfinite(both) & (both > 0.0)]
    if valid.size == 0:
        return None
    return float(np.median(valid))


def _compute_smoothed_signal_and_slope(
    signal: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    window_s: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Calcule le signal lissé et d(signal)/dt (tibia/s) par Savitzky-Golay d'ordre 3 par segment.

    Tout segment fini plus court que la fenêtre Savitzky-Golay conserve des valeurs NaN (pas de
    repli sur des différences finies brutes). Ces images sont alors traitées comme illisibles :
    exclues de la détection (`above_low`) et regroupées dans `unreadable_intervals`.
    """
    n_frames = signal.shape[0]
    smoothed = np.full(n_frames, np.nan, dtype=np.float64)
    slope = np.full(n_frames, np.nan, dtype=np.float64)
    if n_frames < 2:
        return smoothed, slope

    dt = float(np.median(np.diff(timestamps)))
    window_len = max(5, int(round(window_s / dt)))
    if window_len % 2 == 0:
        window_len += 1

    finite = np.isfinite(signal)
    padded = np.concatenate(([False], finite, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1)

    for start, end in zip(starts, ends, strict=True):
        seg_len = int(end - start)
        if seg_len >= window_len:
            seg = signal[start:end]
            smoothed[start:end] = savgol_filter(seg, window_length=window_len, polyorder=3, deriv=0)
            slope[start:end] = savgol_filter(
                seg, window_length=window_len, polyorder=3, deriv=1, delta=dt
            )

    return smoothed, slope


def _extract_unreadable_intervals(
    unreadable: NDArray[np.bool_],
    timestamps: NDArray[np.float64],
) -> list[UnreadableInterval]:
    """Regroupe les images illisibles contiguës selon la convention T06/CA4."""
    n_frames = unreadable.shape[0]
    if n_frames == 0 or not np.any(unreadable):
        return []

    padded = np.concatenate(([False], unreadable, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1) - 1

    intervals: list[UnreadableInterval] = []
    for raw_start, raw_end in zip(starts, ends, strict=True):
        start_frame = max(0, int(raw_start) - 1)
        end_frame = min(n_frames - 1, int(raw_end) + 1)
        start_t = float(timestamps[start_frame])
        end_t = float(timestamps[end_frame])
        intervals.append(
            UnreadableInterval(
                start_frame=start_frame,
                end_frame=end_frame,
                start_time_s=start_t,
                end_time_s=end_t,
                duration_s=end_t - start_t,
            )
        )
    return intervals


def _merge_non_ground_gaps(
    signed_h: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    starts: NDArray[np.intp],
    ends: NDArray[np.intp],
    ground_threshold: float,
    min_double_support_s: float,
) -> list[tuple[int, int]]:
    """Fusionne deux segments consécutifs si le même pied reste en l'air entre eux."""
    merged: list[tuple[int, int]] = []
    for seg_start, seg_end in zip(starts, ends, strict=True):
        s, e = int(seg_start), int(seg_end)
        if not merged:
            merged.append((s, e))
            continue

        prev_s, prev_e = merged[-1]
        gap = signed_h[prev_e + 1 : s]
        # Ne jamais fusionner à travers un trou NaN (R2/R3)
        if gap.size > 0 and not np.all(np.isfinite(gap)):
            merged.append((s, e))
            continue

        # Si le signe de (y_left - y_right) s'inverse, le pied a traversé le sol (ex. perspective)
        prev_sign = float(np.median(signed_h[prev_s : prev_e + 1]))
        curr_sign = float(np.median(signed_h[s : e + 1]))
        if prev_sign * curr_sign <= 0.0:
            merged.append((s, e))
            continue

        # Retour au sol testé sur le signal orienté s = seg_sign * signed_h : un plateau de
        # double appui négatif par perspective (ex. -0,10 tibia) reste bien sous `ground_threshold`.
        seg_sign = 1.0 if prev_sign > 0.0 else -1.0
        oriented_gap = seg_sign * gap
        gap_min = float(np.min(oriented_gap)) if oriented_gap.size > 0 else float("inf")
        gap_duration_s = float(timestamps[s] - timestamps[prev_e])
        if gap_min > ground_threshold or gap_duration_s < min_double_support_s:
            merged[-1] = (prev_s, e)
        else:
            merged.append((s, e))

    return merged


def _estimate_pre_liftoff_level(
    oriented_signal: NDArray[np.float64],
    above_low: NDArray[np.bool_],
    timestamps: NDArray[np.float64],
    liftoff_frame: int | None,
    window_s: float,
) -> float:
    """Estime le plancher de pose par médiane de `oriented_signal` avant le lever, borné à 0.0.

    Recule depuis `liftoff_frame - 1` dans la fenêtre `window_s` et s'arrête dès le premier `NaN`
    ou la première image `above_low` (plage contiguë immédiate uniquement, sans sauter de trou).
    Le plafond à `0.0` empêche une bosse de pivot positive avant le lever de couper la pose en vol,
    tout en abaissant le plancher sous zéro quand la perspective décale le double appui en négatif.
    Renvoie `0.0` en repli si le lever vaut `None`, tombe à l'image `0`, ou si moins de
    `_MIN_PRE_LIFTOFF_SAMPLES` images contiguës sont disponibles.
    """
    if liftoff_frame is None or liftoff_frame <= 0:
        return 0.0

    liftoff_t = float(timestamps[liftoff_frame])
    samples: list[float] = []
    idx = liftoff_frame - 1
    while idx >= 0 and float(liftoff_t - timestamps[idx]) <= window_s:
        if not np.isfinite(oriented_signal[idx]) or bool(above_low[idx]):
            break
        samples.append(float(oriented_signal[idx]))
        idx -= 1

    if len(samples) < _MIN_PRE_LIFTOFF_SAMPLES:
        return 0.0
    return min(0.0, float(np.median(samples)))


def _descend_flank(
    signal: NDArray[np.float64],
    slope: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    start_idx: int,
    step: int,
    slope_threshold: float,
    lookahead_s: float,
    *,
    floor_value: float | None = None,
) -> tuple[int | None, bool]:
    """Descend un flanc tant que la pente orientée dépasse `slope_threshold`.

    `signal` et `slope` sont issus du signal orienté `seg_sign * signed_h` lissé par
    Savitzky-Golay, ce qui évite le V artificiel de `|signed_h|` lorsque la perspective place le
    double appui sous zéro. Si `floor_value` est fourni (côté pose), la descente s'arrête aussi
    dès que `signal[idx] <= floor_value` pour ne pas suivre une bosse de perspective après la pose ;
    si ce plancher est franchi pendant la fenêtre de patience `lookahead_s`, la recherche de
    reprise s'interrompt et la fonction renvoie `idx` (le début de la pause).
    Une fenêtre de patience `lookahead_s` permet de traverser une pause courte dans le flanc
    sans dériver sur un plateau bruité ni franchir un col de pivot.
    """
    n_frames = signal.shape[0]
    if not (0 <= start_idx < n_frames):
        return None, False
    if not np.isfinite(signal[start_idx]) or not np.isfinite(slope[start_idx]):
        return None, True

    # Pour le lever (step=-1), on descend un flanc montant (pente > 0).
    # Pour la pose (step=+1), on descend un flanc descendant (pente < 0).
    sign = -float(step)
    idx = start_idx

    while 0 <= idx < n_frames:
        if not np.isfinite(signal[idx]) or not np.isfinite(slope[idx]):
            return None, True

        if floor_value is not None and float(signal[idx]) <= floor_value:
            return idx, False

        if sign * float(slope[idx]) >= slope_threshold:
            idx += step
            continue

        # Pente sous le seuil : vérifie si elle repart franchement dans `lookahead_s`
        resumed_idx: int | None = None
        cand = idx + step
        while (
            0 <= cand < n_frames and abs(float(timestamps[cand] - timestamps[idx])) <= lookahead_s
        ):
            if not np.isfinite(signal[cand]) or not np.isfinite(slope[cand]):
                return None, True
            if floor_value is not None and float(signal[cand]) <= floor_value:
                break
            if sign * float(slope[cand]) >= slope_threshold:
                resumed_idx = cand
                break
            cand += step

        if resumed_idx is None:
            return idx, False
        idx = resumed_idx + step

    return None, False


def detect_single_support_phases(
    image_positions: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    interpolated: NDArray[np.bool_],
    image_size: tuple[int, int],
    *,
    high_threshold_tibia: float = SUPPORT_HIGH_THRESHOLD_TIBIA,
    low_threshold_tibia: float = SUPPORT_LOW_THRESHOLD_TIBIA,
    min_duration_s: float = SUPPORT_MIN_DURATION_S,
    flank_slope_threshold: float = SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S,
    flank_lookahead_s: float = SUPPORT_FLANK_LOOKAHEAD_S,
    savgol_window_s: float = SUPPORT_SAVGOL_WINDOW_S,
    ground_threshold_tibia: float = SUPPORT_GROUND_THRESHOLD_TIBIA,
    min_double_support_s: float = SUPPORT_MIN_DOUBLE_SUPPORT_S,
    pre_liftoff_window_s: float = SUPPORT_PRE_LIFTOFF_WINDOW_S,
) -> SupportDetectionResult:
    """Détecte les phases d'appui simple sur les coordonnées image normalisées."""
    n_frames, n_landmarks = validate_positions_and_timestamps(image_positions, timestamps)
    if n_landmarks < _MIN_LANDMARKS:
        raise ValueError(
            f"image_positions doit contenir au moins {_MIN_LANDMARKS} points, reçu {n_landmarks}."
        )
    if interpolated.shape != (n_frames, n_landmarks):
        raise ValueError(
            f"interpolated doit avoir la forme {(n_frames, n_landmarks)}, "
            f"reçu {interpolated.shape}."
        )
    width, height = image_size
    if width <= 0 or height <= 0:
        raise ValueError(f"image_size doit être strictement positif, reçu {image_size}.")
    if not (0.0 <= ground_threshold_tibia <= low_threshold_tibia <= high_threshold_tibia):
        raise ValueError("Les seuils doivent vérifier 0 <= ground <= low <= high.")
    if min_duration_s < 0.0:
        raise ValueError(f"min_duration_s doit être positif ou nul, reçu {min_duration_s}.")
    if flank_slope_threshold <= 0.0:
        raise ValueError(
            f"flank_slope_threshold doit être strictement positif, reçu {flank_slope_threshold}."
        )
    if flank_lookahead_s < 0.0:
        raise ValueError(f"flank_lookahead_s doit être positif ou nul, reçu {flank_lookahead_s}.")
    if savgol_window_s <= 0.0:
        raise ValueError(f"savgol_window_s doit être strictement positif, reçu {savgol_window_s}.")
    if min_double_support_s < 0.0:
        raise ValueError(
            f"min_double_support_s doit être positif ou nul, reçu {min_double_support_s}."
        )
    if pre_liftoff_window_s <= 0.0:
        raise ValueError(
            f"pre_liftoff_window_s doit être strictement positif, reçu {pre_liftoff_window_s}."
        )

    if n_frames == 0:
        return SupportDetectionResult(phases=[], unreadable_intervals=[])

    x_px = image_positions[:, :, 0] * float(width)
    y_px = image_positions[:, :, 1] * float(height)

    tibia_px = _compute_median_tibia_px(x_px, y_px)
    if tibia_px is None:
        start_t = float(timestamps[0])
        end_t = float(timestamps[-1])
        return SupportDetectionResult(
            phases=[],
            unreadable_intervals=[
                UnreadableInterval(
                    start_frame=0,
                    end_frame=n_frames - 1,
                    start_time_s=start_t,
                    end_time_s=end_t,
                    duration_s=end_t - start_t,
                )
            ],
        )

    # Point le plus bas de chaque pied en image (y croît vers le bas)
    # np.maximum propage NaN si le talon ou la pointe est manquant.
    y_left = np.maximum(y_px[:, _LEFT_HEEL], y_px[:, _LEFT_FOOT_INDEX])
    y_right = np.maximum(y_px[:, _RIGHT_HEEL], y_px[:, _RIGHT_FOOT_INDEX])
    signed_h = (y_left - y_right) / tibia_px
    h = np.abs(signed_h)
    smoothed_signed_h, signed_slope = _compute_smoothed_signal_and_slope(
        signed_h, timestamps, savgol_window_s
    )
    unreadable_intervals = _extract_unreadable_intervals(
        ~np.isfinite(h) | ~np.isfinite(signed_slope), timestamps
    )

    above_low = np.isfinite(h) & np.isfinite(signed_slope) & (h >= low_threshold_tibia)
    if not np.any(above_low):
        return SupportDetectionResult(phases=[], unreadable_intervals=unreadable_intervals)

    # Repère les plages contiguës au-dessus du seuil bas, puis fusionne les creux en vol
    padded = np.concatenate(([False], above_low, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1) - 1
    segments = _merge_non_ground_gaps(
        signed_h, timestamps, starts, ends, ground_threshold_tibia, min_double_support_s
    )

    raw_phases: list[tuple[int | None, int | None, int, Literal["left", "right"], bool]] = []

    for seg_start, seg_end in segments:
        if float(np.max(h[seg_start : seg_end + 1])) < high_threshold_tibia:
            continue

        peak_frame = int(seg_start) + int(np.argmax(h[seg_start : seg_end + 1]))
        seg_sign = 1.0 if float(signed_h[peak_frame]) >= 0.0 else -1.0
        oriented_signal = seg_sign * signed_h
        oriented_smoothed = seg_sign * smoothed_signed_h
        oriented_slope = seg_sign * signed_slope

        # 1. Lever daté par la pente orientée seule (le plateau d'avant est plat)
        liftoff, left_broken = _descend_flank(
            oriented_smoothed,
            oriented_slope,
            timestamps,
            int(seg_start) - 1,
            -1,
            flank_slope_threshold,
            flank_lookahead_s,
        )
        # 2. Niveau de sol local sur le double appui avant le lever (repli 0.0 si lever None)
        pre_liftoff_level = _estimate_pre_liftoff_level(
            oriented_signal, above_low, timestamps, liftoff, pre_liftoff_window_s
        )
        # 3. Pose datée au premier arrêt entre pente < seuil et s_lissé <= pre_liftoff_level
        touchdown, right_broken = _descend_flank(
            oriented_smoothed,
            oriented_slope,
            timestamps,
            int(seg_end) + 1,
            1,
            flank_slope_threshold,
            flank_lookahead_s,
            floor_value=pre_liftoff_level,
        )

        # Filtre de durée minimale : maintenu sur les bords de vidéo, levé uniquement
        # si un trou NaN tronque la phase (pour ne pas perdre t_PD).
        if not left_broken and not right_broken:
            t_start = timestamps[liftoff] if liftoff is not None else timestamps[int(seg_start)]
            t_end = timestamps[touchdown] if touchdown is not None else timestamps[int(seg_end)]
            if float(t_end - t_start) < min_duration_s:
                continue

        # Identification du pied levé par comportement (plus petit y image)
        right_higher = int(
            np.sum(y_right[seg_start : seg_end + 1] < y_left[seg_start : seg_end + 1])
        )
        seg_len = int(seg_end - seg_start + 1)
        lifted_label: Literal["left", "right"] = (
            "right" if right_higher >= seg_len - right_higher else "left"
        )

        # R1 : signale si une borne datée tombe sur un point de pied interpolé
        has_interp = False
        if liftoff is not None and bool(np.any(interpolated[liftoff, _FOOT_LANDMARKS])):
            has_interp = True
        if touchdown is not None and bool(np.any(interpolated[touchdown, _FOOT_LANDMARKS])):
            has_interp = True

        raw_phases.append((liftoff, touchdown, peak_frame, lifted_label, has_interp))

    if not raw_phases:
        return SupportDetectionResult(phases=[], unreadable_intervals=unreadable_intervals)

    # Les phases complètes votent en priorité pour éviter qu'une bosse coupée ne fausse la majorité
    complete = [p for p in raw_phases if p[0] is not None and p[1] is not None]
    voters = complete if complete else raw_phases
    n_right = sum(1 for _, _, _, label, _ in voters if label == "right")
    n_left = len(voters) - n_right
    dominant: Literal["left", "right"] | None = (
        "right" if n_right > n_left else ("left" if n_left > n_right else None)
    )

    phases: list[SingleSupportPhase] = []
    for liftoff, touchdown, peak_frame, lifted_label, has_interp in raw_phases:
        liftoff_t = float(timestamps[liftoff]) if liftoff is not None else None
        touchdown_t = float(timestamps[touchdown]) if touchdown is not None else None
        duration = (
            float(touchdown_t - liftoff_t)
            if liftoff_t is not None and touchdown_t is not None
            else None
        )
        phases.append(
            SingleSupportPhase(
                liftoff_frame=liftoff,
                touchdown_frame=touchdown,
                liftoff_time_s=liftoff_t,
                touchdown_time_s=touchdown_t,
                duration_s=duration,
                peak_frame=peak_frame,
                peak_time_s=float(timestamps[peak_frame]),
                lifted_label=lifted_label,
                label_consistent=(dominant is not None and lifted_label == dominant),
                has_interpolated_boundary=has_interp,
            )
        )

    return SupportDetectionResult(phases=phases, unreadable_intervals=unreadable_intervals)
