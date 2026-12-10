from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.signal import find_peaks, savgol_filter

from hammer.pipeline.config import (
    LOW_POINT_MAX_OFFSET_DRIFT_TIBIA,
    LOW_POINT_MAX_SINGLE_WRIST_S,
    LOW_POINT_MIN_DISTANCE_S,
    LOW_POINT_MIN_PROMINENCE_TIBIA,
    LOW_POINT_OFFSET_ANCHOR_S,
    LOW_POINT_SAVGOL_WINDOW_S,
    SUPPORT_FLANK_LOOKAHEAD_S,
    SUPPORT_FLANK_SLOPE_THRESHOLD_TIBIA_PER_S,
    SUPPORT_GROUND_THRESHOLD_TIBIA,
    SUPPORT_HEEL_GROUND_THRESHOLD_TIBIA,
    SUPPORT_HEEL_REBOUND_THRESHOLD_TIBIA,
    SUPPORT_HIGH_THRESHOLD_TIBIA,
    SUPPORT_LOW_THRESHOLD_TIBIA,
    SUPPORT_MIN_DOUBLE_SUPPORT_S,
    SUPPORT_MIN_DURATION_S,
    SUPPORT_MIN_PRE_LIFTOFF_SAMPLES,
    SUPPORT_PRE_LIFTOFF_WINDOW_S,
    SUPPORT_SAVGOL_WINDOW_S,
)
from hammer.pipeline.pose import validate_positions_and_timestamps

_LEFT_WRIST = 15
_RIGHT_WRIST = 16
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
    has_internal_gap: bool = False


@dataclass(frozen=True)
class SupportDetectionResult:
    """Résultat de la détection des phases d'appui simple et des zones illisibles."""

    phases: list[SingleSupportPhase]
    unreadable_intervals: list[UnreadableInterval]


@dataclass(frozen=True)
class HandLowPoint:
    """Point bas des mains détecté sur la hauteur image des poignets (compensée en décalage)."""

    frame: int
    time_s: float
    prominence_tibia: float
    wrist_source: Literal["both", "single"]
    has_interpolated_window: bool


@dataclass(frozen=True)
class LowPointDetectionResult:
    """Résultat de la détection des points bas des mains et des zones illisibles."""

    low_points: list[HandLowPoint]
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


def _savgol_window_len(dt: float, window_s: float) -> int:
    """Calcule la longueur impaire (>= 5) de la fenêtre Savitzky-Golay en images."""
    window_len = max(5, int(round(window_s / dt)))
    if window_len % 2 == 0:
        window_len += 1
    return window_len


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


def _heel_proves_continuity(
    oriented_heel_gap: NDArray[np.float64],
    gap_timestamps: NDArray[np.float64],
    heel_ground_threshold: float,
    heel_rebound_threshold: float,
    min_double_support_s: float,
    *,
    post_gap_max: float | None = None,
) -> bool:
    """Vérifie si l'écart orienté des talons prouve que le pied reste en l'air pendant un écart.

    Refuse la continuité (renvoie `False`) dès que :
    - le talon est `NaN` sur au moins une image de l'écart (aucune preuve) ;
    - le talon reste dans la zone sol (`<= heel_ground_threshold`) sur tout l'écart
      (aucune preuve positive d'appui simple, même sur un trou très court) ;
    - le talon redescend au niveau du sol (`<= heel_ground_threshold`) puis remonte d'au moins
      `heel_rebound_threshold` dans la suite de l'écart ou dans le segment suivant
      (`post_gap_max`, si fourni) ;
    - le talon reste dans la zone sol (`<= heel_ground_threshold`) sur une plage contiguë d'au
      moins `min_double_support_s` (pose déjà survenue ; durée comptée sur les `N - 1`
      intervalles intérieurs de la plage).
    """
    if oriented_heel_gap.size == 0:
        return True
    if not np.all(np.isfinite(oriented_heel_gap)):
        return False
    if not np.any(oriented_heel_gap > heel_ground_threshold):
        return False

    suffix_max = np.maximum.accumulate(oriented_heel_gap[::-1])[::-1]
    if post_gap_max is not None:
        suffix_max = np.maximum(suffix_max, post_gap_max)
    touched_and_rebounded = np.any(
        (oriented_heel_gap <= heel_ground_threshold)
        & ((suffix_max - oriented_heel_gap) >= heel_rebound_threshold)
    )
    if bool(touched_and_rebounded):
        return False

    at_ground = oriented_heel_gap <= heel_ground_threshold
    if np.any(at_ground):
        padded = np.concatenate(([False], at_ground, [False]))
        diff = np.diff(padded.astype(np.int8))
        run_starts = np.flatnonzero(diff == 1)
        run_ends = np.flatnonzero(diff == -1) - 1
        for rs, re in zip(run_starts, run_ends, strict=True):
            if float(gap_timestamps[int(re)] - gap_timestamps[int(rs)]) >= min_double_support_s:
                return False

    return True


