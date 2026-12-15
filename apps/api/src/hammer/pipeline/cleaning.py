from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from hammer.pipeline.config import (
    DEFAULT_SWAP_GROUPS,
    INTERP_GAP_TOL_S,
    MAX_LANDMARK_SPEED_MPS,
    MIN_VISIBILITY,
    SWAP_CLEAN_DIST_M,
    SWAP_COLLAPSE_DIST_M,
    SWAP_MAX_REF_AGE_S,
    SWAP_PENALTY_M,
)
from hammer.pipeline.pose import PoseSequence, validate_positions_and_timestamps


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


def _invalidate_group(
    world: NDArray[np.float64],
    image: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    frame_idx: int,
    group_indices: Sequence[int],
) -> None:
    world[frame_idx, group_indices] = np.nan
    image[frame_idx, group_indices] = np.nan
    visibilities[frame_idx, group_indices] = 0.0


def _swap_group_frame(
    world: NDArray[np.float64],
    image: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    frame_idx: int,
    pairs: Sequence[tuple[int, int]],
) -> None:
    for left, right in pairs:
        world[frame_idx, [left, right]] = world[frame_idx, [right, left]]
        image[frame_idx, [left, right]] = image[frame_idx, [right, left]]
        visibilities[frame_idx, [left, right]] = visibilities[frame_idx, [right, left]]


def _pairwise_swap_gain(
    world: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    frame_a: int,
    state_a: bool,
    frame_b: int,
    state_b: bool,
    pairs: Sequence[tuple[int, int]],
    min_visibility: float,
) -> tuple[int, float]:
    """Gain moyen par paire fiable si `frame_b` bascule par rapport à `state_b`.

    `world` est lu dans son état brut (avant application des échanges) : `state_a` et
    `state_b` indiquent l'orientation supposée (`True` = inversé, `False` = direct) à
    chaque instant. Un gain > `penalty_m` signifie que `state_b` contredit `state_a`.
    """
    c_keep = 0.0
    c_flip = 0.0
    n_pair = 0
    for left, right in pairs:
        if not (
            _is_reliable(world[frame_a, left], float(visibilities[frame_a, left]), min_visibility)
            and _is_reliable(
                world[frame_a, right], float(visibilities[frame_a, right]), min_visibility
            )
            and _is_reliable(
                world[frame_b, left], float(visibilities[frame_b, left]), min_visibility
            )
            and _is_reliable(
                world[frame_b, right], float(visibilities[frame_b, right]), min_visibility
            )
        ):
            continue
        la, ra = (right, left) if state_a else (left, right)
        lb, rb = (right, left) if state_b else (left, right)
        c_keep += float(
            np.linalg.norm(world[frame_b, lb] - world[frame_a, la])
            + np.linalg.norm(world[frame_b, rb] - world[frame_a, ra])
        )
        c_flip += float(
            np.linalg.norm(world[frame_b, rb] - world[frame_a, la])
            + np.linalg.norm(world[frame_b, lb] - world[frame_a, ra])
        )
        n_pair += 1

    if n_pair == 0:
        return 0, 0.0
    return n_pair, (c_keep - c_flip) / n_pair


