import numpy as np
import pytest
from numpy.typing import NDArray

from hammer.pipeline.cleaning import fix_left_right_swaps, mark_missing
from hammer.pipeline.config import LEG_LANDMARK_PAIRS
from hammer.pipeline.pose import PoseSequence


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


def test_fix_left_right_swaps_recovers_block_inversion_and_stops_cleanly() -> None:
    """Scénario Tokyo en miniature : pieds écartés de 50 cm, inversés sur [4..7], puis normaux."""
    n_frames = 12
    n_landmarks = 33
    fps = 240.0

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / fps

    # Trajectoires continues : côté gauche à x = -0.25 + 0.01*t, droit à x = +0.25 + 0.01*t
    for t in range(n_frames):
        shift = 0.01 * t
        for left, right in LEG_LANDMARK_PAIRS:
            world[t, left] = (-0.25 + shift, 0.0, 0.0)
            world[t, right] = (0.25 + shift, 0.0, 0.0)
            image[t, left] = (0.2 + 0.01 * t, 0.8, 0.0)
            image[t, right] = (0.7 + 0.01 * t, 0.8, 0.0)
            visibilities[t, left] = 0.85
            visibilities[t, right] = 0.95

    expected_world = world.copy()
    expected_image = image.copy()
    expected_vis = visibilities.copy()

    # Injection d'une inversion durable sur les images 4 à 7 incluses
    for t in range(4, 8):
        for left, right in LEG_LANDMARK_PAIRS:
            world[t, [left, right]] = world[t, [right, left]]
            image[t, [left, right]] = image[t, [right, left]]
            visibilities[t, [left, right]] = visibilities[t, [right, left]]

    raw_pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    raw_world_snapshot = world.copy()

    corrected, swapped = fix_left_right_swaps(raw_pose)

    # Masque des échanges : exactement les images 4 à 7 pour l'unique groupe par défaut
    expected_swapped = np.zeros((n_frames, 1), dtype=bool)
    expected_swapped[4:8, 0] = True
    np.testing.assert_array_equal(swapped, expected_swapped)

    # Les 3 tableaux sont restaurés à l'identique des trajectoires d'origine
    np.testing.assert_allclose(corrected.world_positions, expected_world)
    np.testing.assert_allclose(corrected.image_positions, expected_image)
    np.testing.assert_allclose(corrected.visibilities, expected_vis)

    # La PoseSequence d'entrée n'a pas été mutée
    np.testing.assert_array_equal(raw_pose.world_positions, raw_world_snapshot)


