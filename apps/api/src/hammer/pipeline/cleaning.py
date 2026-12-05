from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from hammer.pipeline.config import (
    DEFAULT_SWAP_GROUPS,
    MAX_LANDMARK_SPEED_MPS,
    MIN_VISIBILITY,
    SWAP_COST_RATIO,
    SWAP_MAX_REF_AGE_S,
    SWAP_MIN_GAIN_M,
)
from hammer.pipeline.pose import PoseSequence


def mark_missing(
    positions: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    *,
    min_visibility: float = MIN_VISIBILITY,
    max_speed_mps: float = MAX_LANDMARK_SPEED_MPS,
) -> NDArray[np.float64]:
    """Remplace par NaN les points de pose non fiables, sans modifier `positions`.

    Applique deux règles indépendantes par articulation :
    1. Visibilité insuffisante (`visibilities < min_visibility`) ou valeur déjà `NaN`
       (ex. image sans pose détectée).
    2. Saut aberrant (`distance / dt > max_speed_mps`) par rapport au dernier point
       valide, avec `dt` calculé sur `timestamps` (R8).

    Une référence initiale n'est confirmée que si le point valide suivant est cohérent
    avec elle (`<= max_speed_mps`), ce qui évite qu'une erreur isolée au démarrage
    empoisonne la suite. Une candidate restée non confirmée en fin de vidéo est
    rejetée (`NaN`), dans l'esprit de R2.

    Limites connues : deux erreurs consécutives ou plus cohérentes entre elles peuvent
    confirmer une fausse référence (les inversions G/D durables sont traitées en T05).
    Inversement, une série « bon, faux, bon, bon » au démarrage rejette aussi le
    premier point valide avant de confirmer sur les suivants (acceptable selon R2).
    """
    n_frames, n_landmarks = _validate_pose_arrays(positions, visibilities, timestamps)

    cleaned = positions.copy()

    # Règle 1 : visibilité insuffisante ou position déjà NaN (ex. image sans pose)
    valid = (visibilities >= min_visibility) & ~np.isnan(cleaned).any(axis=-1)
    cleaned[~valid] = np.nan

    # Règle 2 : filtrage des sauts > max_speed_mps avec machine à deux états par point
    for j in range(n_landmarks):
        ref_idx: int | None = None
        confirmed = False

        for i in range(n_frames):
            if not valid[i, j]:
                continue

            if ref_idx is None:
                ref_idx = i
                confirmed = False
                continue

            dt = float(timestamps[i] - timestamps[ref_idx])
            distance = float(np.linalg.norm(cleaned[i, j] - cleaned[ref_idx, j]))
            speed = distance / dt

            if confirmed:
                if speed > max_speed_mps:
                    cleaned[i, j] = np.nan
                else:
                    ref_idx = i
            else:
                if speed > max_speed_mps:
                    cleaned[ref_idx, j] = np.nan
                    ref_idx = i
                else:
                    confirmed = True
                    ref_idx = i

        if ref_idx is not None and not confirmed:
            cleaned[ref_idx, j] = np.nan

    return cleaned


def _is_reliable(
    world_pos: NDArray[np.float64],
    visibility: float,
    min_visibility: float,
) -> bool:
    return bool(visibility >= min_visibility and np.all(np.isfinite(world_pos)))