def fix_left_right_swaps(
    pose: PoseSequence,
    *,
    groups: Sequence[Sequence[tuple[int, int]]] = DEFAULT_SWAP_GROUPS,
    collapse_dist_m: float = SWAP_COLLAPSE_DIST_M,
    clean_dist_m: float = SWAP_CLEAN_DIST_M,
    penalty_m: float = SWAP_PENALTY_M,
    min_visibility: float = MIN_VISIBILITY,
    max_ref_age_s: float = SWAP_MAX_REF_AGE_S,
) -> tuple[PoseSequence, NDArray[np.bool_]]:
    """Corrige les inversions gauche/droite par groupe anatomique, sans muter `pose`.

    Les groupes dans `groups` doivent être disjoints deux à deux (chaque groupe est
    traité séquentiellement sur les tableaux copiés).

    Procède en trois étapes par groupe :
    1. Repérage à deux seuils sur la distance 3D moyenne `‖L − R‖` des paires fiables :
       - `< collapse_dist_m` : pose effondrée, invalidée à `NaN` (`visibilities = 0.0`, R2) ;
       - `[collapse_dist_m, clean_dist_m[` : bande grise conservée valide comme
         observation mais sautée comme borne d'ancrage pour franchir les images à
         mi-bascule d'un seul pas ;
       - `>= clean_dist_m` : image nette retenue comme ancre de décision.
    2. Décision par segment sur les ancres nettes : si une coupure sans observation
       valide non effondrée dépasse `max_ref_age_s + INTERP_GAP_TOL_S` ou si deux ancres
       consécutives n'ont aucune paire fiable en commun (`n_pair == 0`), un nouveau
       segment démarre ancré sur les étiquettes brutes (`False`, R2). Sur une bande grise
       continue dépassant `max_ref_age_s`, les ancres encadrantes sont comparées quand même
       (le gain ne dépend pas de la vitesse de croisement). Sinon, l'état bascule dès
       que `(c_direct - c_crossed) / n_pair > penalty_m`.
    3. Propagation sur les images intermédiaires (`n_valid == 0`, bande grise ou effondrées) :
       `swapped[t, g]` représente l'état d'orientation courant du segment (`True` = inversé,
       `False` = direct). Entre deux ancres nettes `a` et `b` du même segment :
       - si `state(a) != state(b)`, les images non effondrées intermédiaires sont
         invalidées à `NaN` (R2) ;
       - si `state(a) == state(b)`, une image grise dont le gain croisé par rapport à `a`
         ou `b` dépasse `penalty_m` (palier miroir gris) est invalidée à `NaN` (R2), et
         les autres images intermédiaires sont corrigées selon `state(a)`.

    Limites connues :
    - La continuité temporelle ne garantit pas l'étiquetage absolu (si MediaPipe démarre
      déjà inversé, ou bascule progressivement en profondeur sans que `‖L − R‖` descende
      sous `clean_dist_m`, le segment reste dans son état initial).
    - Un vrai demi-tour de 180° effectué entièrement pieds serrés dans la bande grise
      `[collapse_dist_m, clean_dist_m[` pendant plus de `max_ref_age_s` peut déclencher un
      faux échange (les ancres restant comparées à travers la bande grise continue).
    """
    if clean_dist_m < collapse_dist_m:
        raise ValueError(
            f"clean_dist_m ({clean_dist_m}) doit être >= collapse_dist_m ({collapse_dist_m})."
        )

    n_frames, _ = _validate_pose_arrays(pose.world_positions, pose.visibilities, pose.timestamps)
    if pose.image_positions.shape != pose.world_positions.shape:
        raise ValueError(
            f"image_positions doit avoir la forme {pose.world_positions.shape}, "
            f"reçu {pose.image_positions.shape}."
        )

    raw_world = pose.world_positions
    raw_visibilities = pose.visibilities
    world = raw_world.copy()
    image = pose.image_positions.copy()
    visibilities = raw_visibilities.copy()
    timestamps = pose.timestamps
    max_gap_s = max_ref_age_s + INTERP_GAP_TOL_S

    swapped = np.zeros((n_frames, len(groups)), dtype=bool)

    for g_idx, pairs in enumerate(groups):
        group_indices = list(dict.fromkeys(idx for pair in pairs for idx in pair))
        is_anchor = np.zeros(n_frames, dtype=bool)
        is_collapsed = np.zeros(n_frames, dtype=bool)
        is_grey = np.zeros(n_frames, dtype=bool)

        # 1. Repérage des ancres nettes, bandes grises et poses effondrées
        for t in range(n_frames):
            dists = [
                float(np.linalg.norm(raw_world[t, left] - raw_world[t, right]))
                for left, right in pairs
                if _is_reliable(
                    raw_world[t, left], float(raw_visibilities[t, left]), min_visibility
                )
                and _is_reliable(
                    raw_world[t, right], float(raw_visibilities[t, right]), min_visibility
                )
            ]
            if not dists:
                continue
            mean_dist = float(np.mean(dists))
            if mean_dist < collapse_dist_m:
                is_collapsed[t] = True
                _invalidate_group(world, image, visibilities, t, group_indices)
            elif mean_dist < clean_dist_m:
                is_grey[t] = True
            else:
                is_anchor[t] = True

        anchor_indices = np.flatnonzero(is_anchor)
        if anchor_indices.size == 0:
            continue

        valid_non_collapsed = is_anchor | is_grey

        # 2. Décision par segment sur les ancres nettes
        anchor_states = np.zeros(anchor_indices.size, dtype=bool)
        pair_connected = np.zeros(max(0, anchor_indices.size - 1), dtype=bool)
        for k in range(1, anchor_indices.size):
            prev_t = int(anchor_indices[k - 1])
            curr_t = int(anchor_indices[k])
            obs_sub = np.flatnonzero(valid_non_collapsed[prev_t : curr_t + 1]) + prev_t
            has_long_unobserved_gap = bool(np.any(np.diff(timestamps[obs_sub]) > max_gap_s))
            if has_long_unobserved_gap:
                anchor_states[k] = False
                continue

            prev_state = bool(anchor_states[k - 1])
            n_pair, gain = _pairwise_swap_gain(
                raw_world,
                raw_visibilities,
                prev_t,
                prev_state,
                curr_t,
                prev_state,
                pairs,
                min_visibility,
            )
            if n_pair == 0:
                anchor_states[k] = False
                continue

            pair_connected[k - 1] = True
            anchor_states[k] = (not prev_state) if gain > penalty_m else prev_state

        # Application des échanges sur les ancres nettes
        for k, t_arr in enumerate(anchor_indices):
            t = int(t_arr)
            state_k = bool(anchor_states[k])
            swapped[t, g_idx] = state_k
            if state_k:
                _swap_group_frame(world, image, visibilities, t, pairs)

        # 3. Propagation sur les images intermédiaires (avant, entre et après les ancres nettes)
        first_t = int(anchor_indices[0])
        for t in range(0, first_t):
            if is_collapsed[t]:
                continue
            if is_grey[t] and float(timestamps[first_t] - timestamps[t]) <= max_gap_s:
                n_pair, gain = _pairwise_swap_gain(
                    raw_world,
                    raw_visibilities,
                    first_t,
                    False,
                    t,
                    False,
                    pairs,
                    min_visibility,
                )
                if n_pair > 0 and gain > penalty_m:
                    _invalidate_group(world, image, visibilities, t, group_indices)

        for k in range(1, anchor_indices.size):
            prev_t = int(anchor_indices[k - 1])
            curr_t = int(anchor_indices[k])
            prev_state = bool(anchor_states[k - 1])
            curr_state = bool(anchor_states[k])
            within_segment = bool(pair_connected[k - 1])
            last_obs_t = prev_t
            expired = False

            for t in range(prev_t + 1, curr_t):
                if expired or float(timestamps[t] - timestamps[last_obs_t]) > max_gap_s:
                    expired = True
                    swapped[t, g_idx] = False
                    continue

                swapped[t, g_idx] = prev_state
                if valid_non_collapsed[t]:
                    last_obs_t = t
                if is_collapsed[t]:
                    continue

                if within_segment and prev_state != curr_state:
                    _invalidate_group(world, image, visibilities, t, group_indices)
                    continue

                if is_grey[t]:
                    n_prev, gain_prev = _pairwise_swap_gain(
                        raw_world,
                        raw_visibilities,
                        prev_t,
                        prev_state,
                        t,
                        prev_state,
                        pairs,
                        min_visibility,
                    )
                    n_curr, gain_curr = (
                        _pairwise_swap_gain(
                            raw_world,
                            raw_visibilities,
                            curr_t,
                            curr_state,
                            t,
                            prev_state,
                            pairs,
                            min_visibility,
                        )
                        if within_segment
                        else (0, 0.0)
                    )
                    if (n_prev > 0 and gain_prev > penalty_m) or (
                        n_curr > 0 and gain_curr > penalty_m
                    ):
                        _invalidate_group(world, image, visibilities, t, group_indices)
                        continue

                if prev_state:
                    _swap_group_frame(world, image, visibilities, t, pairs)

        last_t = int(anchor_indices[-1])
        last_state = bool(anchor_states[-1])
        last_obs_t = last_t
        expired = False
        for t in range(last_t + 1, n_frames):
            if expired or float(timestamps[t] - timestamps[last_obs_t]) > max_gap_s:
                expired = True
                swapped[t, g_idx] = False
                continue
            swapped[t, g_idx] = last_state
            if valid_non_collapsed[t]:
                last_obs_t = t
            if is_collapsed[t]:
                continue
            if is_grey[t]:
                n_last, gain_last = _pairwise_swap_gain(
                    raw_world,
                    raw_visibilities,
                    last_t,
                    last_state,
                    t,
                    last_state,
                    pairs,
                    min_visibility,
                )
                if n_last > 0 and gain_last > penalty_m:
                    _invalidate_group(world, image, visibilities, t, group_indices)
                    continue
            if last_state:
                _swap_group_frame(world, image, visibilities, t, pairs)

    return (
        PoseSequence(
            world_positions=world,
            image_positions=image,
            visibilities=visibilities,
            timestamps=pose.timestamps.copy(),
        ),
        swapped,
    )


def _validate_pose_arrays(
    positions: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    timestamps: NDArray[np.float64],
) -> tuple[int, int]:
    n_frames, n_landmarks = validate_positions_and_timestamps(positions, timestamps)
    if visibilities.shape != (n_frames, n_landmarks):
        raise ValueError(
            f"visibilities doit avoir la forme {(n_frames, n_landmarks)}, "
            f"reçu {visibilities.shape}."
        )
    return n_frames, n_landmarks
