import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import CubicSpline

from hammer.pipeline.config import (
    INTERP_GAP_TOL_S,
    INTERP_MIN_ISLAND_S,
    INTERP_MIN_SEGMENT_POINTS,
    MAX_INTERP_GAP_S,
)
from hammer.pipeline.pose import validate_positions_and_timestamps


def _mask_short_interior_islands(
    valid: NDArray[np.bool_],
    timestamps: NDArray[np.float64],
    min_island_s: float,
    gap_tol_s: float,
) -> NDArray[np.bool_]:
    """Masque les îlots strictement intérieurs plus courts que `min_island_s - gap_tol_s`.

    Un îlot collé au début (`start == 0`) ou à la fin (`end == n_frames - 1`) de la vidéo n'est
    pas une réacquisition au milieu d'une occultation et est toujours conservé.
    """
    n_frames = valid.shape[0]
    masked = np.zeros(n_frames, dtype=bool)
    if n_frames == 0 or min_island_s <= 0.0 or not np.any(valid):
        return masked

    padded = np.concatenate(([False], valid, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1) - 1

    threshold = min_island_s - gap_tol_s
    for start, end in zip(starts, ends, strict=True):
        s, e = int(start), int(end)
        if s == 0 or e == n_frames - 1:
            continue
        if float(timestamps[e] - timestamps[s]) < threshold:
            masked[s : e + 1] = True

    return masked


def interpolate_short_gaps(
    positions: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    *,
    max_gap_s: float = MAX_INTERP_GAP_S,
    gap_tol_s: float = INTERP_GAP_TOL_S,
    min_segment_points: int = INTERP_MIN_SEGMENT_POINTS,
    min_island_s: float = INTERP_MIN_ISLAND_S,
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Comble par spline cubique not-a-knot les trous <= `max_gap_s`, sans muter `positions`.

    Pour chaque articulation indépendamment :
    - les îlots fiables strictement intérieurs plus courts que `min_island_s - gap_tol_s` sont
      passés à NaN avant découpage (empêche une réacquisition brève de contourner R2) ;
    - les trous de bord (début/fin) ne sont jamais extrapolés ;
    - chaque trou long (`t_apres - t_avant > max_gap_s + gap_tol_s`) découpe la
      trajectoire en segments indépendants ;
    - un segment avec moins de `min_segment_points` points fiables n'est pas
      interpolé (décision prise dans l'esprit de R2, pour éviter un repli
      silencieux en droite ou parabole).

    Renvoie `(filled_positions, interpolated)` avec `interpolated` à `True`
    uniquement sur les points effectivement comblés (R1).
    """
    n_frames, n_landmarks = validate_positions_and_timestamps(positions, timestamps)
    if min_segment_points < 4:
        raise ValueError(
            "min_segment_points doit être supérieur ou égal à 4 pour une spline "
            f"cubique not-a-knot, reçu {min_segment_points}."
        )
    if min_island_s < 0.0:
        raise ValueError(f"min_island_s doit être positif ou nul, reçu {min_island_s}.")

    filled = positions.copy()
    interpolated = np.zeros((n_frames, n_landmarks), dtype=bool)
    reliable = np.all(np.isfinite(filled), axis=-1)

    for j in range(n_landmarks):
        valid = reliable[:, j]
        short_islands = _mask_short_interior_islands(valid, timestamps, min_island_s, gap_tol_s)
        if np.any(short_islands):
            filled[short_islands, j] = np.nan
            valid = valid & ~short_islands

        reliable_idx = np.flatnonzero(valid)
        if reliable_idx.size < min_segment_points:
            continue

        time_gaps = np.diff(timestamps[reliable_idx])
        cut_positions = np.flatnonzero(time_gaps > max_gap_s + gap_tol_s) + 1

        for seg_idx in np.split(reliable_idx, cut_positions):
            if seg_idx.size < min_segment_points:
                continue

            span = np.arange(int(seg_idx[0]), int(seg_idx[-1]) + 1)
            missing_idx = span[~valid[span]]
            if missing_idx.size == 0:
                continue

            spline = CubicSpline(
                timestamps[seg_idx],
                filled[seg_idx, j],
                axis=0,
                bc_type="not-a-knot",
            )
            filled[missing_idx, j] = spline(timestamps[missing_idx])
            interpolated[missing_idx, j] = True

    return filled, interpolated