def _gap_has_ground_contact(
    oriented_signal: NDArray[np.float64],
    readable: NDArray[np.bool_],
    timestamps: NDArray[np.float64],
    prev_e: int,
    s: int,
    ground_threshold: float,
    min_double_support_s: float,
) -> bool:
    """Indique si l'intervalle `(prev_e, s)` prouve un retour au sol (double appui).

    Règle unique pour les écarts entièrement lisibles et mixtes : retour au sol dès que la durée
    totale `timestamps[s] - timestamps[prev_e]` (`N + 1` intervalles, images voisines `prev_e`
    et `s` incluses) atteint `min_double_support_s` et qu'au moins une image lisible de l'écart
    vérifie `oriented_signal <= ground_threshold`. Ajouter un `NaN` ne durcit donc jamais la
    condition de refus sur les images lisibles de la pointe (un contact entièrement masqué relève
    ensuite du critère talon).
    """
    gap_readable = readable[prev_e + 1 : s]
    if gap_readable.size == 0:
        return False

    gap_duration_s = float(timestamps[s] - timestamps[prev_e])
    if gap_duration_s < min_double_support_s:
        return False

    readable_vals = oriented_signal[prev_e + 1 : s][gap_readable]
    if readable_vals.size == 0:
        return False
    return float(np.min(readable_vals)) <= ground_threshold


