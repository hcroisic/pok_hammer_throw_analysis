import numpy as np
from numpy.typing import NDArray

from hammer.pipeline.config import MAX_LANDMARK_SPEED_MPS, MIN_VISIBILITY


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
    if positions.ndim != 3:
        raise ValueError(f"positions doit être de dimension 3 (N, J, D), reçu : {positions.shape}")
    n_frames, n_landmarks, _ = positions.shape
    if visibilities.shape != (n_frames, n_landmarks):
        raise ValueError(
            f"visibilities doit avoir la forme {(n_frames, n_landmarks)}, "
            f"reçu : {visibilities.shape}"
        )
    if timestamps.shape != (n_frames,):
        raise ValueError(f"timestamps doit avoir la forme {(n_frames,)}, reçu : {timestamps.shape}")
    if not np.all(np.isfinite(timestamps)):
        raise ValueError("timestamps ne doit contenir que des valeurs finies.")
    if n_frames >= 2 and not np.all(np.diff(timestamps) > 0):
        raise ValueError("timestamps doit être strictement croissant.")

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
