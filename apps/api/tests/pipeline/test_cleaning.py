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


def test_fix_left_right_swaps_masks_collapsed_pair_without_swapping() -> None:
    """Pieds effondrés (3 cm < collapse_dist_m) : groupe à NaN, swapped conservé, pas de bascule."""
    n_frames = 6
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.full((n_frames, n_landmarks, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.9, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    for t in (0, 1, 4, 5):
        for left, right in LEG_LANDMARK_PAIRS:
            world[t, left] = (-0.25, 0.0, 0.0)
            world[t, right] = (0.25, 0.0, 0.0)

    # Images 2 et 3 : effondrement à 3 cm (< 0,16 m)
    for left, right in LEG_LANDMARK_PAIRS:
        world[2, left] = (-0.015, 0.0, 0.0)
        world[2, right] = (0.015, 0.0, 0.0)
        world[3, left] = (0.010, 0.0, 0.0)
        world[3, right] = (-0.010, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    corrected, swapped = fix_left_right_swaps(pose)

    assert not np.any(swapped)
    leg_indices = [idx for pair in LEG_LANDMARK_PAIRS for idx in pair]
    assert np.all(np.isnan(corrected.world_positions[2:4, leg_indices]))
    assert np.all(np.isnan(corrected.image_positions[2:4, leg_indices]))
    np.testing.assert_array_equal(corrected.visibilities[2:4, leg_indices], 0.0)
    np.testing.assert_allclose(corrected.world_positions[[0, 1, 4, 5]], world[[0, 1, 4, 5]])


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
    """Normalisation par n_valid et non len(pairs), indépendante des seuils par défaut."""
    n_frames = 2
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    visibilities = np.full((n_frames, n_landmarks), 0.1, dtype=np.float64)
    timestamps = np.arange(n_frames, dtype=np.float64) / 240.0

    # 1 paire valide écartée de 0,40 m -> gain = 0,80 m :
    # 0,80 / 1 > 0,50 (passe), alors que 0,80 / 4 = 0,20 <= 0,50 (échouerait)
    left, right = LEG_LANDMARK_PAIRS[1]
    visibilities[:, [left, right]] = 0.9
    world[0, left] = (-0.20, 0.0, 0.0)
    world[0, right] = (0.20, 0.0, 0.0)
    world[1, left] = (0.20, 0.0, 0.0)
    world[1, right] = (-0.20, 0.0, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )

    _, swapped = fix_left_right_swaps(pose, penalty_m=0.50)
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
    """Une position NaN à visibilité 0,9 n'empoisonne pas la référence et invalide le trou."""
    n_frames = 3
    n_landmarks = 33

    world = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    image = np.full((n_frames, n_landmarks, 3), 0.5, dtype=np.float64)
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

    corrected, swapped = fix_left_right_swaps(pose)
    assert not swapped[1, 0]
    assert swapped[2, 0]
    leg_indices = [idx for pair in LEG_LANDMARK_PAIRS for idx in pair]
    assert np.all(np.isnan(corrected.world_positions[1, leg_indices]))
    assert np.all(np.isnan(corrected.image_positions[1, leg_indices]))
    np.testing.assert_array_equal(corrected.visibilities[1, leg_indices], 0.0)


def _build_progressive_flip_sequence(fps: float, *, start_inverted: bool) -> PoseSequence:
    """Bascule progressive de 30 ms [0,05 ; 0,08 s] avec perte de visibilité des genoux."""
    n_frames = int(round(0.16 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    sign = -1.0 if start_inverted else 1.0
    t_start, t_end = 0.05, 0.08
    for i, t in enumerate(timestamps):
        if t <= t_start:
            u = 0.0
        elif t >= t_end:
            u = 1.0
        else:
            u = (t - t_start) / (t_end - t_start)
        x_left = sign * (-0.20 + 0.40 * u)
        x_right = -x_left
        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_left, 0.7, 0.0)
            world[i, right] = (x_right, 0.7, 0.0)
        # Les genoux (25, 26) passent sous min_visibility pendant la transition
        if 0.045 <= t <= 0.085:
            visibilities[i, [25, 26]] = 0.2

    return PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_handles_progressive_30ms_flip_consistently(fps: float) -> None:
    """Bascule progressive de 30 ms depuis l'état direct : R8 aux deux cadences, milieu à NaN."""
    pose = _build_progressive_flip_sequence(fps, start_inverted=False)
    corrected, swapped = fix_left_right_swaps(pose)

    ts = pose.timestamps
    # Avant la bascule (t < 0,05 s) : aucun échange et positions inchangées
    before = ts < 0.05
    assert np.any(before)
    assert not np.any(swapped[before, 0])
    np.testing.assert_allclose(corrected.world_positions[before], pose.world_positions[before])

    # Cœur R8 : le front montant vers True tombe dans la fenêtre physique [0,071 ; 0,080 s]
    # (largeur 9 ms ≈ 1 pas à 120 i/s) aux deux cadences, sans rebond ensuite
    assert not np.any(swapped[ts <= 0.070, 0])
    true_indices = np.flatnonzero(swapped[:, 0])
    assert true_indices.size > 0
    first_true = int(true_indices[0])
    assert 0.071 <= ts[first_true] <= 0.080
    assert np.all(swapped[first_true:, 0])

    after = ts > 0.08 + 1.0 / 120.0
    np.testing.assert_allclose(corrected.world_positions[after, 27, 0], -0.20, atol=1e-6)
    np.testing.assert_allclose(corrected.world_positions[after, 28, 0], 0.20, atol=1e-6)

    # Toutes les images non nettes de la bascule (effondrées < 0,16 m et grises [0,16 ; 0,25 m[
    # soit |x_L - x_R| < 0,25 m -> t in ]0,055625 ; 0,074375[) sont invalidées à NaN (R2)
    transition_band = (ts >= 0.056) & (ts <= 0.074)
    assert np.any(transition_band)
    leg_indices = [idx for pair in LEG_LANDMARK_PAIRS for idx in pair]
    assert np.all(np.isnan(corrected.world_positions[transition_band][:, leg_indices]))
    assert np.all(corrected.visibilities[transition_band][:, leg_indices] == 0.0)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_preserves_initial_inverted_state_across_progressive_flip(
    fps: float,
) -> None:
    """Segment déjà inversé (`swapped=True`) suivi d'une bascule progressive de 30 ms."""
    n_frames = int(round(0.14 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        if t < 0.020:
            # État initial direct : swapped = False
            x_left = -0.20
        elif t < 0.050:
            # Échange brutal -> le segment passe à swapped = True
            x_left = 0.20
        elif t <= 0.080:
            # Bascule progressive de 30 ms depuis l'état inversé vers les étiquettes brutes
            u = (t - 0.050) / 0.030
            x_left = 0.20 - 0.40 * u
        else:
            x_left = -0.20

        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_left, 0.7, 0.0)
            world[i, right] = (-x_left, 0.7, 0.0)
        if 0.055 <= t <= 0.075:
            visibilities[i, [25, 26]] = 0.2

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    corrected, swapped = fix_left_right_swaps(pose)

    in_inverted = (timestamps >= 0.020) & (timestamps < 0.050)
    assert np.any(in_inverted)
    assert np.all(swapped[in_inverted, 0])

    # Après la bascule progressive, swapped revient à False et les jambes restent à -0,20 / +0,20 m
    after = timestamps > 0.08 + 1.0 / 120.0
    assert np.any(after)
    assert not np.any(swapped[after, 0])
    np.testing.assert_allclose(corrected.world_positions[after, 27, 0], -0.20, atol=1e-6)
    np.testing.assert_allclose(corrected.world_positions[after, 28, 0], 0.20, atol=1e-6)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_keeps_inverted_state_when_n_valid_is_zero(fps: float) -> None:
    """Coupure courte (40 ms, un seul côté visible) dans une plage inversée : état maintenu."""
    n_frames = int(round(0.14 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        inv = t >= 0.02
        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (0.20 if inv else -0.20, 0.7, 0.0)
            world[i, right] = (-0.20 if inv else 0.20, 0.7, 0.0)
        # Pendant [0,05 ; 0,09 s] (< 0,10 s), le côté droit est masqué -> n_valid == 0
        if 0.05 <= t <= 0.09:
            for _, right in LEG_LANDMARK_PAIRS:
                visibilities[i, right] = 0.1

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    corrected, swapped = fix_left_right_swaps(pose)

    in_gap = (timestamps >= 0.05) & (timestamps <= 0.09)
    assert np.any(in_gap)
    assert np.all(swapped[in_gap, 0])
    # Le repère étiqueté gauche (+0,20 m) est replacé côté droit sur le trou
    np.testing.assert_allclose(corrected.world_positions[in_gap, 28, 0], 0.20, atol=1e-6)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_resets_inverted_state_after_long_unobserved_gap(fps: float) -> None:
    """Trou d'occlusion > max_ref_age_s (150 ms) depuis un état inversé : retour à False."""
    n_frames = int(round(0.24 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        if t < 0.020:
            x_l = -0.20
        elif t <= 0.040:
            x_l = 0.20
        elif t <= 0.190:
            x_l = 0.20
            visibilities[i, :] = 0.1
        else:
            x_l = 0.20
        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_l, 0.7, 0.0)
            world[i, right] = (-x_l, 0.7, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    _, swapped = fix_left_right_swaps(pose, max_ref_age_s=0.10)

    assert np.all(swapped[(timestamps >= 0.020) & (timestamps <= 0.040), 0])
    # Au-delà de 0,040 + 0,10 s = 0,140 s pendant l'occlusion et après réouverture -> False
    assert not np.any(swapped[timestamps > 0.141, 0])


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_respects_exact_max_ref_age_boundary(fps: float) -> None:
    """Frontière exacte 0,10 s (+1 ulp float64) maintenue, expirée un pas plus loin."""
    n_frames = int(round(0.30 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.1, dtype=np.float64)

    idx_exact = int(round(0.10 * fps))
    # k = 11 @120 i/s et k = 22 @240 i/s : écart float64 = 0.10000000000000002
    i_start = int(round(fps * 11.0 / 120.0))
    i_end = i_start + idx_exact
    assert timestamps[i_end] - timestamps[i_start] > 0.10

    for i in (i_start, i_end):
        for left, right in LEG_LANDMARK_PAIRS:
            visibilities[i, [left, right]] = 0.9
            world[i, left] = (-0.25 if i == i_start else 0.25, 0.7, 0.0)
            world[i, right] = (0.25 if i == i_start else -0.25, 0.7, 0.0)

    pose_exact = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    _, swapped_exact = fix_left_right_swaps(pose_exact, max_ref_age_s=0.10)
    assert swapped_exact[i_end, 0]

    # Un pas au-delà de 0,10 s -> référence expirée, nouveau segment ancré à False
    idx_late = i_end + 1
    visibilities_late = np.full((n_frames, 33), 0.1, dtype=np.float64)
    world_late = world.copy()
    for i in (i_start, idx_late):
        for left, right in LEG_LANDMARK_PAIRS:
            visibilities_late[i, [left, right]] = 0.9
            world_late[i, left] = (-0.25 if i == i_start else 0.25, 0.7, 0.0)
            world_late[i, right] = (0.25 if i == i_start else -0.25, 0.7, 0.0)

    pose_late = PoseSequence(
        world_positions=world_late,
        image_positions=image,
        visibilities=visibilities_late,
        timestamps=timestamps,
    )
    _, swapped_late = fix_left_right_swaps(pose_late, max_ref_age_s=0.10)
    assert not swapped_late[idx_late, 0]


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_guardrails_no_false_swap_on_turn_crossing_or_foot_gap(
    fps: float,
) -> None:
    """Garde-fous : croisement 3D (0,18 m), vrai demi-tour (0,40 s) et trou de pied (0,16 s)."""
    # 1. Croisement rapproché en 3D (d⊥ = 0,18 m >= 0,16 m) à ~5,5 m/s
    n_cross = int(round(0.10 * fps)) + 1
    ts_cross = np.arange(n_cross, dtype=np.float64) / fps
    w_cross = np.zeros((n_cross, 33, 3), dtype=np.float64)
    for i, t in enumerate(ts_cross):
        u = (t - 0.05) / 0.05
        for left, right in LEG_LANDMARK_PAIRS:
            w_cross[i, left] = (-0.275 * u, 0.7, 0.09)
            w_cross[i, right] = (0.275 * u, 0.7, -0.09)
    pose_cross = PoseSequence(
        world_positions=w_cross,
        image_positions=np.full((n_cross, 33, 3), 0.5, dtype=np.float64),
        visibilities=np.full((n_cross, 33), 0.9, dtype=np.float64),
        timestamps=ts_cross,
    )
    _, sw_cross = fix_left_right_swaps(pose_cross)
    assert not np.any(sw_cross)

    # 2. Vrai demi-tour de 180° en 0,40 s (rayon 0,25 m)
    n_turn = int(round(0.40 * fps)) + 1
    ts_turn = np.arange(n_turn, dtype=np.float64) / fps
    w_turn = np.zeros((n_turn, 33, 3), dtype=np.float64)
    for i, t in enumerate(ts_turn):
        theta = np.pi * (t / 0.40)
        for left, right in LEG_LANDMARK_PAIRS:
            w_turn[i, left] = (-0.25 * np.cos(theta), 0.7, -0.25 * np.sin(theta))
            w_turn[i, right] = (0.25 * np.cos(theta), 0.7, 0.25 * np.sin(theta))
    pose_turn = PoseSequence(
        world_positions=w_turn,
        image_positions=np.full((n_turn, 33, 3), 0.5, dtype=np.float64),
        visibilities=np.full((n_turn, 33), 0.9, dtype=np.float64),
        timestamps=ts_turn,
    )
    _, sw_turn = fix_left_right_swaps(pose_turn)
    assert not np.any(sw_turn)

    # 3. Trou d'un pied de 0,16 s pendant un appui sain (état initial False)
    n_gap = int(round(0.30 * fps)) + 1
    ts_gap = np.arange(n_gap, dtype=np.float64) / fps
    w_gap = np.zeros((n_gap, 33, 3), dtype=np.float64)
    vis_gap = np.full((n_gap, 33), 0.9, dtype=np.float64)
    for i, t in enumerate(ts_gap):
        for left, right in LEG_LANDMARK_PAIRS:
            w_gap[i, left] = (-0.22, 0.7, 0.0)
            w_gap[i, right] = (0.22, 0.7, 0.0)
        if 0.06 <= t <= 0.22:
            for _, right in LEG_LANDMARK_PAIRS:
                vis_gap[i, right] = 0.1
    pose_gap = PoseSequence(
        world_positions=w_gap,
        image_positions=np.full((n_gap, 33, 3), 0.5, dtype=np.float64),
        visibilities=vis_gap,
        timestamps=ts_gap,
    )
    _, sw_gap = fix_left_right_swaps(pose_gap)
    assert not np.any(sw_gap)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_exits_flip_consistently_with_midflip_frame_at_240fps(
    fps: float,
) -> None:
    """Sortie de bulle miroir avec une image à mi-bascule (0,18 m > 0,16 m) à 240 i/s seulement."""
    n_frames = int(round(0.10 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        if abs(t - 0.0625) < 1e-6:
            x_l, z_l = 0.02, 0.08774964387392122
        elif 0.025 <= t <= 0.060:
            x_l, z_l = 0.16, 0.0
        else:
            x_l, z_l = -0.16, 0.0

        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_l, 0.7, z_l)
            world[i, right] = (-x_l, 0.7, -z_l)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    _, swapped = fix_left_right_swaps(pose)

    in_flip = (timestamps >= 0.025) & (timestamps <= 0.060)
    assert np.any(in_flip)
    assert np.all(swapped[in_flip, 0])

    after = timestamps >= 0.065
    assert np.any(after)
    assert not np.any(swapped[after, 0])


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_keeps_real_crossing_with_grey_band_unchanged(
    fps: float,
) -> None:
    """Croisement réel en appui (bande grise 50 ms >= 0,18 m > 0,16 m) : aucun échange."""
    n_frames = int(round(0.14 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        tau = float(np.clip((t - 0.07) / 0.05, -1.0, 1.0))
        x_l = 0.275 * tau
        z_l = 0.09
        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_l, 0.7, z_l)
            world[i, right] = (-x_l, 0.7, -z_l)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    corrected, swapped = fix_left_right_swaps(pose)

    assert not np.any(swapped)
    np.testing.assert_allclose(corrected.world_positions, world)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_masks_grey_mirror_plateau_between_same_state_anchors(
    fps: float,
) -> None:
    """Palier miroir gris (0,20 m) entre deux ancres de même état : invalidé à NaN (R2)."""
    n_frames = int(round(0.10 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        if t < 0.020 or t > 0.070:
            # Ancres nettes saines : ||L - R|| = 0,40 m
            x_l, z_l = -0.20, 0.0
        elif 0.045 <= t <= 0.055:
            # Palier miroir dans la bande grise : ||L - R|| = 0,20 m mais étiquettes inversées
            x_l, z_l = 0.10, 0.0
        else:
            # Effondrement avant et après le palier : ||L - R|| = 0,10 m < 0,16 m
            x_l, z_l = 0.0, 0.05

        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_l, 0.7, z_l)
            world[i, right] = (-x_l, 0.7, -z_l)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    corrected, swapped = fix_left_right_swaps(pose)

    assert not np.any(swapped)
    plateau = (timestamps >= 0.045) & (timestamps <= 0.055)
    assert np.any(plateau)
    leg_indices = [idx for pair in LEG_LANDMARK_PAIRS for idx in pair]
    assert np.all(np.isnan(corrected.world_positions[plateau][:, leg_indices]))
    assert np.all(corrected.visibilities[plateau][:, leg_indices] == 0.0)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_compares_across_long_grey_band(fps: float) -> None:
    """Bande grise continue > max_ref_age_s (120 ms) : compare les ancres et maintient l'état."""
    n_frames = int(round(0.18 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)

    for i, t in enumerate(timestamps):
        if t < 0.020:
            # Ancre nette directe : ||L - R|| = 0,32 m
            x_l, z_l = -0.16, 0.0
        elif t <= 0.140:
            # Bande grise continue de 120 ms (> 0,10 s) : ||L - R|| = 0,20 m
            x_l, z_l = 0.0, 0.10
        else:
            # Ancre nette inversée après 120 ms : ||L - R|| = 0,32 m
            x_l, z_l = 0.16, 0.0

        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (x_l, 0.7, z_l)
            world[i, right] = (-x_l, 0.7, -z_l)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    corrected, swapped = fix_left_right_swaps(pose, max_ref_age_s=0.10)

    after = timestamps > 0.140
    assert np.any(after)
    assert np.all(swapped[after, 0])
    np.testing.assert_allclose(corrected.world_positions[after, 27, 0], -0.16, atol=1e-6)


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_fix_left_right_swaps_cuts_segment_when_anchors_share_no_reliable_pair(
    fps: float,
) -> None:
    """Deux ancres nettes sans paire fiable en commun (`n_pair == 0`) : coupure à False (R2)."""
    n_frames = int(round(0.08 * fps)) + 1
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.1, dtype=np.float64)

    for i, t in enumerate(timestamps):
        if t < 0.020:
            visibilities[i, [25, 26]] = 0.9
            world[i, 25] = (-0.20, 0.7, 0.0)
            world[i, 26] = (0.20, 0.7, 0.0)
        elif t < 0.040:
            # Inversion détectée sur les genoux seuls (swapped = True)
            visibilities[i, [25, 26]] = 0.9
            world[i, 25] = (0.20, 0.7, 0.0)
            world[i, 26] = (-0.20, 0.7, 0.0)
        else:
            # Genoux perdus, chevilles réapparaissent : n_pair == 0 avec l'ancre précédente
            visibilities[i, [27, 28]] = 0.9
            world[i, 27] = (-0.20, 0.7, 0.0)
            world[i, 28] = (0.20, 0.7, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    corrected, swapped = fix_left_right_swaps(pose)

    assert np.all(swapped[(timestamps >= 0.020) & (timestamps < 0.040), 0])
    after = timestamps >= 0.040
    assert np.any(after)
    assert not np.any(swapped[after, 0])
    np.testing.assert_allclose(corrected.world_positions[after, 27, 0], -0.20, atol=1e-6)


def test_fix_left_right_swaps_handles_multiple_disjoint_groups() -> None:
    """Deux groupes anatomiques disjoints sont corrigés indépendamment."""
    n_frames = 5
    timestamps = np.arange(n_frames, dtype=np.float64) / 120.0
    world = np.zeros((n_frames, 33, 3), dtype=np.float64)
    image = np.full((n_frames, 33, 3), 0.5, dtype=np.float64)
    visibilities = np.full((n_frames, 33), 0.9, dtype=np.float64)
    arm_pairs = ((13, 14), (15, 16))

    for i in range(n_frames):
        inv_legs = i >= 2
        for left, right in LEG_LANDMARK_PAIRS:
            world[i, left] = (0.20 if inv_legs else -0.20, 0.7, 0.0)
            world[i, right] = (-0.20 if inv_legs else 0.20, 0.7, 0.0)
        for left, right in arm_pairs:
            world[i, left] = (-0.20, 1.2, 0.0)
            world[i, right] = (0.20, 1.2, 0.0)

    pose = PoseSequence(
        world_positions=world,
        image_positions=image,
        visibilities=visibilities,
        timestamps=timestamps,
    )
    _, swapped = fix_left_right_swaps(pose, groups=(LEG_LANDMARK_PAIRS, arm_pairs))

    assert swapped.shape == (n_frames, 2)
    assert list(swapped[:, 0]) == [False, False, True, True, True]
    assert not np.any(swapped[:, 1])