def _merge_non_ground_gaps(
    signed_h: NDArray[np.float64],
    signed_h_heel: NDArray[np.float64],
    readable: NDArray[np.bool_],
    timestamps: NDArray[np.float64],
    starts: NDArray[np.intp],
    ends: NDArray[np.intp],
    ground_threshold: float,
    min_double_support_s: float,
    heel_ground_threshold: float,
    heel_rebound_threshold: float,
) -> list[tuple[int, int]]:
    """Fusionne deux segments consécutifs si le même pied reste en l'air entre eux.

    Évalue d'abord les images lisibles de la pointe sur tout l'écart. S'il contient au moins une
    image illisible (`~readable`), exige une preuve positive du talon (`> heel_ground_threshold`)
    sur chaque sous-trou illisible et vérifie l'absence de pose (maintien au sol et rebond
    prolongé jusqu'au segment suivant) sur l'ensemble de l'écart `prev_e + 1 : s`.
    """
    merged: list[tuple[int, int]] = []
    for seg_start, seg_end in zip(starts, ends, strict=True):
        s, e = int(seg_start), int(seg_end)
        if not merged:
            merged.append((s, e))
            continue

        prev_s, prev_e = merged[-1]
        # Si le signe de (y_left - y_right) s'inverse, le pied a traversé le sol (ex. perspective)
        prev_sign = float(np.nanmedian(signed_h[prev_s : prev_e + 1]))
        curr_sign = float(np.nanmedian(signed_h[s : e + 1]))
        if not np.isfinite(prev_sign) or not np.isfinite(curr_sign) or prev_sign * curr_sign <= 0.0:
            merged.append((s, e))
            continue

        seg_sign = 1.0 if prev_sign > 0.0 else -1.0
        oriented_signal = seg_sign * signed_h
        if _gap_has_ground_contact(
            oriented_signal,
            readable,
            timestamps,
            prev_e,
            s,
            ground_threshold,
            min_double_support_s,
        ):
            merged.append((s, e))
            continue

        gap_readable = readable[prev_e + 1 : s]
        if gap_readable.size > 0 and not np.all(gap_readable):
            oriented_heel = seg_sign * signed_h_heel
            padded_u = np.concatenate(([False], ~gap_readable, [False]))
            diff_u = np.diff(padded_u.astype(np.int8))
            u_starts = np.flatnonzero(diff_u == 1)
            u_ends = np.flatnonzero(diff_u == -1) - 1
            subgaps_have_positive_proof = True
            for us, ue in zip(u_starts, u_ends, strict=True):
                sub = oriented_heel[prev_e + 1 + int(us) : prev_e + 2 + int(ue)]
                if not (
                    bool(np.all(np.isfinite(sub))) and bool(np.any(sub > heel_ground_threshold))
                ):
                    subgaps_have_positive_proof = False
                    break
            post_gap_max = float(np.max(oriented_heel[s : e + 1]))
            heel_ok = subgaps_have_positive_proof and _heel_proves_continuity(
                oriented_heel[prev_e + 1 : s],
                timestamps[prev_e + 1 : s],
                heel_ground_threshold,
                heel_rebound_threshold,
                min_double_support_s,
                post_gap_max=post_gap_max,
            )
            if heel_ok:
                merged[-1] = (prev_s, e)
            else:
                merged.append((s, e))
            continue

        merged[-1] = (prev_s, e)

    return merged


def _find_trailing_bridge_exit(
    readable: NDArray[np.bool_],
    above_low: NDArray[np.bool_],
    oriented_signal: NDArray[np.float64],
    oriented_heel: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    seg_end: int,
    next_seg_start: int | None,
    ground_threshold: float,
    heel_ground_threshold: float,
    heel_rebound_threshold: float,
    min_double_support_s: float,
) -> int | None:
    """Cherche la première image lisible après un trou de pointe suivant `seg_end`.

    Couvre le cas où le pied réapparaît encore en descente mais sous `low_threshold` (aucun
    second segment `above_low` à fusionner dans `_merge_non_ground_gaps`). Renvoie `after_idx`
    si le talon prouve la continuité et si le pied reste au-dessus du sol ; sinon `None`.
    """
    n_frames = readable.shape[0]
    search_end = next_seg_start if next_seg_start is not None else n_frames
    if seg_end + 1 >= search_end:
        return None

    unreadable_rel = np.flatnonzero(~readable[seg_end + 1 : search_end])
    if unreadable_rel.size == 0:
        return None
    gap_start = seg_end + 1 + int(unreadable_rel[0])

    readable_rel = np.flatnonzero(readable[gap_start + 1 : search_end])
    if readable_rel.size == 0:
        return None
    after_idx = gap_start + 1 + int(readable_rel[0])

    if bool(above_low[after_idx]):
        return None
    if float(oriented_signal[after_idx]) <= ground_threshold:
        return None

    if not _heel_proves_continuity(
        oriented_heel[gap_start:after_idx],
        timestamps[gap_start:after_idx],
        heel_ground_threshold,
        heel_rebound_threshold,
        min_double_support_s,
    ):
        return None

    return after_idx