def test_fix_left_right_swaps_ignores_expired_reference_after_long_gap() -> None:
    """Après un trou > max_ref_age_s, un demi-tour légitime ne doit pas déclencher d'échange."""
    n_frames = 4
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    # Trou de 0,20 s (> 0,1 s) entre l'image 0 et l'image 2
    timestamps = np.array([0.0, 0.01, 0.20, 0.21], dtype=np.float64)

    for left, right in LEG_LANDMARK_PAIRS:
        # Image 0 : position initiale
        world[0, left] = (-0.25, 0.0, 0.0)
        world[0, right] = (0.25, 0.0, 0.0)
        # Image 1 : jambe masquée
        visibilities[1, left] = 0.1
        visibilities[1, right] = 0.1
        # Images 2 et 3 : après 0,20 s, demi-tour légitime (positions échangées dans l'espace)
        world[2, left] = (0.25, 0.0, 0.0)
        world[2, right] = (-0.25, 0.0, 0.0)
        world[3, left] = (0.26, 0.0, 0.0)
        world[3, right] = (-0.24, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    corrected, swapped = fix_left_right_swaps(pose)

    assert not np.any(swapped)
    np.testing.assert_allclose(corrected.world_positions, world)


def test_fix_left_right_swaps_blocks_noisy_crossing_below_min_gain() -> None:
    """Pieds très proches (3 cm) avec bruit : le rapport passe, mais min_gain_m bloque."""
    n_frames = 2
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    for left, right in LEG_LANDMARK_PAIRS:
        world[0, left] = (-0.015, 0.0, 0.0)
        world[0, right] = (0.015, 0.0, 0.0)
        # Bruit au croisement : c_direct = 0.05 m, c_crossed = 0.01 m
        # (ratio 0.20 < 0.5, gain 0.04 <= 0.05)
        world[1, left] = (0.010, 0.0, 0.0)
        world[1, right] = (-0.010, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    corrected, swapped = fix_left_right_swaps(pose)
    assert not np.any(swapped)
    np.testing.assert_allclose(corrected.world_positions, world)

    # Vérification de discrimination : sans plancher, le rapport seul déclenche l'échange
    _, swapped_no_floor = fix_left_right_swaps(pose, min_gain_m=0.0)
    assert swapped_no_floor[1, 0]


def test_fix_left_right_swaps_unreliable_pair_neither_votes_nor_sets_reference() -> None:
    """Une paire à visibilité 0,1 ne doit ni déclencher d'échange ni devenir référence."""
    n_frames = 3
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    for left, right in LEG_LANDMARK_PAIRS:
        # Image 0 : référence fiable
        world[0, left] = (-0.25, 0.0, 0.0)
        world[0, right] = (0.25, 0.0, 0.0)
        # Image 1 : inversée mais non fiable (visibilité 0.1)
        world[1, left] = (0.25, 0.0, 0.0)
        world[1, right] = (-0.25, 0.0, 0.0)
        visibilities[1, left] = 0.1
        visibilities[1, right] = 0.1
        # Image 2 : retour normal, cohérent avec l'image 0 (et inversé par rapport à l'image 1)
        world[2, left] = (-0.24, 0.0, 0.0)
        world[2, right] = (0.24, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    corrected, swapped = fix_left_right_swaps(pose)

    assert not np.any(swapped)
    np.testing.assert_allclose(corrected.world_positions, world)


def test_fix_left_right_swaps_averages_gain_over_valid_pairs_only() -> None:
    """Avec 1 seule paire fiable sur 4 (écart 6 cm -> C_direct = 0,12 m), l'échange passe."""
    n_frames = 2
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.1, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    # 1 paire valide : 0,12 / 1 > 0,05 (passe), mais 0,12 / 4 = 0,03 <= 0,05 (échoue si len(pairs))
    left, right = LEG_LANDMARK_PAIRS[1]
    visibilities[:, [left, right]] = 0.9
    world[0, left] = (-0.03, 0.0, 0.0)
    world[0, right] = (0.03, 0.0, 0.0)
    world[1, left] = (0.03, 0.0, 0.0)
    world[1, right] = (-0.03, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    _, swapped = fix_left_right_swaps(pose)
    assert swapped[1, 0]


def test_fix_left_right_swaps_requires_both_sides_visible() -> None:
    """Si un seul côté d'une paire a une visibilité basse, la paire est exclue."""
    n_frames = 3
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    for left, right in LEG_LANDMARK_PAIRS:
        world[0, left] = (-0.25, 0.0, 0.0)
        world[0, right] = (0.25, 0.0, 0.0)
        # Image 1 : inversée, mais seul le côté gauche est peu visible
        world[1, left] = (0.25, 0.0, 0.0)
        world[1, right] = (-0.25, 0.0, 0.0)
        visibilities[1, left] = 0.1
        # Image 2 : retour normal
        world[2, left] = (-0.24, 0.0, 0.0)
        world[2, right] = (0.24, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    corrected, swapped = fix_left_right_swaps(pose)
    assert not np.any(swapped)
    np.testing.assert_allclose(corrected.world_positions[2], world[2])


def test_fix_left_right_swaps_ignores_nan_position_even_with_high_visibility() -> None:
    """Une position NaN à visibilité 0,9 ne doit pas empoisonner la référence."""
    n_frames = 3
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    for left, right in LEG_LANDMARK_PAIRS:
        world[0, left] = (-0.25, 0.0, 0.0)
        world[0, right] = (0.25, 0.0, 0.0)
        # Image 1 : NaN malgré visibilité 0,9 (ne doit pas écraser la référence)
        world[1, left] = (np.nan, 0.0, 0.0)
        world[1, right] = (0.25, 0.0, 0.0)
        # Image 2 : vraie inversion par rapport à l'image 0 (doit être échangée)
        world[2, left] = (0.25, 0.0, 0.0)
        world[2, right] = (-0.25, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    _, swapped = fix_left_right_swaps(pose)
    assert not swapped[1, 0]
    assert swapped[2, 0]
