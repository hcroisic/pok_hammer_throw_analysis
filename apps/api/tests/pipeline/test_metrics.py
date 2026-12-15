"""Tests de spécification de T07f : vitesse des mains (§6.3) et rayon des bras (§6.4).

Trajectoires synthétiques construites en secondes, à réponse connue (fiche
`.scratch/T07f-vitesse-mains-rayon.md`). Les tests `test_q1_*` couvrent le repli sur un seul
poignet (décision provisoire Q1) ; les autres voient les deux poignets ensemble, ou aucun.
"""

from collections.abc import Callable

import numpy as np
import pytest
from numpy.typing import NDArray

from hammer.pipeline.config import HAND_SPEED_MIN_BOTH_RATIO, HAND_SPEED_WINDOW_S
from hammer.pipeline.metrics import (
    HandSpeed,
    arm_radius,
    hand_speed,
    turn_radius_summary,
    turn_speed_summary,
)

N_LANDMARKS = 33
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_WRIST, RIGHT_WRIST = 15, 16

WINDOW_S = HAND_SPEED_WINDOW_S  # fenêtre de Savitzky-Golay (§5 étape 5), en secondes
SHOULDER_MID = np.array([0.0, 0.0, 0.45])  # repère monde centré sur les hanches (m)


def _half_window_s(fps: float) -> float:
    """Demi-fenêtre réellement utilisée : longueur impaire la plus proche de WINDOW_S."""
    n = int(round(WINDOW_S * fps))
    n += 1 - n % 2
    return (n // 2) / fps


def _circle_sequence(
    *,
    fps: float,
    duration_s: float,
    radius_m: float,
    turns_per_s: float,
    phase_turns: Callable[[NDArray[np.float64]], NDArray[np.float64]] | None = None,
    tilt_deg: float = 35.0,
    wrist_spacing_m: float = 0.20,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    """Pₘ sur un cercle centré sur le milieu des épaules, dans un plan incliné de `tilt_deg`.

    Les deux poignets sont placés de part et d'autre de Pₘ, à ± `wrist_spacing_m / 2` selon la
    direction **radiale** : Pₘ reste exactement sur le cercle, mais un poignet seul tourne sur un
    cercle de r ± d/2 (rayon 0,50 ou 0,70 m, vitesse ω(r ± d/2)). Une implémentation qui
    prendrait un seul poignet au lieu de Pₘ échoue donc. Épaules fixes, écartées de 0,40 m.
    `phase_turns(t)`, si donné, remplace `turns_per_s * t` (phase en tours, ω variable).
    """
    n = int(round(duration_s * fps))
    t = np.arange(n, dtype=np.float64) / fps
    turns = phase_turns(t) if phase_turns is not None else turns_per_s * t
    theta = 2.0 * np.pi * turns
    tilt = np.radians(tilt_deg)
    u = np.array([1.0, 0.0, 0.0])
    v = np.array([0.0, np.cos(tilt), np.sin(tilt)])

    radial = np.cos(theta)[:, None] * u + np.sin(theta)[:, None] * v
    p_m = SHOULDER_MID + radius_m * radial
    positions = np.zeros((n, N_LANDMARKS, 3), dtype=np.float64)
    positions[:, LEFT_SHOULDER] = SHOULDER_MID + np.array([-0.20, 0.0, 0.0])
    positions[:, RIGHT_SHOULDER] = SHOULDER_MID + np.array([0.20, 0.0, 0.0])
    positions[:, LEFT_WRIST] = p_m + 0.5 * wrist_spacing_m * radial
    positions[:, RIGHT_WRIST] = p_m - 0.5 * wrist_spacing_m * radial
    interpolated = np.zeros((n, N_LANDMARKS), dtype=bool)
    return positions, t, interpolated


# --- Vitesse : exactitude (CA8) et invariance en cadence (R8) -------------------------------


def test_ca8_hand_speed_on_060m_circle_at_2_turns_per_s_120fps() -> None:
    """CA8 : cercle de 0,60 m à 2 tr/s, 120 i/s → v = 2π × 0,60 × 2 = 7,54 m/s à ± 1 %."""
    fps = 120.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.0
    )
    expected = 2.0 * np.pi * 0.60 * 2.0
    assert expected == pytest.approx(7.54, abs=0.005)

    speed = hand_speed(positions, t, interpolated)

    assert speed.speed_mps.shape == t.shape
    finite = np.isfinite(speed.speed_mps)
    assert finite.sum() > 0.8 * t.size
    np.testing.assert_allclose(speed.speed_mps[finite], expected, rtol=0.01)

    summary = turn_speed_summary(speed, t, start_frame=30, end_frame=90)
    assert summary.v_max_mps == pytest.approx(expected, rel=0.01)
    assert summary.t_v_max_s is not None
    assert 30 <= round(summary.t_v_max_s * fps) <= 90
    assert summary.low_confidence is False


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_hand_speed_r8_same_value_at_120_and_240_fps(fps: float) -> None:
    """Vitesse R8 : cercle de 0,60 m à 2,5 tr/s → 9,42 m/s à ± 1 % aux deux cadences."""
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    expected = 2.0 * np.pi * 0.60 * 2.5

    speed = hand_speed(positions, t, interpolated)
    summary = turn_speed_summary(
        speed, t, start_frame=int(round(0.2 * fps)), end_frame=int(round(0.8 * fps))
    )

    assert summary.v_max_mps == pytest.approx(expected, rel=0.01)


def test_hand_speed_cadence_invariance_between_120_and_240_fps() -> None:
    """R8 direct : v_max à 120 et 240 i/s diffèrent de moins de 1 % (décision T07f)."""
    results = []
    for fps in (120.0, 240.0):
        positions, t, interpolated = _circle_sequence(
            fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
        )
        speed = hand_speed(positions, t, interpolated)
        results.append(
            turn_speed_summary(
                speed, t, start_frame=int(round(0.2 * fps)), end_frame=int(round(0.8 * fps))
            ).v_max_mps
        )
    assert results[0] == pytest.approx(results[1], rel=0.01)


def test_turn_speed_summary_returns_true_maximum_and_its_instant() -> None:
    """v_max est bien le maximum : ω croissant, θ = 2π(f₀t + a t²/2) → v = 2πr(f₀ + a t).
    Sur le tour [0,2 ; 0,8 s], v_max = 2π × 0,60 × (2 + 0,8) = 10,56 m/s, atteint à 0,8 s."""
    fps = 240.0
    f0, accel = 2.0, 1.0  # tr/s et tr/s²
    positions, t, interpolated = _circle_sequence(
        fps=fps,
        duration_s=1.0,
        radius_m=0.60,
        turns_per_s=f0,
        phase_turns=lambda tt: f0 * tt + 0.5 * accel * tt**2,
    )
    start, end = int(round(0.2 * fps)), int(round(0.8 * fps))
    expected = 2.0 * np.pi * 0.60 * (f0 + accel * 0.8)

    speed = hand_speed(positions, t, interpolated)
    summary = turn_speed_summary(speed, t, start_frame=start, end_frame=end)

    assert summary.v_max_mps == pytest.approx(expected, rel=0.01)
    assert summary.t_v_max_s == pytest.approx(0.8, abs=1.0 / fps + 1e-9)


def test_turn_without_any_reliable_image_gives_no_speed() -> None:
    """Tour sans aucune image fiable (poignets NaN sur tout le tour) : v_max et son instant sont
    `None`, et le tour est en faible confiance (R3) ; pas de plantage."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    start, end = 60, 180
    positions[start - 20 : end + 21, [LEFT_WRIST, RIGHT_WRIST]] = np.nan

    speed = hand_speed(positions, t, interpolated)
    summary = turn_speed_summary(speed, t, start_frame=start, end_frame=end)

    assert summary.v_max_mps is None
    assert summary.t_v_max_s is None
    assert summary.low_confidence is True


# --- Rayon constant -------------------------------------------------------------------------


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_arm_radius_constant_circle_centered_on_shoulders(fps: float) -> None:
    """Rayon constant : Pₘ sur un cercle de 0,60 m centré sur le milieu des épaules, poignets
    écartés de 0,20 m selon le rayon → R_bras = 0,60 m à ± 1 cm sur chaque image (un poignet
    seul donnerait 0,50 ou 0,70 m)."""
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5, wrist_spacing_m=0.20
    )

    radius = arm_radius(positions, t, interpolated)

    assert radius.shape == t.shape
    assert np.all(np.isfinite(radius))
    np.testing.assert_allclose(radius, 0.60, atol=0.01)
    assert float(np.mean(radius)) == pytest.approx(0.60, abs=0.01)


# --- Exclusion (décision T09 du 2026-12-11, cadrage §6.3 et §6.4) ---------------------------


def test_interpolated_wrists_are_excluded_from_speed_and_radius() -> None:
    """Exclusion : les deux poignets interpolés sur 20 images, avec une valeur aberrante
    (+0,50 m) : ces images sont NaN, non fiables, et v_max ne voit pas l'aberration."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    bad = slice(110, 130)
    positions[bad, [LEFT_WRIST, RIGHT_WRIST], 0] += 0.50
    interpolated[bad, [LEFT_WRIST, RIGHT_WRIST]] = True
    expected = 2.0 * np.pi * 0.60 * 2.5

    speed = hand_speed(positions, t, interpolated)
    radius = arm_radius(positions, t, interpolated)

    assert np.all(np.isnan(speed.speed_mps[bad]))
    assert not np.any(speed.reliable[bad])
    assert np.all(np.isnan(radius[bad]))
    summary = turn_speed_summary(speed, t, start_frame=24, end_frame=216)
    assert summary.v_max_mps == pytest.approx(expected, rel=0.01)


def test_missing_wrists_nan_are_excluded_like_interpolated() -> None:
    """Point manquant = NaN (trou > 100 ms non interpolé) : même traitement que l'exclusion."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    gap = slice(100, 140)
    positions[gap, [LEFT_WRIST, RIGHT_WRIST]] = np.nan

    speed = hand_speed(positions, t, interpolated)
    radius = arm_radius(positions, t, interpolated)

    assert np.all(np.isnan(speed.speed_mps[gap]))
    assert not np.any(speed.reliable[gap])
    assert np.all(np.isnan(radius[gap]))


def test_interpolated_shoulder_excludes_radius_but_not_speed() -> None:
    """Q2 (décision T07f) : une épaule interpolée exclut le rayon, pas la vitesse des mains."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    bad = slice(110, 130)
    interpolated[bad, LEFT_SHOULDER] = True

    speed = hand_speed(positions, t, interpolated)
    radius = arm_radius(positions, t, interpolated)

    assert np.all(np.isnan(radius[bad]))
    assert np.all(np.isfinite(speed.speed_mps[bad]))
    assert np.all(speed.reliable[bad])


# --- Bords de fenêtre et segments trop courts (Q4, Q6) --------------------------------------


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_speed_is_nan_within_half_window_of_segment_edges(fps: float) -> None:
    """Q4/Q6 : la vitesse n'est pas donnée à moins d'une demi-fenêtre (en secondes) d'un bord
    de segment valide (début, fin, trou) ; ailleurs elle est donnée à ± 1 %."""
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    gap = (t >= 0.45) & (t < 0.55)
    positions[gap, LEFT_WRIST] = np.nan
    positions[gap, RIGHT_WRIST] = np.nan
    expected = 2.0 * np.pi * 0.60 * 2.5
    half = _half_window_s(fps)
    eps = 1e-9
    gap_start = float(t[gap][0])
    gap_end = float(t[gap][-1])

    speed = hand_speed(positions, t, interpolated)

    near_edge = (
        (t < t[0] + half - eps)
        | (t > t[-1] - half + eps)
        | ((t > gap_start - 1.0 / fps - half + eps) & (t < gap_end + 1.0 / fps + half - eps))
    )
    assert np.all(np.isnan(speed.speed_mps[near_edge]))
    assert not np.any(speed.reliable[near_edge])
    inner = ~near_edge
    assert inner.sum() > 0
    np.testing.assert_allclose(speed.speed_mps[inner], expected, rtol=0.01)
    assert np.all(speed.reliable[inner])


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_segment_shorter_than_window_gives_no_speed(fps: float) -> None:
    """Q4 : un îlot valide de 0,06 s (< fenêtre de 0,10 s) entre deux trous ne donne aucune
    vitesse (NaN) et compte comme non fiable."""
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    gap = ((t >= 0.30) & (t < 0.45)) | ((t >= 0.51) & (t < 0.70))
    island = (t >= 0.45) & (t < 0.51)
    positions[gap, LEFT_WRIST] = np.nan
    positions[gap, RIGHT_WRIST] = np.nan

    speed = hand_speed(positions, t, interpolated)

    assert np.all(np.isnan(speed.speed_mps[island]))
    assert not np.any(speed.reliable[island])


# --- R3 : drapeau de faible confiance -------------------------------------------------------


@pytest.mark.parametrize(("excluded_ratio", "expected_flag"), [(0.25, True), (0.15, False)])
def test_turn_speed_low_confidence_follows_reliable_ratio(
    excluded_ratio: float, expected_flag: bool
) -> None:
    """R3 : 25 % des images du tour non fiables → faible confiance ; 15 % → fiable.
    Le taux est compté sur les images du tour, bords de fenêtre compris."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.5, radius_m=0.60, turns_per_s=2.5
    )
    start, end = 60, 300  # tour de 1,0 s, loin des bords de la vidéo
    n_turn = end - start + 1
    half_frames = int(round(_half_window_s(fps) * fps))
    # Trou central dont la perte totale (trou + deux demi-fenêtres) vaut le taux visé
    gap_len = int(round(excluded_ratio * n_turn)) - 2 * half_frames
    assert gap_len > 0
    mid = (start + end) // 2
    gap = slice(mid - gap_len // 2, mid - gap_len // 2 + gap_len)
    positions[gap, [LEFT_WRIST, RIGHT_WRIST]] = np.nan

    speed = hand_speed(positions, t, interpolated)
    summary = turn_speed_summary(speed, t, start_frame=start, end_frame=end)

    unreliable = 1.0 - float(np.mean(speed.reliable[start : end + 1]))
    assert unreliable == pytest.approx(excluded_ratio, abs=0.02)
    assert summary.low_confidence is expected_flag

# --- Q1 : repli mono-poignet (décision provisoire T07f, 2026-12-15) -------------------------


def test_q1_single_wrist_speed_uses_own_segments_and_marks_unreliable() -> None:
    """Q1 : quand un seul poignet est fiable, `hand_speed` calcule la vitesse **de ce poignet**
    (pas d'un Pₘ reconstruit), signale `wrist_source` et marque `reliable=False`. Poignets
    écartés de 0,20 m selon le rayon : le droit tourne à 0,50 m, Pₘ à 0,60 m."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    only_right = (t >= 0.25) & (t < 0.75)
    positions[only_right, LEFT_WRIST] = np.nan

    speed = hand_speed(positions, t, interpolated)

    assert list(np.unique(speed.wrist_source[only_right])) == ["right"]
    assert not np.any(speed.reliable[only_right])
    inner_right = (t >= 0.35) & (t < 0.65)
    np.testing.assert_allclose(
        speed.speed_mps[inner_right], 2.0 * np.pi * 0.50 * 2.5, rtol=0.01
    )


def test_q1_wrist_source_transitions_have_no_jump_and_keep_coverage() -> None:
    """Q1 : 'both' → droit seul (100..159) → gauche seul (160..219) → 'both'. Chaque poignet est
    filtré sur **sa propre validité** (le droit est valide de 0 à 159 sans interruption) : pas
    de saut Pₘ ↔ poignet dans une fenêtre, et pas de trou d'une demi-fenêtre à chaque
    transition. Le droit tourne à 0,50 m, le gauche à 0,70 m."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.0
    )
    positions[100:160, LEFT_WRIST] = np.nan
    positions[160:220, RIGHT_WRIST] = np.nan
    omega = 2.0 * np.pi * 2.0

    speed = hand_speed(positions, t, interpolated)

    assert speed.wrist_source[50] == "both" and speed.reliable[50]
    assert speed.wrist_source[130] == "right" and not speed.reliable[130]
    assert speed.wrist_source[190] == "left" and not speed.reliable[190]
    assert speed.speed_mps[50] == pytest.approx(omega * 0.60, rel=0.01)
    assert speed.speed_mps[130] == pytest.approx(omega * 0.50, rel=0.01)
    assert speed.speed_mps[190] == pytest.approx(omega * 0.70, rel=0.01)
    # Pas de trou d'une demi-fenêtre au passage 'both' → droit seul : le droit est valide en
    # continu de 0 à 159, sa vitesse couvre 88..147 (seule sa vraie fin, 148..159, manque).
    assert np.all(np.isfinite(speed.speed_mps[88:148]))
    # Pas de pic parasite : rien au-dessus du poignet extérieur
    assert float(np.nanmax(speed.speed_mps)) <= omega * 0.70 * 1.01
    # Seules les images 'both' peuvent être fiables
    assert not np.any(speed.reliable[speed.wrist_source != "both"])


def test_q1_alternating_sources_still_give_speed() -> None:
    """Q1 (cas réel : 24 à 42 % d'images 'both') : le poignet gauche est vu en continu, le droit
    une plage de 15 images sur deux. Les plages 'both' sont trop courtes pour Pₘ, mais la
    vitesse du gauche reste donnée sur presque tout l'intérieur, signalée 'left'."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.0
    )
    for k in range(0, t.size, 30):
        positions[k : k + 15, RIGHT_WRIST] = np.nan

    speed = hand_speed(positions, t, interpolated)

    inner = slice(15, t.size - 15)
    assert float(np.mean(np.isfinite(speed.speed_mps[inner]))) > 0.95
    finite = np.isfinite(speed.speed_mps)
    assert set(np.unique(speed.wrist_source[finite])) == {"left"}
    np.testing.assert_allclose(speed.speed_mps[finite], 2.0 * np.pi * 0.70 * 2.0, rtol=0.01)
    assert not np.any(speed.reliable)


def test_q1_single_wrist_marked_interpolated_is_excluded() -> None:
    """Un poignet marqué `interpolated` (et non NaN) est exclu comme un poignet manquant."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    interpolated[60:180, LEFT_WRIST] = True

    speed = hand_speed(positions, t, interpolated)

    assert speed.wrist_source[120] == "right"
    assert not speed.reliable[120]
    assert speed.speed_mps[120] == pytest.approx(2.0 * np.pi * 0.50 * 2.5, rel=0.01)


def test_q1_turn_v_max_prefers_both_wrists_and_reports_its_source() -> None:
    """v_max (décision T07f) : pris sur les images 'both' s'il y en a, sinon sur un poignet
    seul ; sa source est exposée. Sans cette règle, le poignet extérieur (0,70 m) gonflerait
    v_max de 17 % sur un tour pourtant majoritairement 'both'."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.5, radius_m=0.60, turns_per_s=2.0
    )
    positions[150:190, RIGHT_WRIST] = np.nan  # gauche seul (extérieur) sur 40 images
    start, end = 30, 330

    speed = hand_speed(positions, t, interpolated)
    summary = turn_speed_summary(speed, t, start_frame=start, end_frame=end)

    assert summary.v_max_mps == pytest.approx(2.0 * np.pi * 0.60 * 2.0, rel=0.01)
    assert summary.v_max_source == "both"

    positions[:, RIGHT_WRIST] = np.nan  # plus aucune image 'both'
    speed = hand_speed(positions, t, interpolated)
    summary = turn_speed_summary(speed, t, start_frame=start, end_frame=end)
    assert summary.v_max_mps == pytest.approx(2.0 * np.pi * 0.70 * 2.0, rel=0.01)
    assert summary.v_max_source == "left"
    assert summary.low_confidence is True


def test_integer_interpolated_mask_is_honoured() -> None:
    """Un masque `interpolated` en entiers 0/1 (relu depuis JSON ou npz) n'est jamais ignoré."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    mask = interpolated.astype(np.uint8)
    mask[:, LEFT_WRIST] = 1

    speed = hand_speed(positions, t, mask)  # type: ignore[arg-type]
    radius = arm_radius(positions, t, mask)  # type: ignore[arg-type]

    assert "both" not in set(np.unique(speed.wrist_source))
    assert np.all(np.isnan(radius))


def test_float_interpolated_mask_is_rejected() -> None:
    """Un masque d'un type inattendu (flottants) lève une erreur plutôt que valoir « rien »."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    with pytest.raises(TypeError):
        hand_speed(positions, t, interpolated.astype(np.float64))


def test_single_frame_gives_nan_speed_without_error() -> None:
    """Une seule image : vitesse NaN, non fiable, sans exception."""
    positions, t, interpolated = _circle_sequence(
        fps=240.0, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    speed = hand_speed(positions[:1], t[:1], interpolated[:1])

    assert speed.speed_mps.shape == (1,)
    assert np.isnan(speed.speed_mps[0])
    assert not speed.reliable[0]


# --- Bruit (§5 : 0,17 m/s simulé) -----------------------------------------------------------


def test_hand_speed_rms_error_with_1cm_gaussian_noise_at_240fps() -> None:
    """Bruit : cercle de 0,60 m à 2,5 tr/s, bruit gaussien de 1 cm par axe sur Pₘ (le même sur
    les deux poignets), 240 i/s, graine fixée → erreur RMS de vitesse ≤ 0,2 m/s hors bords.
    Mesuré sur 50 graines : médiane 0,16 m/s (0,13 à 0,21) ; graine 0 retenue."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    noise = np.random.default_rng(0).normal(0.0, 0.01, size=(t.size, 3))
    positions[:, LEFT_WRIST] += noise
    positions[:, RIGHT_WRIST] += noise
    expected = 2.0 * np.pi * 0.60 * 2.5

    speed = hand_speed(positions, t, interpolated)

    finite = np.isfinite(speed.speed_mps)
    assert finite.sum() > 0.8 * t.size
    rms = float(np.sqrt(np.mean((speed.speed_mps[finite] - expected) ** 2)))
    assert rms <= 0.2


# --- Rayon : synthèse par tour et perte de rayon (Q3) ---------------------------------------


def _radial_dip(
    positions: NDArray[np.float64],
    t: NDArray[np.float64],
    depth_m: float,
    center_s: float,
    width_s: float,
) -> None:
    """Rapproche Pₘ du milieu des épaules d'un creux en cosinus (profondeur `depth_m`, durée
    totale `width_s` : descente puis remontée en `width_s / 2` chacune), selon le rayon."""
    shoulder_mid = 0.5 * (positions[:, LEFT_SHOULDER] + positions[:, RIGHT_SHOULDER])
    p_m = 0.5 * (positions[:, LEFT_WRIST] + positions[:, RIGHT_WRIST])
    radial = (p_m - shoulder_mid) / np.linalg.norm(p_m - shoulder_mid, axis=1)[:, None]
    inside = np.abs(t - center_s) < width_s / 2.0
    dip = np.where(
        inside, depth_m * 0.5 * (1.0 + np.cos(2.0 * np.pi * (t - center_s) / width_s)), 0.0
    )
    positions[:, LEFT_WRIST] -= dip[:, None] * radial
    positions[:, RIGHT_WRIST] -= dip[:, None] * radial


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_radius_loss_of_5cm_found_with_its_instant(fps: float) -> None:
    """Perte de rayon (Q3) : R_bras descend de 5 cm en 0,1 s puis remonte (creux centré à
    0,50 s) → plus forte perte = 5 cm à ± 1 cm, instant à ± 1 image ; moyenne du tour cohérente."""
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    _radial_dip(positions, t, depth_m=0.05, center_s=0.50, width_s=0.20)
    start, end = int(round(0.2 * fps)), int(round(0.8 * fps))

    radius = arm_radius(positions, t, interpolated)
    summary = turn_radius_summary(radius, t, start_frame=start, end_frame=end)

    assert summary.max_loss_m == pytest.approx(0.05, abs=0.01)
    assert summary.t_max_loss_s == pytest.approx(0.50, abs=1.0 / fps + 1e-9)
    # Moyenne exacte du creux sur le tour : 0,60 − 0,05 × 0,10 / 0,60
    assert summary.mean_m == pytest.approx(0.60 - 0.05 * 0.10 / 0.60, abs=0.005)
    assert summary.low_confidence is False


def test_radius_loss_is_measured_from_running_maximum_not_turn_start() -> None:
    """Q3 : la référence est le maximum courant du tour. Rayon qui monte de 0,55 à 0,65 m puis
    redescend à 0,60 m : perte = 5 cm (0,65 → 0,60), pas 0 (le rayon reste au-dessus du début)."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    target = np.interp(t, [0.0, 0.2, 0.5, 0.7, 1.0], [0.55, 0.55, 0.65, 0.60, 0.60])
    shoulder_mid = 0.5 * (positions[:, LEFT_SHOULDER] + positions[:, RIGHT_SHOULDER])
    p_m = 0.5 * (positions[:, LEFT_WRIST] + positions[:, RIGHT_WRIST])
    radial = (p_m - shoulder_mid) / 0.60
    shift = (target - 0.60)[:, None] * radial
    positions[:, LEFT_WRIST] += shift
    positions[:, RIGHT_WRIST] += shift
    start, end = int(round(0.1 * fps)), int(round(0.9 * fps))

    radius = arm_radius(positions, t, interpolated)
    summary = turn_radius_summary(radius, t, start_frame=start, end_frame=end)

    assert summary.max_loss_m == pytest.approx(0.05, abs=0.01)
    assert summary.t_max_loss_s is not None
    assert summary.t_max_loss_s >= 0.65


def test_radius_loss_noise_floor_with_1cm_noise() -> None:
    """Plancher de bruit : rayon constant + bruit de 1 cm par axe sur Pₘ → perte « fantôme »
    ≤ 3 cm (mesuré sur 50 graines à 240 i/s : 0,9 à 1,7 cm). Une perte sous ~ 2 cm n'est pas
    distinguable du bruit de MediaPipe : le seuil d'alerte (entraîneuse) doit être au-dessus."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    noise = np.random.default_rng(0).normal(0.0, 0.01, size=(t.size, 3))
    positions[:, LEFT_WRIST] += noise
    positions[:, RIGHT_WRIST] += noise

    radius = arm_radius(positions, t, interpolated)
    summary = turn_radius_summary(radius, t, start_frame=24, end_frame=216)

    assert summary.max_loss_m is not None
    assert summary.max_loss_m <= 0.03


def test_turn_radius_summary_without_reliable_image_gives_none() -> None:
    """Tour sans aucun rayon fiable : moyenne, perte et instant à `None`, faible confiance."""
    fps = 240.0
    positions, t, interpolated = _circle_sequence(
        fps=fps, duration_s=1.0, radius_m=0.60, turns_per_s=2.5
    )
    positions[40:200, [LEFT_WRIST, RIGHT_WRIST]] = np.nan

    radius = arm_radius(positions, t, interpolated)
    summary = turn_radius_summary(radius, t, start_frame=60, end_frame=180)

    assert summary.mean_m is None
    assert summary.max_loss_m is None
    assert summary.t_max_loss_s is None
    assert summary.low_confidence is True


def test_v_max_ignores_a_handful_of_both_images_far_from_the_peak() -> None:
    """Relecture T07f (M4) : 5 % d'images « both » en début de tour, pic sur un poignet seul.
    Les images « both » ne sont privilégiées que si elles couvrent au moins
    HAND_SPEED_MIN_BOTH_RATIO du tour ; sinon v_max est le pic, source « left »."""
    n = 200
    speed = np.full(n, 10.0)
    speed[150] = 20.0
    reliable = np.zeros(n, dtype=bool)
    reliable[:10] = True
    source = np.array(["left"] * n)
    source[:10] = "both"
    timestamps = np.arange(n) / 240.0

    summary = turn_speed_summary(HandSpeed(speed, reliable, source), timestamps, 0, n - 1)

    assert summary.v_max_mps == pytest.approx(20.0)
    assert summary.t_v_max_s == pytest.approx(150 / 240.0)
    assert summary.v_max_source == "left"
    assert summary.low_confidence
    assert HAND_SPEED_MIN_BOTH_RATIO == pytest.approx(0.5)