def fix_left_right_swaps(
    pose: PoseSequence,
    *,
    groups: Sequence[Sequence[tuple[int, int]]] = DEFAULT_SWAP_GROUPS,
    cost_ratio: float = SWAP_COST_RATIO,
    min_gain_m: float = SWAP_MIN_GAIN_M,
    min_visibility: float = MIN_VISIBILITY,
    max_ref_age_s: float = SWAP_MAX_REF_AGE_S,
) -> tuple[PoseSequence, NDArray[np.bool_]]:
    """Corrige les inversions gauche/droite par groupe anatomique, sans muter `pose`.

    Compare à chaque image `t` le coût direct et le coût croisé par rapport à la
    dernière référence fiable déjà corrigée de chaque paire, à condition que cette
    référence date d'au plus `max_ref_age_s` (cadence minimale > 10 i/s avec 0,1 s).
    Un échange est appliqué à tout le groupe si `c_crossed < cost_ratio * c_direct`
    et si le gain moyen par paire valide dépasse `min_gain_m`.

    Limite connue : la continuité temporelle ne garantit que la cohérence interne
    d'un segment continu, pas l'étiquetage absolu. Si MediaPipe démarre déjà
    inversé à l'image 0 (ou au retour d'une occlusion > `max_ref_age_s`), toute la
    suite du segment restera inversée de façon cohérente.
    """
    n_frames, _ = _validate_pose_arrays(pose.world_positions, pose.visibilities, pose.timestamps)
    if pose.image_positions.shape != pose.world_positions.shape:
        raise ValueError(
            f"image_positions doit avoir la forme {pose.world_positions.shape}, "
            f"reçu {pose.image_positions.shape}."
        )

    world = pose.world_positions.copy()
    image = pose.image_positions.copy()
    visibilities = pose.visibilities.copy()
    timestamps = pose.timestamps.copy()

    swapped = np.zeros((n_frames, len(groups)), dtype=bool)

    for g_idx, pairs in enumerate(groups):
        last_refs: list[tuple[NDArray[np.float64], NDArray[np.float64], float] | None] = [
            None
        ] * len(pairs)

        for t in range(n_frames):
            current_time = float(timestamps[t])
            c_direct = 0.0
            c_crossed = 0.0
            n_valid = 0

            for p_idx, (left, right) in enumerate(pairs):
                ref = last_refs[p_idx]
                if ref is None:
                    continue
                ref_left, ref_right, ref_time = ref
                if current_time - ref_time > max_ref_age_s:
                    continue
                if not (
                    _is_reliable(world[t, left], float(visibilities[t, left]), min_visibility)
                    and _is_reliable(world[t, right], float(visibilities[t, right]), min_visibility)
                ):
                    continue

                c_direct += float(
                    np.linalg.norm(world[t, left] - ref_left)
                    + np.linalg.norm(world[t, right] - ref_right)
                )
                c_crossed += float(
                    np.linalg.norm(world[t, right] - ref_left)
                    + np.linalg.norm(world[t, left] - ref_right)
                )
                n_valid += 1

            if n_valid > 0:
                mean_gain = (c_direct - c_crossed) / n_valid
                if c_crossed < cost_ratio * c_direct and mean_gain > min_gain_m:
                    swapped[t, g_idx] = True
                    for left, right in pairs:
                        world[t, [left, right]] = world[t, [right, left]]
                        image[t, [left, right]] = image[t, [right, left]]
                        visibilities[t, [left, right]] = visibilities[t, [right, left]]

            for p_idx, (left, right) in enumerate(pairs):
                if _is_reliable(
                    world[t, left], float(visibilities[t, left]), min_visibility
                ) and _is_reliable(world[t, right], float(visibilities[t, right]), min_visibility):
                    last_refs[p_idx] = (
                        world[t, left].copy(),
                        world[t, right].copy(),
                        current_time,
                    )

    corrected = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    return corrected, swapped


def _validate_pose_arrays(
    positions: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    timestamps: NDArray[np.float64],
) -> tuple[int, int]:
    if positions.ndim != 3 or positions.shape[2] != 3:
        raise ValueError("positions doit être de dimension 3 et de forme (N, K, 3).")
    n_frames, n_landmarks, _ = positions.shape
    if visibilities.shape != (n_frames, n_landmarks):
        raise ValueError(
            f"visibilities doit avoir la forme {(n_frames, n_landmarks)}, "
            f"reçu {visibilities.shape}."
        )
    if timestamps.ndim != 1 or timestamps.shape[0] != n_frames:
        raise ValueError(f"timestamps doit avoir la longueur {n_frames}.")
    if not np.all(np.isfinite(timestamps)):
        raise ValueError("timestamps ne doit contenir que des valeurs finies.")
    if n_frames > 1 and not np.all(np.diff(timestamps) > 0):
        raise ValueError("timestamps doit être strictement croissant.")
    return n_frames, n_landmarks
