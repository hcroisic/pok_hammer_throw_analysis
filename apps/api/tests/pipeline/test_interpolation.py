import numpy as np
import pytest
from numpy.typing import NDArray

from hammer.pipeline.interpolation import interpolate_short_gaps


def _make_circle_trajectory(
    n_frames: int,
    n_landmarks: int = 2,
    fps: float = 120.0,
    radius_m: float = 0.6,
    freq_hz: float = 2.5,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Génère un cercle de rayon 0,6 m à 2,5 tr/s dans le plan (x, y)."""
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    angles = 2.0 * np.pi * freq_hz * timestamps
    positions = np.zeros((n_frames, n_landmarks, 3), dtype=np.float64)
    for j in range(n_landmarks):
        phase = 0.5 * j
        positions[:, j, 0] = radius_m * np.cos(angles + phase)
        positions[:, j, 1] = radius_m * np.sin(angles + phase)
        positions[:, j, 2] = 0.1 * j
    return positions, timestamps


def test_interpolate_short_gaps_recovers_circle_ca4() -> None:
    """CA4 : à 120 i/s, un trou de 6 images (58,3 ms) est comblé à < 2 cm."""
    truth, timestamps = _make_circle_trajectory(n_frames=60, n_landmarks=1, fps=120.0)
    positions = truth.copy()
    positions[20:26, 0] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    expected_mask = np.zeros((60, 1), dtype=bool)
    expected_mask[20:26, 0] = True
    np.testing.assert_array_equal(interpolated, expected_mask)

    # Points fiables strictement inchangés
    np.testing.assert_allclose(filled[~expected_mask], truth[~expected_mask])

    # Erreur sur le trou court < 2 cm (une interpolation linéaire ferait ~6,2 cm)
    errors_m = np.linalg.norm(filled[20:26, 0] - truth[20:26, 0], axis=-1)
    assert float(np.max(errors_m)) < 0.02


def test_interpolate_short_gaps_leaves_long_gap_nan_and_isolates_segments() -> None:
    """CA5 : les trous longs restent NaN et isolent un îlot de 3 points fiables."""
    truth, timestamps = _make_circle_trajectory(n_frames=120, n_landmarks=1, fps=120.0)
    positions = truth.copy()

    # Deux trous longs de 40 images (~342 ms) encadrent un îlot de 3 points fiables (50, 51, 55)
    # contenant un trou court de 3 images [52..54] (~33 ms).
    # Globalement il y a 37 points fiables (>= 4), mais l'îlot isolé n'en a que 3 (< 4).
    positions[10:50, 0] = np.nan
    positions[52:55, 0] = np.nan
    positions[56:96, 0] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    # Les deux trous longs restent NaN (CA5)
    assert np.all(np.isnan(filled[10:50, 0]))
    assert np.all(np.isnan(filled[56:96, 0]))

    # L'îlot étant isolé à 3 points fiables, son trou court ne doit pas être interpolé
    # (une spline globale l'interpolerait, car la vidéo compte 37 points fiables au total).
    assert not np.any(interpolated[52:55, 0])
    assert np.all(np.isnan(filled[52:55, 0]))
    assert not np.any(interpolated)


def test_interpolate_short_gaps_boundary_12_over_120_is_stable() -> None:
    """Frontière 100 ms à 120 i/s : 11 images (12/120 s) comblées malgré l'arrondi, 12 refusées."""
    truth, timestamps = _make_circle_trajectory(n_frames=200, n_landmarks=1, fps=120.0)

    # Cherche un indice `a` où t[a + 12] - t[a] > 0.1 en float64
    drifted_starts = [a for a in range(10, 140) if float(timestamps[a + 12] - timestamps[a]) > 0.1]
    assert drifted_starts, "Aucun indice avec dérive flottante trouvé à 120 i/s."
    start_11 = drifted_starts[0]

    positions = truth.copy()
    positions[start_11 + 1 : start_11 + 12, 0] = np.nan  # 11 images -> dt = 12/120 = 0.1 s
    positions[160:172, 0] = np.nan  # 12 images -> dt = 13/120 ~ 0.1083 s > 0.1 s

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    assert np.all(interpolated[start_11 + 1 : start_11 + 12, 0])
    assert np.all(np.isfinite(filled[start_11 + 1 : start_11 + 12, 0]))
    errors_m = np.linalg.norm(
        filled[start_11 + 1 : start_11 + 12, 0] - truth[start_11 + 1 : start_11 + 12, 0],
        axis=-1,
    )
    assert float(np.max(errors_m)) < 0.02
    assert not np.any(interpolated[160:172, 0])
    assert np.all(np.isnan(filled[160:172, 0]))


def test_interpolate_short_gaps_does_not_extrapolate_edges() -> None:
    """Les trous en début et fin de vidéo restent NaN (pas d'extrapolation)."""
    truth, timestamps = _make_circle_trajectory(n_frames=40, n_landmarks=1, fps=120.0)
    positions = truth.copy()
    positions[0:3, 0] = np.nan
    positions[37:40, 0] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    assert np.all(np.isnan(filled[0:3, 0]))
    assert np.all(np.isnan(filled[37:40, 0]))
    assert not np.any(interpolated)


def test_interpolate_short_gaps_requires_min_segment_points() -> None:
    """Un segment isolé avec 3 points fiables n'est pas interpolé ; avec 4 points, il l'est."""
    truth, timestamps = _make_circle_trajectory(n_frames=120, n_landmarks=2, fps=120.0)
    positions = truth.copy()

    # Articulation 0 : 3 points fiables (indices 40, 41, 45) autour d'un trou court [42..44]
    positions[:40, 0] = np.nan
    positions[42:45, 0] = np.nan
    positions[46:, 0] = np.nan

    # Articulation 1 : 4 points fiables (indices 40, 41, 45, 46) autour du même trou court [42..44]
    positions[:40, 1] = np.nan
    positions[42:45, 1] = np.nan
    positions[47:, 1] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    assert np.all(np.isnan(filled[42:45, 0]))
    assert not np.any(interpolated[:, 0])

    assert np.all(np.isfinite(filled[42:45, 1]))
    assert np.all(interpolated[42:45, 1])


def test_interpolate_short_gaps_handles_landmarks_independently() -> None:
    """Un trou sur l'articulation 0 ne doit pas affecter l'articulation 1, et inversement."""
    truth, timestamps = _make_circle_trajectory(n_frames=80, n_landmarks=2, fps=120.0)
    positions = truth.copy()
    positions[10:16, 0] = np.nan
    positions[50:53, 1] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    expected_mask = np.zeros((80, 2), dtype=bool)
    expected_mask[10:16, 0] = True
    expected_mask[50:53, 1] = True
    np.testing.assert_array_equal(interpolated, expected_mask)

    # Chaque articulation reste intacte pendant le trou de l'autre
    np.testing.assert_allclose(filled[50:53, 0], truth[50:53, 0])
    np.testing.assert_allclose(filled[10:16, 1], truth[10:16, 1])


def test_interpolate_short_gaps_does_not_mutate_input() -> None:
    """Le tableau d'entrée ne doit jamais être modifié en place."""
    truth, timestamps = _make_circle_trajectory(n_frames=40, n_landmarks=1, fps=120.0)
    positions = truth.copy()
    positions[15:19, 0] = np.nan
    snapshot = positions.copy()

    interpolate_short_gaps(positions, timestamps)

    np.testing.assert_array_equal(np.isnan(positions), np.isnan(snapshot))
    np.testing.assert_allclose(positions[~np.isnan(snapshot)], snapshot[~np.isnan(snapshot)])


@pytest.mark.parametrize(
    ("positions", "timestamps", "expected_match"),
    [
        (np.zeros((5, 3), dtype=np.float64), np.arange(5, dtype=np.float64), "dimension 3"),
        (np.zeros((5, 1, 3), dtype=np.float64), np.arange(4, dtype=np.float64), "longueur"),
        (
            np.zeros((3, 1, 3), dtype=np.float64),
            np.array([0.0, np.nan, 0.2]),
            "valeurs finies",
        ),
        (
            np.zeros((3, 1, 3), dtype=np.float64),
            np.array([0.0, 0.1, 0.1]),
            "strictement croissant",
        ),
    ],
)
def test_interpolate_short_gaps_rejects_invalid_inputs(
    positions: NDArray[np.float64],
    timestamps: NDArray[np.float64],
    expected_match: str,
) -> None:
    """Les entrées mal formées ou aux timestamps invalides lèvent ValueError."""
    with pytest.raises(ValueError, match=expected_match):
        interpolate_short_gaps(positions, timestamps)


def test_interpolate_short_gaps_exact_on_cubic_polynomial() -> None:
    """Spline exacte (section 9) : un polynôme de degré 3 avec trou de 10 images a erreur < 1e-9."""
    n_frames = 30
    timestamps = np.arange(n_frames, dtype=np.float64) / 120.0
    truth = np.zeros((n_frames, 1, 3), dtype=np.float64)
    truth[:, 0, 0] = 2.0 * timestamps**3 - 0.5 * timestamps**2 + 0.3 * timestamps + 0.1
    truth[:, 0, 1] = -1.5 * timestamps**3 + timestamps - 0.2
    truth[:, 0, 2] = 0.8 * timestamps**3 + 0.4 * timestamps**2

    # Trou de 10 images (11/120 s <= 0,1 s) placé près du bord (après 2 points fiables)
    # pour que la condition aux bords "not-a-knot" soit discriminante face à "natural".
    positions = truth.copy()
    positions[2:12, 0] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    assert np.all(interpolated[2:12, 0])
    max_error = float(np.max(np.abs(filled[2:12, 0] - truth[2:12, 0])))
    assert max_error < 1e-9


def test_interpolate_short_gaps_treats_partial_nan_point_as_missing() -> None:
    """Un point dont une seule coordonnée vaut NaN est traité comme manquant d'un bloc."""
    truth, timestamps = _make_circle_trajectory(n_frames=40, n_landmarks=2, fps=120.0)
    positions = truth.copy()

    # Articulation 0 : point partiellement NaN seul dans son segment
    positions[15, 0, 0] = np.nan

    # Articulation 1 : même point partiellement NaN + un autre trou court dans le même segment
    # (avec np.any au lieu de np.all, SciPy lèverait ValueError sur le NaN restant)
    positions[15, 1, 0] = np.nan
    positions[22:25, 1] = np.nan

    filled, interpolated = interpolate_short_gaps(positions, timestamps)

    assert interpolated[15, 0]
    assert np.all(np.isfinite(filled[15, 0]))
    assert float(np.linalg.norm(filled[15, 0] - truth[15, 0])) < 0.01

    assert interpolated[15, 1]
    assert np.all(interpolated[22:25, 1])
    assert np.all(np.isfinite(filled[:, 1]))


def test_interpolate_short_gaps_rejects_min_segment_points_below_four() -> None:
    """min_segment_points < 4 doit lever une ValueError explicite."""
    positions, timestamps = _make_circle_trajectory(n_frames=10, n_landmarks=1, fps=120.0)
    with pytest.raises(ValueError, match="min_segment_points"):
        interpolate_short_gaps(positions, timestamps, min_segment_points=3)
