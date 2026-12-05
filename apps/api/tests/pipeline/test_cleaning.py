import numpy as np
import pytest
from numpy.typing import NDArray

from hammer.pipeline.cleaning import mark_missing


def test_mark_missing_rejects_aberrant_first_frame_and_keeps_following_frames() -> None:
    fps = 240.0
    n_frames = 5
    n_landmarks = 33
    wrist_right = 16

    positions = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    # Image 0 : erreur isolée (+50 cm) ; images 1..4 : mouvement cohérent (+2 cm/image = 4,8 m/s)
    positions[:, wrist_right, 0] = [0.50, 0.02, 0.04, 0.06, 0.08]

    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / fps

    positions_before = positions.copy()
    cleaned = mark_missing(positions, visibilities, timestamps)

    # Le tableau d'entrée ne doit pas être modifié en place
    np.testing.assert_array_equal(positions, positions_before)

    # Seule l'image 0 du poignet droit doit passer à NaN (les 32 autres points restent intacts)
    expected_nan_mask = np.zeros((n_frames, n_landmarks, 3), dtype=bool)
    expected_nan_mask[0, wrist_right, :] = True
    np.testing.assert_array_equal(np.isnan(cleaned), expected_nan_mask)

    # Les images 1 à 4 cohérentes doivent être conservées
    assert cleaned[1:, wrist_right, 0] == pytest.approx([0.02, 0.04, 0.06, 0.08])
    assert cleaned[1:, wrist_right, 1] == pytest.approx([0.0, 0.0, 0.0, 0.0])
    assert cleaned[1:, wrist_right, 2] == pytest.approx([0.0, 0.0, 0.0, 0.0])


def test_mark_missing_rejects_isolated_jump_after_confirmed_reference() -> None:
    fps = 240.0
    n_frames = 7
    n_landmarks = 33
    wrist_right = 16

    positions = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    # Mouvement régulier (+6 cm/image = 14,4 m/s) avec un saut isolé à l'image 4 (+50 cm)
    for i in range(n_frames):
        positions[i, wrist_right, 0] = 0.06 * i
    positions[4, wrist_right, 0] += 0.50  # saut aberrant isolé à l'image 4

    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / fps

    cleaned = mark_missing(positions, visibilities, timestamps)

    expected_nan_mask = np.zeros((n_frames, n_landmarks, 3), dtype=bool)
    expected_nan_mask[4, wrist_right, :] = True
    np.testing.assert_array_equal(np.isnan(cleaned), expected_nan_mask)

    kept_indices = [0, 1, 2, 3, 5, 6]
    assert cleaned[kept_indices, wrist_right, 0] == pytest.approx(
        [0.00, 0.06, 0.12, 0.18, 0.30, 0.36]
    )


def test_mark_missing_rule1_visibility_boundary() -> None:
    """Visibilité 0.5 gardée (borne incluse), 0.49 rejetée."""
    n_frames = 4
    positions = np.zeros((n_frames, 33, 3), dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    visibilities[1, 16] = 0.50
    visibilities[2, 16] = 0.49

    cleaned = mark_missing(positions, visibilities, timestamps)

    expected_nan_mask = np.zeros((n_frames, 33), dtype=bool)
    expected_nan_mask[2, 16] = True
    assert np.array_equal(np.isnan(cleaned).any(axis=-1), expected_nan_mask)


def test_mark_missing_rejects_unconfirmed_last_candidate() -> None:
    """Deux points séparés par un saut > 20 m/s : aucun n'est confirmé, tous deux rejetés."""
    n_frames = 2
    positions = np.zeros((n_frames, 33, 3), dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    positions[1, 16, 0] = 0.50  # 120 m/s > 20 m/s

    cleaned = mark_missing(positions, visibilities, timestamps)

    expected_nan_mask = np.zeros((n_frames, 33), dtype=bool)
    expected_nan_mask[:, 16] = True
    assert np.array_equal(np.isnan(cleaned).any(axis=-1), expected_nan_mask)


def test_mark_missing_good_bad_good_good_drops_first_good() -> None:
    """Limite connue : bon, faux, bon, bon -> NaN, NaN, gardé, gardé (acceptable selon R2)."""
    n_frames = 4
    positions = np.zeros((n_frames, 33, 3), dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    for i in range(n_frames):
        positions[i, 16, 0] = 0.02 * i
    positions[1, 16, 0] += 0.50  # faux à l'image 1

    cleaned = mark_missing(positions, visibilities, timestamps)

    expected_nan_mask = np.zeros((n_frames, 33), dtype=bool)
    expected_nan_mask[0, 16] = True
    expected_nan_mask[1, 16] = True
    assert np.array_equal(np.isnan(cleaned).any(axis=-1), expected_nan_mask)


@pytest.mark.parametrize(
    ("positions", "visibilities", "timestamps", "expected_match"),
    [
        # positions pas en 3D
        (np.zeros((3, 33)), np.ones((3, 33)), np.array([0.0, 1.0, 2.0]), "dimension 3"),
        # visibilities de mauvaise forme
        (np.zeros((3, 33, 3)), np.ones((3, 1)), np.array([0.0, 1.0, 2.0]), "visibilities"),
        # timestamps de mauvaise longueur
        (np.zeros((3, 33, 3)), np.ones((3, 33)), np.array([0.0, 1.0]), "timestamps doit avoir"),
        # timestamps égaux (ZeroDivisionError évité)
        (
            np.zeros((3, 33, 3)),
            np.ones((3, 33)),
            np.array([0.0, 1.0, 1.0]),
            "strictement croissant",
        ),
        # timestamps décroissants
        (
            np.zeros((3, 33, 3)),
            np.ones((3, 33)),
            np.array([0.0, 2.0, 1.0]),
            "strictement croissant",
        ),
        # timestamps avec NaN
        (np.zeros((3, 33, 3)), np.ones((3, 33)), np.array([0.0, np.nan, 2.0]), "valeurs finies"),
        # timestamps avec inf
        (np.zeros((3, 33, 3)), np.ones((3, 33)), np.array([0.0, 1.0, np.inf]), "valeurs finies"),
    ],
)
def test_mark_missing_rejects_invalid_inputs(
    positions: NDArray[np.float64],
    visibilities: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    expected_match: str,
) -> None:
    with pytest.raises(ValueError, match=expected_match):
        mark_missing(positions, visibilities, timestamps)