def _estimate_pre_liftoff_level(
    oriented_signal: NDArray[np.float64],
    above_low: NDArray[np.bool_],
    timestamps: NDArray[np.float64],
    liftoff_frame: int | None,
    window_s: float,
    *,
    min_samples: int = SUPPORT_MIN_PRE_LIFTOFF_SAMPLES,
) -> float:
    """Estime le plancher de pose par médiane de `oriented_signal` avant le lever, borné à 0.0.

    Recule depuis `liftoff_frame - 1` dans la fenêtre `window_s` et s'arrête dès le premier `NaN`
    ou la première image `above_low` (plage contiguë immédiate uniquement, sans sauter de trou).
    Le plafond à `0.0` empêche une bosse de pivot positive avant le lever de couper la pose en vol,
    tout en abaissant le plancher sous zéro quand la perspective décale le double appui en négatif.
    Renvoie `0.0` en repli si le lever vaut `None`, tombe à l'image `0`, ou si moins de
    `min_samples` images contiguës sont disponibles.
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

    if len(samples) < min_samples:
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
    heel_ground_threshold_tibia: float = SUPPORT_HEEL_GROUND_THRESHOLD_TIBIA,
    heel_rebound_threshold_tibia: float = SUPPORT_HEEL_REBOUND_THRESHOLD_TIBIA,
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
    if heel_ground_threshold_tibia < 0.0:
        raise ValueError(
            "heel_ground_threshold_tibia doit être positif ou nul, "
            f"reçu {heel_ground_threshold_tibia}."
        )
    if heel_rebound_threshold_tibia <= 0.0:
        raise ValueError(
            "heel_rebound_threshold_tibia doit être strictement positif, "
            f"reçu {heel_rebound_threshold_tibia}."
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
    signed_h_heel = (y_px[:, _LEFT_HEEL] - y_px[:, _RIGHT_HEEL]) / tibia_px
    h = np.abs(signed_h)
    smoothed_signed_h, signed_slope = _compute_smoothed_signal_and_slope(
        signed_h, timestamps, savgol_window_s
    )
    readable = np.isfinite(h) & np.isfinite(signed_slope)
    unreadable_intervals = _extract_unreadable_intervals(~readable, timestamps)

    above_low = readable & (h >= low_threshold_tibia)
    if not np.any(above_low):
        return SupportDetectionResult(phases=[], unreadable_intervals=unreadable_intervals)

    # Repère les plages contiguës au-dessus du seuil bas, puis fusionne les creux en vol
    padded = np.concatenate(([False], above_low, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1) - 1
    segments = _merge_non_ground_gaps(
        signed_h,
        signed_h_heel,
        readable,
        timestamps,
        starts,
        ends,
        ground_threshold_tibia,
        min_double_support_s,
        heel_ground_threshold_tibia,
        heel_rebound_threshold_tibia,
    )

    raw_phases: list[tuple[int | None, int | None, int, Literal["left", "right"], bool, bool]] = []

    for seg_i, (seg_start, seg_end) in enumerate(segments):
        seg_h = h[seg_start : seg_end + 1]
        if float(np.nanmax(seg_h)) < high_threshold_tibia:
            continue

        peak_frame = int(seg_start) + int(np.nanargmax(seg_h))
        seg_sign = 1.0 if float(signed_h[peak_frame]) >= 0.0 else -1.0
        oriented_signal = seg_sign * signed_h
        oriented_smoothed = seg_sign * smoothed_signed_h
        oriented_slope = seg_sign * signed_slope
        oriented_heel = seg_sign * signed_h_heel
        has_internal_gap = bool(np.any(~readable[seg_start : seg_end + 1]))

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

        # 4. Parade sortie de trou sous low_threshold : prolonge jusqu'à la 1re image lisible
        # après le trou si le talon prouve que le pied est resté en l'air.
        if touchdown is None and right_broken:
            next_seg_start = segments[seg_i + 1][0] if seg_i + 1 < len(segments) else None
            after_idx = _find_trailing_bridge_exit(
                readable,
                above_low,
                oriented_signal,
                oriented_heel,
                timestamps,
                seg_end,
                next_seg_start,
                ground_threshold_tibia,
                heel_ground_threshold_tibia,
                heel_rebound_threshold_tibia,
                min_double_support_s,
            )
            if after_idx is not None:
                touchdown_after, right_broken_after = _descend_flank(
                    oriented_smoothed,
                    oriented_slope,
                    timestamps,
                    after_idx,
                    1,
                    flank_slope_threshold,
                    flank_lookahead_s,
                    floor_value=pre_liftoff_level,
                )
                if (
                    touchdown_after is not None
                    and not right_broken_after
                    and touchdown_after > after_idx
                ):
                    touchdown = touchdown_after
                    right_broken = False
                    has_internal_gap = True

        # Filtre de durée minimale : maintenu sur les bords de vidéo, levé uniquement
        # si un trou NaN tronque la phase (pour ne pas perdre t_PD).
        if not left_broken and not right_broken:
            t_start = timestamps[liftoff] if liftoff is not None else timestamps[int(seg_start)]
            t_end = timestamps[touchdown] if touchdown is not None else timestamps[int(seg_end)]
            if float(t_end - t_start) < min_duration_s:
                continue

        # Identification du pied levé par comportement (sur les seules images finies du segment)
        seg_signed = signed_h[seg_start : seg_end + 1]
        finite_seg = seg_signed[np.isfinite(seg_signed)]
        right_higher = int(np.sum(finite_seg > 0.0))
        lifted_label: Literal["left", "right"] = (
            "right" if right_higher >= finite_seg.size - right_higher else "left"
        )

        # R1 : signale si une borne datée tombe sur un point de pied interpolé
        has_interp = False
        if liftoff is not None and bool(np.any(interpolated[liftoff, _FOOT_LANDMARKS])):
            has_interp = True
        if touchdown is not None and bool(np.any(interpolated[touchdown, _FOOT_LANDMARKS])):
            has_interp = True

        raw_phases.append(
            (liftoff, touchdown, peak_frame, lifted_label, has_interp, has_internal_gap)
        )

    if not raw_phases:
        return SupportDetectionResult(phases=[], unreadable_intervals=unreadable_intervals)

    # Les phases complètes votent en priorité pour éviter qu'une bosse coupée ne fausse la majorité
    complete = [p for p in raw_phases if p[0] is not None and p[1] is not None]
    voters = complete if complete else raw_phases
    n_right = sum(1 for _, _, _, label, _, _ in voters if label == "right")
    n_left = len(voters) - n_right
    dominant: Literal["left", "right"] | None = (
        "right" if n_right > n_left else ("left" if n_left > n_right else None)
    )

    phases: list[SingleSupportPhase] = []
    for liftoff, touchdown, peak_frame, lifted_label, has_interp, has_gap in raw_phases:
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
                has_internal_gap=has_gap,
            )
        )

    return SupportDetectionResult(phases=phases, unreadable_intervals=unreadable_intervals)


def _fill_single_wrist_runs(
    y_hands: NDArray[np.float64],
    anchor_interpolated: NDArray[np.bool_],
    y_present: NDArray[np.float64],
    y_missing: NDArray[np.float64],
    single_mask: NDArray[np.bool_],
    other_valid: NDArray[np.bool_],
    both_valid: NDArray[np.bool_],
    both_interpolated: NDArray[np.bool_],
    anchor_frames: int,
    max_single_frames: int,
    max_offset_drift_tibia: float,
) -> None:
    """Reconstruit `y_hands` sur les plages mono-poignet sous plafonds de durée et de dérive.

    - Aucun pont aveugle : si la plage touche directement l'autre poignet seul sans image commune
      `both_valid`, les images frontières restent `NaN` pour couper le segment Savitzky-Golay.
    - Deux ancres `both_valid` : interpolation linéaire uniquement si
      `|offset_after - offset_before| <= max_offset_drift_tibia` (sans plafond de durée, car
      l'écart est borné aux deux extrémités) ; sinon la plage reste `NaN`.
    - Une seule ancre `both_valid` : décalage constant prolongé jusqu'à `max_single_frames` de
      l'ancre, et `NaN` au-delà.
    - Aucune ancre `both_valid` : conserve le poignet présent sans plafond (pas de marche).
    - Le drapeau R1 des images d'ancre utilisées se propage via `anchor_interpolated`.
    """
    n_frames = y_hands.shape[0]
    if n_frames == 0 or not np.any(single_mask):
        return

    padded = np.concatenate(([False], single_mask, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1) - 1

    for raw_start, raw_end in zip(starts, ends, strict=True):
        start, end = int(raw_start), int(raw_end)
        cut_left = start > 0 and bool(other_valid[start - 1])
        cut_right = end + 1 < n_frames and bool(other_valid[end + 1])

        offset_before: float | None = None
        interp_before = False
        if start > 0 and bool(both_valid[start - 1]):
            anchor_start = max(0, start - anchor_frames)
            while anchor_start < start - 1 and not np.all(both_valid[anchor_start:start]):
                anchor_start += 1
            offset_before = float(
                np.median(y_missing[anchor_start:start] - y_present[anchor_start:start])
            )
            interp_before = bool(np.any(both_interpolated[anchor_start:start]))

        offset_after: float | None = None
        interp_after = False
        if end + 1 < n_frames and bool(both_valid[end + 1]):
            anchor_end = min(n_frames, end + 1 + anchor_frames)
            while anchor_end > end + 2 and not np.all(both_valid[end + 1 : anchor_end]):
                anchor_end -= 1
            offset_after = float(
                np.median(y_missing[end + 1 : anchor_end] - y_present[end + 1 : anchor_end])
            )
            interp_after = bool(np.any(both_interpolated[end + 1 : anchor_end]))

        run_len = end - start + 1
        if offset_before is not None and offset_after is not None:
            if abs(offset_after - offset_before) <= max_offset_drift_tibia:
                weights = np.arange(1, run_len + 1, dtype=np.float64) / float(run_len + 1)
                offset = offset_before + (offset_after - offset_before) * weights
                y_hands[start : end + 1] = y_present[start : end + 1] + 0.5 * offset
                if interp_before or interp_after:
                    anchor_interpolated[start : end + 1] = True
        elif offset_before is not None:
            fill_end = min(end + 1, start + max_single_frames)
            y_hands[start:fill_end] = y_present[start:fill_end] + 0.5 * offset_before
            if interp_before:
                anchor_interpolated[start:fill_end] = True
        elif offset_after is not None:
            fill_start = max(start, end + 1 - max_single_frames)
            y_hands[fill_start : end + 1] = y_present[fill_start : end + 1] + 0.5 * offset_after
            if interp_after:
                anchor_interpolated[fill_start : end + 1] = True
        else:
            y_hands[start : end + 1] = y_present[start : end + 1]

        if cut_left:
            y_hands[start] = np.nan
        if cut_right:
            y_hands[end] = np.nan


def _build_offset_compensated_hands_signal(
    y_left_tibia: NDArray[np.float64],
    y_right_tibia: NDArray[np.float64],
    left_valid: NDArray[np.bool_],
    right_valid: NDArray[np.bool_],
    both_interpolated: NDArray[np.bool_],
    dt: float,
    offset_anchor_s: float,
    max_single_wrist_s: float,
    max_offset_drift_tibia: float,
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Construit la hauteur moyenne des poignets (en tibias) et le masque R1 des ancres."""
    n_frames = y_left_tibia.shape[0]
    both_valid = left_valid & right_valid
    left_only = left_valid & ~right_valid
    right_only = ~left_valid & right_valid

    anchor_frames = max(1, int(round(offset_anchor_s / dt)))
    max_single_frames = max(1, int(round(max_single_wrist_s / dt)))

    y_hands = np.full(n_frames, np.nan, dtype=np.float64)
    anchor_interpolated = np.zeros(n_frames, dtype=bool)
    y_hands[both_valid] = 0.5 * (y_left_tibia[both_valid] + y_right_tibia[both_valid])

    _fill_single_wrist_runs(
        y_hands,
        anchor_interpolated,
        y_left_tibia,
        y_right_tibia,
        left_only,
        right_only,
        both_valid,
        both_interpolated,
        anchor_frames,
        max_single_frames,
        max_offset_drift_tibia,
    )
    _fill_single_wrist_runs(
        y_hands,
        anchor_interpolated,
        y_right_tibia,
        y_left_tibia,
        right_only,
        left_only,
        both_valid,
        both_interpolated,
        anchor_frames,
        max_single_frames,
        max_offset_drift_tibia,
    )
    return y_hands, anchor_interpolated


def detect_hand_low_points(
    image_positions: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    interpolated: NDArray[np.bool_],
    image_size: tuple[int, int],
    *,
    savgol_window_s: float = LOW_POINT_SAVGOL_WINDOW_S,
    min_prominence_tibia: float = LOW_POINT_MIN_PROMINENCE_TIBIA,
    min_distance_s: float = LOW_POINT_MIN_DISTANCE_S,
    offset_anchor_s: float = LOW_POINT_OFFSET_ANCHOR_S,
    max_single_wrist_s: float = LOW_POINT_MAX_SINGLE_WRIST_S,
    max_offset_drift_tibia: float = LOW_POINT_MAX_OFFSET_DRIFT_TIBIA,
) -> LowPointDetectionResult:
    """Détecte les points bas des mains (maxima locaux de y image) sur les poignets.

    L'attribut `has_interpolated_window` est vrai si un poignet fini utilisé dans la fenêtre
    de lissage ou une image d'ancre d'offset de la plage est interpolé.
    """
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
    if not (savgol_window_s > 0.0) or not np.isfinite(savgol_window_s):
        raise ValueError(
            f"savgol_window_s doit être strictement positif et fini, reçu {savgol_window_s}."
        )
    if not (min_prominence_tibia > 0.0) or not np.isfinite(min_prominence_tibia):
        raise ValueError(
            "min_prominence_tibia doit être strictement positif et fini, "
            f"reçu {min_prominence_tibia}."
        )
    if not (min_distance_s >= 0.0) or not np.isfinite(min_distance_s):
        raise ValueError(f"min_distance_s doit être positif ou nul et fini, reçu {min_distance_s}.")
    if not (offset_anchor_s > 0.0) or not np.isfinite(offset_anchor_s):
        raise ValueError(
            f"offset_anchor_s doit être strictement positif et fini, reçu {offset_anchor_s}."
        )
    if not (max_single_wrist_s > 0.0) or not np.isfinite(max_single_wrist_s):
        raise ValueError(
            f"max_single_wrist_s doit être strictement positif et fini, reçu {max_single_wrist_s}."
        )
    if not (max_offset_drift_tibia > 0.0) or not np.isfinite(max_offset_drift_tibia):
        raise ValueError(
            "max_offset_drift_tibia doit être strictement positif et fini, "
            f"reçu {max_offset_drift_tibia}."
        )
    width, height = image_size
    if width <= 0 or height <= 0:
        raise ValueError(f"image_size doit être strictement positif, reçu {image_size}.")

    if n_frames == 0:
        return LowPointDetectionResult(low_points=[], unreadable_intervals=[])

    x_px = image_positions[:, :, 0] * float(width)
    y_px = image_positions[:, :, 1] * float(height)

    tibia_px = _compute_median_tibia_px(x_px, y_px)
    if tibia_px is None:
        start_t = float(timestamps[0])
        end_t = float(timestamps[-1])
        return LowPointDetectionResult(
            low_points=[],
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

    y_left_tibia = y_px[:, _LEFT_WRIST] / tibia_px
    y_right_tibia = y_px[:, _RIGHT_WRIST] / tibia_px
    left_valid = np.isfinite(y_left_tibia)
    right_valid = np.isfinite(y_right_tibia)
    any_wrist = left_valid | right_valid

    if n_frames == 1:
        t0 = float(timestamps[0])
        return LowPointDetectionResult(
            low_points=[],
            unreadable_intervals=[
                UnreadableInterval(
                    start_frame=0,
                    end_frame=0,
                    start_time_s=t0,
                    end_time_s=t0,
                    duration_s=0.0,
                )
            ],
        )

    if not np.any(any_wrist):
        unreadable_intervals = _extract_unreadable_intervals(~any_wrist, timestamps)
        return LowPointDetectionResult(low_points=[], unreadable_intervals=unreadable_intervals)

    dt = float(np.median(np.diff(timestamps)))
    both_interpolated = (left_valid & interpolated[:, _LEFT_WRIST]) | (
        right_valid & interpolated[:, _RIGHT_WRIST]
    )
    y_hands_tibia, anchor_interpolated = _build_offset_compensated_hands_signal(
        y_left_tibia,
        y_right_tibia,
        left_valid,
        right_valid,
        both_interpolated,
        dt,
        offset_anchor_s,
        max_single_wrist_s,
        max_offset_drift_tibia,
    )

    smoothed, _ = _compute_smoothed_signal_and_slope(y_hands_tibia, timestamps, savgol_window_s)
    readable = np.isfinite(smoothed)
    unreadable_intervals = _extract_unreadable_intervals(~readable, timestamps)

    if not np.any(readable):
        return LowPointDetectionResult(low_points=[], unreadable_intervals=unreadable_intervals)

    window_len = _savgol_window_len(dt, savgol_window_s)
    half_win = window_len // 2

    padded = np.concatenate(([False], readable, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1)

    # 1. Candidats dépassant la proéminence minimale, filtrés par marge d'une demi-fenêtre.
    candidates: list[tuple[int, float, Literal["both", "single"], bool]] = []
    for seg_start, seg_end in zip(starts, ends, strict=True):
        seg = smoothed[seg_start:seg_end]
        seg_len = int(seg_end - seg_start)
        peaks, props = find_peaks(seg, prominence=min_prominence_tibia)
        prominences = props["prominences"]

        for rel_idx, prom in zip(peaks, prominences, strict=True):
            rel_i = int(rel_idx)
            if rel_i < half_win or (seg_len - 1 - rel_i) < half_win:
                continue

            frame = int(seg_start) + rel_i
            win = slice(frame - half_win, frame + half_win + 1)
            used_left = left_valid[win]
            used_right = right_valid[win]
            wrist_source: Literal["both", "single"] = (
                "both" if bool(np.all(used_left & used_right)) else "single"
            )
            has_interp = bool(
                np.any(
                    (used_left & interpolated[win, _LEFT_WRIST])
                    | (used_right & interpolated[win, _RIGHT_WRIST])
                    | anchor_interpolated[win]
                )
            )
            candidates.append((frame, float(prom), wrist_source, has_interp))

    # 2. Suppression non-maximale gloutonne globale sur toute la séquence (en secondes, R8 ;
    #    en cas d'égalité exacte de proéminence, l'image la plus précoce l'emporte).
    by_prominence = sorted(candidates, key=lambda item: (-item[1], item[0]))
    kept: list[tuple[int, float, Literal["both", "single"], bool]] = []
    for item in by_prominence:
        frame = item[0]
        if all(
            abs(float(timestamps[frame] - timestamps[kept_item[0]])) >= min_distance_s
            for kept_item in kept
        ):
            kept.append(item)
    kept.sort(key=lambda item: item[0])

    low_points = [
        HandLowPoint(
            frame=frame,
            time_s=float(timestamps[frame]),
            prominence_tibia=prom,
            wrist_source=wrist_source,
            has_interpolated_window=has_interp,
        )
        for frame, prom, wrist_source, has_interp in kept
    ]

    return LowPointDetectionResult(low_points=low_points, unreadable_intervals=unreadable_intervals)
