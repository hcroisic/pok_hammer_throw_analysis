from typing import Literal

import numpy as np
import pytest
from numpy.typing import NDArray

from hammer.pipeline.events import (
    HandLowPoint,
    LowPointDetectionResult,
    SingleSupportPhase,
    SupportDetectionResult,
    TurnDetectionResult,
    TurnMetrics,
    UnreadableInterval,
    _estimate_pre_liftoff_level,
    check_handedness_anchoring,
    detect_hand_low_points,
    detect_single_support_phases,
    detect_turns,
    right_foot_height_tibia,
)

# Indices MediaPipe Pose utilisés par T07a
LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_KNEE = 25
RIGHT_KNEE = 26
LEFT_ANKLE = 27
RIGHT_ANKLE = 28
LEFT_HEEL = 29
RIGHT_HEEL = 30
LEFT_FOOT_INDEX = 31
RIGHT_FOOT_INDEX = 32
N_LANDMARKS = 33


def _make_standing_sequence(
    n_frames: int,
    *,
    fps: float = 240.0,
    image_size: tuple[int, int] = (432, 320),
    tibia_px: float = 50.0,
    ground_y_px: float = 300.0,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    """Construit une séquence synthétique avec deux pieds posés au sol et un tibia connu."""
    width, height = image_size
    timestamps = np.arange(n_frames, dtype=np.float64) / fps
    positions = np.full((n_frames, N_LANDMARKS, 3), 0.5, dtype=np.float64)
    interpolated = np.zeros((n_frames, N_LANDMARKS), dtype=bool)

    y_ground = ground_y_px / height
    y_knee = (ground_y_px - tibia_px) / height

    positions[:, [LEFT_KNEE, RIGHT_KNEE], 1] = y_knee
    positions[
        :, [LEFT_ANKLE, RIGHT_ANKLE, LEFT_HEEL, RIGHT_HEEL, LEFT_FOOT_INDEX, RIGHT_FOOT_INDEX], 1
    ] = y_ground
    positions[:, [LEFT_KNEE, LEFT_ANKLE, LEFT_HEEL, LEFT_FOOT_INDEX], 0] = 0.45
    positions[:, [RIGHT_KNEE, RIGHT_ANKLE, RIGHT_HEEL, RIGHT_FOOT_INDEX], 0] = 0.55
    return positions, timestamps, interpolated


def _add_lift_bump(
    positions: NDArray[np.float64],
    start: int,
    end: int,
    height_px: float,
    *,
    image_height: int = 320,
    foot: str = "right",
) -> None:
    """Lève un pied (talon + pointe) selon une demi-sinusoïde entre `start` et `end` inclus."""
    indices = np.arange(start, end + 1)
    profile = np.sin(np.pi * (indices - start) / (end - start))
    delta_y = (height_px / image_height) * profile
    landmarks = [RIGHT_HEEL, RIGHT_FOOT_INDEX] if foot == "right" else [LEFT_HEEL, LEFT_FOOT_INDEX]
    for lm in landmarks:
        positions[indices, lm, 1] -= delta_y


def test_detect_single_support_nominal_three_turns() -> None:
    """3 bosses propres : 3 phases détectées, bornes à ± 1 image, label_consistent = True."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(600, image_size=image_size)
    expected = [(60, 130), (240, 305), (420, 480)]
    for start, end in expected:
        _add_lift_bump(positions, start, end, height_px=25.0, image_height=image_size[1])

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)
    phases = result.phases

    assert result.unreadable_intervals == []
    assert all(p.has_internal_gap is False for p in result.phases)
    assert len(phases) == 3
    for phase, (start, end) in zip(phases, expected, strict=True):
        assert phase.liftoff_frame is not None and abs(phase.liftoff_frame - start) <= 1
        assert phase.touchdown_frame is not None and abs(phase.touchdown_frame - end) <= 1
        assert phase.liftoff_time_s == pytest.approx(timestamps[phase.liftoff_frame])
        assert phase.touchdown_time_s == pytest.approx(timestamps[phase.touchdown_frame])
        assert phase.duration_s == pytest.approx(
            timestamps[phase.touchdown_frame] - timestamps[phase.liftoff_frame]
        )
        assert phase.lifted_label == "right"
        assert phase.label_consistent is True
        assert phase.has_interpolated_boundary is False


def test_detect_single_support_hysteresis_bridges_mid_air_dip() -> None:
    """Un creux bref sous le seuil haut mais au-dessus du seuil bas reste une seule phase."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, image_size=image_size, tibia_px=50.0
    )
    _add_lift_bump(positions, 60, 140, height_px=25.0, image_height=image_size[1])
    # Creux à 10 px (= 0,20 tibia : sous 0,30 mais au-dessus de 0,15) au milieu de la bosse
    y_dip = (300.0 - 10.0) / image_size[1]
    positions[95:105, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = y_dip

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 60) <= 1
    assert phases[0].touchdown_frame is not None and abs(phases[0].touchdown_frame - 140) <= 1


def test_detect_single_support_rejects_short_spike() -> None:
    """Un pic au-dessus du seuil haut durant moins de min_duration_s (40 ms) est ignoré."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(200, image_size=image_size)
    # 10 images à 240 i/s ≈ 41,7 ms < 100 ms
    _add_lift_bump(positions, 80, 90, height_px=25.0, image_height=image_size[1])

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert phases == []


def test_detect_single_support_rejects_short_spike_at_video_edge() -> None:
    """Un pic bref (~30 ms) au-dessus de 0,30 tibia collé à l'image 0 reste rejeté."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        200, fps=240.0, image_size=image_size
    )
    # Pic de 25 px (0,50 tibia) à l'image 0 qui retombe au sol en 7 images (~29 ms < 100 ms)
    ramp_px = np.linspace(25.0, 0.0, 8)
    positions[0:8, RIGHT_HEEL, 1] -= ramp_px / image_size[1]
    positions[0:8, RIGHT_FOOT_INDEX, 1] -= ramp_px / image_size[1]

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []


def test_detect_single_support_ignores_heel_pivot_bump() -> None:
    """Si seule la pointe gauche monte pendant que son talon reste au sol, aucune phase détectée."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(200, image_size=image_size)
    indices = np.arange(50, 110)
    profile = np.sin(np.pi * (indices - 50) / 60)
    # Pointe gauche monte de 25 px, mais talon gauche reste au sol
    positions[indices, LEFT_FOOT_INDEX, 1] -= (25.0 / image_size[1]) * profile

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert phases == []


def test_detect_single_support_flank_descent_resists_noise() -> None:
    """Avec un bruit de ± 1 px (graine fixe), la datation reste à ± 2 images des vrais bords."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        250, image_size=image_size, tibia_px=50.0
    )
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1])

    rng = np.random.default_rng(0)
    noise_px = rng.uniform(-1.0, 1.0, size=(250, 4))
    positions[:, [LEFT_HEEL, RIGHT_HEEL, LEFT_FOOT_INDEX, RIGHT_FOOT_INDEX], 1] += (
        noise_px / image_size[1]
    )

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 60) <= 2
    assert phases[0].touchdown_frame is not None and abs(phases[0].touchdown_frame - 130) <= 2


def test_detect_single_support_is_scale_invariant() -> None:
    """Un athlète petit (tibia 15 px, bosse 7,5 px) donne la même détection qu'à grande échelle."""
    small_size = (432, 320)
    pos_small, ts, interp = _make_standing_sequence(250, image_size=small_size, tibia_px=15.0)
    _add_lift_bump(pos_small, 60, 130, height_px=7.5, image_height=small_size[1])

    large_size = (864, 640)
    pos_large, _, _ = _make_standing_sequence(
        250, image_size=large_size, tibia_px=100.0, ground_y_px=600.0
    )
    _add_lift_bump(pos_large, 60, 130, height_px=50.0, image_height=large_size[1])

    phases_small = detect_single_support_phases(pos_small, ts, interp, small_size).phases
    phases_large = detect_single_support_phases(pos_large, ts, interp, large_size).phases

    assert len(phases_small) == 1
    assert len(phases_large) == 1
    assert phases_small[0].liftoff_frame == phases_large[0].liftoff_frame
    assert phases_small[0].touchdown_frame == phases_large[0].touchdown_frame


def test_detect_single_support_flags_mirror_label_flip() -> None:
    """Sur 3 tours avec inversion au tour 2 (R, L, R),
    les 3 sont détectés et seul le 2e est incohérent."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(600, image_size=image_size)
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1], foot="right")
    _add_lift_bump(positions, 240, 305, height_px=25.0, image_height=image_size[1], foot="left")
    _add_lift_bump(positions, 420, 480, height_px=25.0, image_height=image_size[1], foot="right")

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 3
    assert [p.lifted_label for p in phases] == ["right", "left", "right"]
    assert [p.label_consistent for p in phases] == [True, False, True]


def test_detect_single_support_marks_tie_as_inconsistent() -> None:
    """Avec 2 phases en égalité (R puis L), aucune majorité :
    les deux ont label_consistent = False."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(400, image_size=image_size)
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1], foot="right")
    _add_lift_bump(positions, 240, 310, height_px=25.0, image_height=image_size[1], foot="left")

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 2
    assert [p.label_consistent for p in phases] == [False, False]


def test_detect_single_support_propagates_interpolated_flag() -> None:
    """R1 : une borne tombant sur une image interpolée met has_interpolated_boundary à True."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(400, image_size=image_size)
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1])
    _add_lift_bump(positions, 220, 290, height_px=25.0, image_height=image_size[1])
    # Marque la zone du lever de la 1re phase comme interpolée
    interpolated[58:64, RIGHT_FOOT_INDEX] = True

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 2
    assert phases[0].has_interpolated_boundary is True
    assert phases[1].has_interpolated_boundary is False


def test_detect_single_support_splits_phase_broken_by_nan_gap() -> None:
    """Un trou NaN (> 100 ms) au milieu d'une bosse conserve chaque moitié avec sa borne
    intacte, met la borne coupée à None, et trace l'intervalle illisible (CA5)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(300, image_size=image_size)
    _add_lift_bump(positions, 60, 160, height_px=25.0, image_height=image_size[1])
    positions[95:125, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    first, second = result.phases
    assert first.liftoff_frame is not None and abs(first.liftoff_frame - 60) <= 2
    assert first.touchdown_frame is None
    assert first.duration_s is None
    assert second.liftoff_frame is None
    assert second.touchdown_frame is not None and abs(second.touchdown_frame - 160) <= 2
    assert second.duration_s is None

    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 94
    assert result.unreadable_intervals[0].end_frame == 125


def test_detect_single_support_handles_edge_phases_with_none_bounds() -> None:
    """Une bosse déjà en l'air au début ou encore en l'air à la fin met la borne
    manquante à None."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(300, image_size=image_size)
    # Commence en l'air (pose vers 60) et finit en l'air (lever vers 240)
    positions[0:60, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] -= 25.0 / image_size[1]
    positions[240:300, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] -= 25.0 / image_size[1]

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 2
    assert phases[0].liftoff_frame is None
    assert phases[0].touchdown_frame is not None
    assert phases[0].duration_s is None

    assert phases[1].liftoff_frame is not None
    assert phases[1].touchdown_frame is None
    assert phases[1].duration_s is None


def test_detect_single_support_returns_empty_when_no_lift() -> None:
    """Sans aucun lever, la fonction renvoie une liste vide sans erreur."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(150, image_size=image_size)

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert result.unreadable_intervals == []


@pytest.mark.parametrize(
    ("image_size", "expected_match"),
    [
        ((0, 320), "image_size"),
        ((432, -10), "image_size"),
    ],
)
def test_detect_single_support_rejects_invalid_image_size(
    image_size: tuple[int, int],
    expected_match: str,
) -> None:
    """Un image_size non positif lève ValueError."""
    positions, timestamps, interpolated = _make_standing_sequence(20)
    with pytest.raises(ValueError, match=expected_match):
        detect_single_support_phases(positions, timestamps, interpolated, image_size)


def test_detect_single_support_rejects_inconsistent_shapes() -> None:
    """Des formes incohérentes entre positions, timestamps et interpolated lèvent ValueError."""
    positions, timestamps, interpolated = _make_standing_sequence(20)

    with pytest.raises(ValueError, match="longueur"):
        detect_single_support_phases(positions, timestamps[:-1], interpolated, (432, 320))

    with pytest.raises(ValueError, match="interpolated"):
        detect_single_support_phases(positions, timestamps, interpolated[:-1], (432, 320))

    with pytest.raises(ValueError, match="33"):
        detect_single_support_phases(
            positions[:, :10, :], timestamps, interpolated[:, :10], (432, 320)
        )


def test_detect_single_support_does_not_merge_preceding_pivot_bump() -> None:
    """Une bosse de pivot (0,13 tibia) collée avant le lever ne doit pas décaler la datation."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        250, image_size=image_size, tibia_px=tibia_px
    )

    # Bosse de pivot de 0,13 tibia (6,5 px) sur 44..68, collée au lever (60..130) :
    # le col à la jonction reste à 3,96 px (> plancher 3,0 px).
    pivot_idx = np.arange(44, 69)
    pivot_profile = (0.13 * tibia_px / image_size[1]) * np.sin(np.pi * (pivot_idx - 44) / 24)
    lift_idx = np.arange(60, 131)
    lift_profile = (25.0 / image_size[1]) * np.sin(np.pi * (lift_idx - 60) / 70)

    y_ground = 300.0 / image_size[1]
    y_right = np.full(250, y_ground, dtype=np.float64)
    y_right[pivot_idx] = np.minimum(y_right[pivot_idx], y_ground - pivot_profile)
    y_right[lift_idx] = np.minimum(y_right[lift_idx], y_ground - lift_profile)
    positions[:, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = y_right[:, None]

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 63) <= 2
    assert phases[0].touchdown_frame is not None and abs(phases[0].touchdown_frame - 130) <= 2


def test_detect_single_support_merges_mid_air_dip_below_low_threshold() -> None:
    """Un creux en vol à 0,12 tibia (< seuil bas) ne doit pas créer de fausse pose."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        250, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 60, 160, height_px=25.0, image_height=image_size[1])
    # Creux à 0,12 tibia (= 6,0 px < seuil bas 7,5 px, mais pied toujours en l'air)
    y_dip = (300.0 - 0.12 * tibia_px) / image_size[1]
    positions[95:106, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = y_dip

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 60) <= 2
    assert phases[0].touchdown_frame is not None and abs(phases[0].touchdown_frame - 160) <= 2


def test_detect_single_support_lookahead_bridges_flank_pause() -> None:
    """La fenêtre de patience traverse une pause courte (~12 ms) sur le flanc montant."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        250, image_size=image_size, tibia_px=tibia_px
    )
    # Montée initiale (60..66) jusqu'à 0,13 tibia, pause plate (66..68 = ~8-12 ms),
    # puis reprise franche jusqu'à 0,50 tibia (69..95).
    y_ground = 300.0 / image_size[1]
    h_px = np.zeros(250, dtype=np.float64)
    h_px[60:67] = np.linspace(0.0, 6.5, 7)
    h_px[67:69] = 6.5
    h_px[69:96] = np.linspace(7.5, 25.0, 27)
    h_px[96:141] = np.linspace(25.0, 0.0, 45)
    positions[:, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = (y_ground - h_px / image_size[1])[:, None]

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    # Sans patience (flank_lookahead_s=0), la datation s'arrête sur la pause vers 69-70.
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 60) <= 2


def test_detect_single_support_ignores_heel_lift_while_toe_stays_down() -> None:
    """H7 : un talon droit qui décolle avant la pointe ne déclenche pas de lever."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(250, image_size=image_size)
    # Le talon droit monte seul de 25 px pendant 30 images (30..60), puis tout le pied se lève.
    pre_idx = np.arange(30, 61)
    positions[pre_idx, RIGHT_HEEL, 1] -= (25.0 / image_size[1]) * np.linspace(0.0, 1.0, 31)
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1])

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    # Si on utilisait le talon seul, le lever serait daté vers 30 au lieu de 60.
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 60) <= 2


def test_detect_single_support_propagates_interpolated_flag_on_touchdown() -> None:
    """R1 : une pose tombant sur une image interpolée met has_interpolated_boundary à True."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(300, image_size=image_size)
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1])
    # Seule la zone de la pose est interpolée (pas le lever).
    interpolated[127:133, RIGHT_FOOT_INDEX] = True

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    assert phases[0].has_interpolated_boundary is True


def test_detect_single_support_is_consistent_across_framerates() -> None:
    """R8 : même mouvement en secondes à 120 i/s et 240 i/s -> mêmes instants (en s)."""
    image_size = (432, 320)
    # Mouvement sur 1,5 s : bosse de 0,25 s à 0,55 s (durée 0,30 s) + pic bref de 0,05 s.
    pos_240, ts_240, interp_240 = _make_standing_sequence(360, fps=240.0, image_size=image_size)
    _add_lift_bump(pos_240, 60, 132, height_px=25.0, image_height=image_size[1])
    _add_lift_bump(pos_240, 240, 252, height_px=25.0, image_height=image_size[1])

    pos_120, ts_120, interp_120 = _make_standing_sequence(180, fps=120.0, image_size=image_size)
    _add_lift_bump(pos_120, 30, 66, height_px=25.0, image_height=image_size[1])
    _add_lift_bump(pos_120, 120, 126, height_px=25.0, image_height=image_size[1])

    phases_240 = detect_single_support_phases(pos_240, ts_240, interp_240, image_size).phases
    phases_120 = detect_single_support_phases(pos_120, ts_120, interp_120, image_size).phases

    assert len(phases_240) == 1
    assert len(phases_120) == 1
    assert phases_120[0].liftoff_time_s == pytest.approx(phases_240[0].liftoff_time_s, abs=0.015)
    assert phases_120[0].touchdown_time_s == pytest.approx(
        phases_240[0].touchdown_time_s, abs=0.015
    )


def test_detect_single_support_does_not_merge_post_touchdown_perspective_bump() -> None:
    """Un écart de perspective (pied posé plus bas) après la pose ne doit pas la décaler."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        250, image_size=image_size, tibia_px=tibia_px
    )
    # Appui simple nominal : pied droit plus haut (y plus petit) de 60 à 130.
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1], foot="right")

    # Juste après la pose (132..152), le pied droit apparaît plus bas (perspective : +0,18 tibia).
    persp_idx = np.arange(132, 153)
    persp_profile = (0.18 * tibia_px / image_size[1]) * np.sin(np.pi * (persp_idx - 132) / 20)
    positions[persp_idx, RIGHT_HEEL, 1] += persp_profile
    positions[persp_idx, RIGHT_FOOT_INDEX, 1] += persp_profile

    phases = detect_single_support_phases(positions, timestamps, interpolated, image_size).phases

    assert len(phases) == 1
    assert phases[0].liftoff_frame is not None and abs(phases[0].liftoff_frame - 60) <= 2
    assert phases[0].touchdown_frame is not None and abs(phases[0].touchdown_frame - 130) <= 2


def test_detect_single_support_ca5_traces_full_occlusion_without_inventing_phase() -> None:
    """CA5 : 40 images masquées à 120 i/s couvrant un appui simple ne créent pas de phase
    mais tracent l'intervalle illisible (41/120 s ≈ 342 ms)."""
    image_size = (432, 320)
    fps = 120.0
    positions, timestamps, interpolated = _make_standing_sequence(
        240, fps=fps, image_size=image_size
    )
    _add_lift_bump(positions, 60, 90, height_px=25.0, image_height=image_size[1])
    positions[55:95, [LEFT_HEEL, RIGHT_HEEL, LEFT_FOOT_INDEX, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 1
    interval = result.unreadable_intervals[0]
    assert interval.start_frame == 54
    assert interval.end_frame == 95
    assert interval.start_time_s == pytest.approx(timestamps[54])
    assert interval.end_time_s == pytest.approx(timestamps[95])
    assert interval.duration_s == pytest.approx(41.0 / fps)


def test_detect_single_support_ca5_traces_single_foot_occlusion() -> None:
    """CA5 : masquer uniquement le pied droit (talon + pointe) rend aussi l'intervalle illisible."""
    image_size = (432, 320)
    fps = 120.0
    positions, timestamps, interpolated = _make_standing_sequence(
        240, fps=fps, image_size=image_size
    )
    _add_lift_bump(positions, 60, 90, height_px=25.0, image_height=image_size[1])
    positions[55:95, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 54
    assert result.unreadable_intervals[0].end_frame == 95


def test_detect_single_support_preserves_unreadable_intervals_when_no_phase_validated() -> None:
    """Point 1 : une bosse sous le seuil haut + un trou ailleurs conserve l'intervalle illisible."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        240, fps=120.0, image_size=image_size
    )
    # Bosse au-dessus du seuil bas (0,15) mais sous le seuil haut (0,30) -> rejetée
    _add_lift_bump(positions, 40, 80, height_px=10.0, image_height=image_size[1])
    positions[140:160, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 139
    assert result.unreadable_intervals[0].end_frame == 160


def test_detect_single_support_marks_whole_video_unreadable_when_tibia_missing() -> None:
    """Point 2 : si aucun tibia n'est mesurable, toute la vidéo est marquée illisible."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        100, fps=120.0, image_size=image_size
    )
    positions[:, [LEFT_KNEE, RIGHT_KNEE], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 0
    assert result.unreadable_intervals[0].end_frame == 99


def test_detect_single_support_keeps_short_truncated_fragment_carrying_touchdown() -> None:
    """Point 3 : un fragment court (< min_duration_s) collé à un trou garde sa pose pour Δ_k."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        240, fps=240.0, image_size=image_size
    )
    _add_lift_bump(positions, 60, 140, height_px=25.0, image_height=image_size[1])
    # Trou jusqu'à 119 : à 120, h ≈ 0,354 tibia (> 0,30), et il reste 20 images (~83 ms < 100 ms)
    positions[90:120, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    touchdowns = [p.touchdown_frame for p in result.phases if p.touchdown_frame is not None]
    assert len(touchdowns) == 1
    assert abs(touchdowns[0] - 140) <= 2


def test_detect_single_support_split_mirrored_phase_does_not_flip_majority() -> None:
    """Point 4 : un tour miroir coupé en deux ne doit pas créer d'égalité face à 2 tours entier."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(600, image_size=image_size)
    _add_lift_bump(positions, 60, 130, height_px=25.0, image_height=image_size[1], foot="right")
    _add_lift_bump(positions, 240, 340, height_px=25.0, image_height=image_size[1], foot="left")
    positions[280:305, [LEFT_HEEL, LEFT_FOOT_INDEX], :] = np.nan
    _add_lift_bump(positions, 440, 510, height_px=25.0, image_height=image_size[1], foot="right")

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    right_phases = [p for p in result.phases if p.lifted_label == "right"]
    left_phases = [p for p in result.phases if p.lifted_label == "left"]
    assert len(right_phases) == 2
    assert all(p.label_consistent for p in right_phases)
    assert all(not p.label_consistent for p in left_phases)


def test_detect_single_support_short_island_stays_unreadable_without_phase() -> None:
    """Un îlot de 3 images, plus court que la fenêtre Savitzky-Golay et entouré de NaN, garde
    une pente NaN : il ne crée aucune phase et reste dans un seul intervalle illisible."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        200, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    # Deux trous NaN encadrant un îlot de 3 images (100, 101, 102)
    positions[90:100, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan
    positions[103:113, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan

    # Décrochage à 17,5 px (0,35 tibia > seuil haut 0,30) dans l'îlot :
    # ne doit ni couper la zone illisible, ni créer de phase sans bornes.
    y_ground = 300.0 / image_size[1]
    island_heights_px = np.array([0.0, 0.0, 17.5], dtype=np.float64)
    positions[100:103, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = (
        y_ground - island_heights_px / image_size[1]
    )[:, None]

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 89
    assert result.unreadable_intervals[0].end_frame == 113


def test_detect_single_support_short_island_at_video_edges_clamps_bounds() -> None:
    """Un îlot court (< fenêtre) collé au début ou à la fin produit des bornes 0 et n - 1."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        200, fps=240.0, image_size=image_size
    )
    # Îlot de 3 images au début (0..2) puis un trou (3..14) ;
    # en miroir en fin : trou (185..196) puis îlot (197..199)
    positions[3:15, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan
    positions[185:197, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 2
    assert result.unreadable_intervals[0].start_frame == 0
    assert result.unreadable_intervals[0].end_frame == 15
    assert result.unreadable_intervals[1].start_frame == 184
    assert result.unreadable_intervals[1].end_frame == 199


def test_detect_single_support_single_frame_island_above_high_produces_no_phase() -> None:
    """Un îlot d'une seule image au-dessus du seuil haut ne crée pas de phase (None, None)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        200, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    positions[90:100, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan
    positions[101:111, [RIGHT_HEEL, RIGHT_FOOT_INDEX], :] = np.nan
    positions[100, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] -= 17.5 / image_size[1]

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert result.phases == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 89
    assert result.unreadable_intervals[0].end_frame == 111


@pytest.mark.parametrize(
    ("fps", "n_frames", "start_frame", "end_frame"),
    [
        (240.0, 360, 100, 220),
        (120.0, 180, 50, 110),
    ],
)
def test_detect_single_support_dates_flanks_without_v_bias_under_perspective(
    fps: float,
    n_frames: int,
    start_frame: int,
    end_frame: int,
) -> None:
    """En vue dans l'axe, un pied droit abaissé de 5 px (0,1 tibia) par la perspective en double
    appui ne doit pas retarder le lever ni avancer la pose à cause du V de |signed_h|."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        n_frames, fps=fps, tibia_px=tibia_px
    )
    # Perspective constante:pied droit abaissé de 5 px (+y en coordonnées image -> signed_h = -0,10)
    positions[:, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] += 5.0 / image_size[1]

    # Bosse de 40 px sur 0,5 s : croise y_left à ~20 ms (~5 img à 240 i/s, ~2-3 img à 120 i/s)
    _add_lift_bump(
        positions,
        start_frame,
        end_frame,
        height_px=40.0,
        image_height=image_size[1],
    )

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None
    assert phase.touchdown_frame is not None
    assert abs(phase.liftoff_frame - start_frame) <= 1
    assert abs(phase.touchdown_frame - end_frame) <= 1


def test_detect_single_support_noisy_plateau_floor_stops_pose_without_early_noise_trigger() -> None:
    """Un plateau négatif bruité (-0,09 ± 0,03 tibia) et un creux de bruit en bas de flanc ne
    doivent pas arrêter la pose trop tôt ni la laisser plonger en perspective."""
    image_size = (432, 320)
    tibia_px = 50.0
    n_frames = 360
    positions, timestamps, interpolated = _make_standing_sequence(
        n_frames, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    # En station debout, les deux pieds partagent la même hauteur initiale (pied gauche constant)
    y_left_px = positions[:, RIGHT_HEEL, 1].copy() * image_size[1]

    rng = np.random.default_rng(42)
    # Plateau de double appui autour de -0,09 tibia (+4,5 px en y image) avec bruit ±0,03 tibia
    plateau_px = 4.5 + rng.uniform(-1.5, 1.5, size=n_frames)
    positions[:, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] += (plateau_px / image_size[1])[:, None]

    # Bosse d'appui simple de 40 px (0,80 tibia) entre 100 et 220
    _add_lift_bump(positions, 100, 220, height_px=40.0, image_height=image_size[1])

    # Creux de bruit isolé (-0,12 tibia = +6,0 px) 3 images avant la pose (217) :
    # le signal brut passe nettement sous le plancher (~ -0,084), mais le lissage SavGol
    # garde la courbe au-dessus et évite un arrêt prématuré en 217.
    positions[217, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] += 6.0 / image_size[1]

    # Bosse de perspective post-pose qui plonge 9 px (0,18 tibia) sous le plateau
    post_t = np.arange(31, dtype=np.float64) / 30.0
    post_dip_px = 9.0 * np.sin(np.pi * post_t)
    positions[220:251, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] += (post_dip_px / image_size[1])[:, None]

    # Preuve que le piège est armé : le brut en 217 est franchement sous le plancher du plateau
    y_right_px = (
        np.maximum(positions[:, RIGHT_HEEL, 1], positions[:, RIGHT_FOOT_INDEX, 1]) * image_size[1]
    )
    raw_signed_h = (y_left_px - y_right_px) / tibia_px
    expected_floor = min(0.0, float(np.median(raw_signed_h[70:95])))
    assert float(raw_signed_h[217]) < expected_floor - 0.02

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.touchdown_frame is not None
    assert abs(phase.touchdown_frame - 220) <= 2


def test_estimate_pre_liftoff_level_fallbacks_and_min_samples() -> None:
    """Repli à 0.0 si lever absent/bord ou < 3 images contiguës ; médiane robuste dès 3 images."""
    timestamps = np.arange(40, dtype=np.float64) / 240.0
    above_low = np.zeros(40, dtype=bool)
    signal = np.full(40, -0.10, dtype=np.float64)

    # Lever None ou à l'image 0 -> 0.0
    assert _estimate_pre_liftoff_level(signal, above_low, timestamps, None, 0.10) == 0.0
    assert _estimate_pre_liftoff_level(signal, above_low, timestamps, 0, 0.10) == 0.0

    # Seulement 2 images contiguës avant le lever (bord ou NaN juste devant) -> 0.0
    assert _estimate_pre_liftoff_level(signal, above_low, timestamps, 2, 0.10) == 0.0
    signal_with_nan = signal.copy()
    signal_with_nan[17] = np.nan
    signal_with_nan[18:20] = -0.25  # 2 points bruités isolés avant le lever en 20
    assert _estimate_pre_liftoff_level(signal_with_nan, above_low, timestamps, 20, 0.10) == 0.0

    # Dès 3 images contiguës (17..19), un point bruité isolé ne suffit plus à dicter le plancher
    signal_three = signal.copy()
    signal_three[16] = np.nan
    signal_three[17:20] = [-0.10, -0.10, -0.25]
    assert _estimate_pre_liftoff_level(signal_three, above_low, timestamps, 20, 0.10) == -0.10

    # Un point above_low arrête la remontée sans sauter par-dessus
    above_blocking = above_low.copy()
    above_blocking[18] = True
    assert _estimate_pre_liftoff_level(signal, above_blocking, timestamps, 20, 0.10) == 0.0


def test_detect_single_support_bridges_toe_gap_with_exit_below_high_threshold() -> None:
    """Correctif 2 (cas reference-01 tours 1 & 3) : un trou de la pointe droite (> 100 ms) suivi
    d'une sortie sous le seuil haut (h = 0,25 < 0,30) est recollé quand le talon reste en l'air."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 100, 220, height_px=40.0, image_height=image_size[1])

    # Pointe droite seule masquée sur 173..207 (35 img = 146 ms) ; talon droit intact.
    # À la sortie (208), h = 0,247 tibia (entre low=0,15 et high=0,30).
    positions[173:208, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None and abs(phase.liftoff_frame - 100) <= 1
    assert phase.touchdown_frame is not None and abs(phase.touchdown_frame - 220) <= 1
    assert phase.has_internal_gap is True

    # CA5 inchangé : la zone illisible de la pointe droite reste déclarée
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 172
    assert result.unreadable_intervals[0].end_frame == 208


def test_detect_single_support_bridges_toe_gap_with_exit_below_low_threshold() -> None:
    """Correctif 2 (cas reference-01 tour 2) : même si la pointe droite réapparaît sous le seuil
    bas (h = 0,125 < 0,15) en pleine descente, la phase est prolongée pour dater la pose."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 100, 220, height_px=40.0, image_height=image_size[1])

    # Pointe droite seule masquée sur 178..213 (36 img = 150 ms).
    # À la sortie (214), h = 0,125 tibia (< 0,15, > 0,08) et pente ≈ -5,0 tibia/s.
    positions[178:214, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None and abs(phase.liftoff_frame - 100) <= 1
    assert phase.touchdown_frame is not None and abs(phase.touchdown_frame - 220) <= 1
    assert phase.has_internal_gap is True

    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 177
    assert result.unreadable_intervals[0].end_frame == 214


def test_detect_single_support_bridges_toe_gap_with_rising_heel_in_mid_air() -> None:
    """Correctif 2 (ablation Hindelang + trou 3 coupé tôt) : un trou au sommet où le talon monte
    de 0,54 à 0,80 sans approcher le sol fusionne les deux moitiés en une seule phase."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 100, 220, height_px=40.0, image_height=image_size[1])

    # Pointe droite masquée sur 128..164 (37 img = 154 ms) : le talon monte de 0,535 à 0,800
    # (+0,265) dans le trou sans jamais redescendre au sol ; la sortie vaut 0,79 (>= high).
    positions[128:165, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None and abs(phase.liftoff_frame - 100) <= 1
    assert phase.touchdown_frame is not None and abs(phase.touchdown_frame - 220) <= 1
    assert phase.has_internal_gap is True

    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 127
    assert result.unreadable_intervals[0].end_frame == 165


def test_detect_single_support_does_not_bridge_toe_gap_when_heel_touches_ground_and_rebounds() -> (
    None
):
    """Garde-fou : si le talon redescend au sol puis remonte dans le trou (pose cachée suivie
    d'un nouveau lever, même sans maintien >= 80 ms), les deux phases restent séparées."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        320, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 141, 221, height_px=40.0, image_height=image_size[1])

    # Trou pointe droite 125..156 (133 ms) : le talon descend à 0,0 en 140-141 puis remonte à 0,44
    # (passage sous 0,30 de 79 ms < 80 ms : isole la règle retour-au-sol + rebond).
    positions[125:157, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    assert result.phases[0].liftoff_frame is not None
    assert result.phases[0].touchdown_frame is None
    assert result.phases[1].liftoff_frame is None
    assert result.phases[1].touchdown_frame is not None
    assert all(p.has_internal_gap is False for p in result.phases)


def test_detect_single_support_does_not_bridge_toe_gap_when_pose_occurred_inside_gap() -> None:
    """Garde-fou : si le pied se pose pendant le trou et que le talon reste au sol (>= 80 ms)
    jusqu'à la sortie, la pose reste None (on ne date pas une pose déjà passée)."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 100, 180, height_px=40.0, image_height=image_size[1])

    # Trou pointe droite 155..209 (229 ms) : la vraie pose (180) tombe dans le trou,
    # le talon reste au sol sur 180..209 (125 ms >= 80 ms).
    positions[155:210, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None and abs(phase.liftoff_frame - 100) <= 1
    assert phase.touchdown_frame is None
    assert phase.has_internal_gap is False


def test_detect_single_support_does_not_bridge_toe_gap_with_partial_heel_nan() -> None:
    """Garde-fou : si le talon est NaN ne serait-ce que sur une partie du trou de la pointe,
    la continuité n'est pas prouvée et la phase n'est pas recollée."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 100, 220, height_px=40.0, image_height=image_size[1])

    # Même scénario que le test 1 (pointe NaN 173..207), mais talon aussi NaN sur 185..190.
    positions[173:208, RIGHT_FOOT_INDEX, :] = np.nan
    positions[185:191, RIGHT_HEEL, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None and abs(phase.liftoff_frame - 100) <= 1
    assert phase.touchdown_frame is None
    assert phase.has_internal_gap is False


def test_detect_single_support_rejects_flat_exit_after_toe_gap() -> None:
    """Garde-fou (point 4) : si la pointe réapparaît sous low_threshold (0,12 > 0,08) mais sur
    un plateau déjà plat (|pente| < 2,5 tibia/s), touchdown_after == after_idx est rejeté."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        320, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_lift_bump(positions, 100, 180, height_px=40.0, image_height=image_size[1])

    # Pointe masquée 155..209 ; après 210, le pied reste sur un plateau plat à 0,12 tibia (6 px)
    # pendant que le talon reste haut (0,50 tibia = 25 px) pour isoler touchdown_after > after_idx.
    positions[155:210, RIGHT_FOOT_INDEX, :] = np.nan
    positions[210:, RIGHT_FOOT_INDEX, 1] -= 6.0 / image_size[1]
    positions[155:, RIGHT_HEEL, 1] -= 25.0 / image_size[1]

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    assert result.phases[0].touchdown_frame is None
    assert result.phases[0].has_internal_gap is False


def test_detect_single_support_does_not_merge_two_turns_on_single_missing_toe_frame() -> None:
    """Régression (scen2) : une seule image manquante de la pointe (170) au milieu d'un double
    appui de 250 ms ne doit pas fusionner deux tours, même si le talon reste à 0,32 tibia."""
    image_size = (432, 320)
    y_ground = 300.0 / image_size[1]
    positions, timestamps, interpolated = _make_standing_sequence(400, image_size=image_size)
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 200, 280, height_px=40.0, image_height=image_size[1])

    # Pivot sur la pointe : talon droit jamais sous 0,32 tibia (16 px) entre les deux appuis simples
    positions[100:241, RIGHT_HEEL, 1] = np.minimum(
        positions[100:241, RIGHT_HEEL, 1], y_ground - 16.0 / image_size[1]
    )
    # Une seule image de la pointe droite manque au milieu du double appui
    positions[170, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    first, second = result.phases
    assert first.liftoff_frame is not None and abs(first.liftoff_frame - 60) <= 2
    assert first.touchdown_frame is not None and abs(first.touchdown_frame - 140) <= 2
    assert second.liftoff_frame is not None and abs(second.liftoff_frame - 200) <= 2
    assert second.touchdown_frame is not None and abs(second.touchdown_frame - 280) <= 2
    assert all(p.has_internal_gap is False for p in result.phases)

    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 169
    assert result.unreadable_intervals[0].end_frame == 171


def test_detect_single_support_does_not_merge_short_ground_contact_on_distant_nan() -> None:
    """Régression B2 (scen3) : un contact au sol court (42 ms) dans un écart >= 80 ms reste
    refusé même si une image de la pointe manque ailleurs dans l'écart (150)."""
    image_size = (432, 320)
    y_ground = 300.0 / image_size[1]
    y_near_ground = (300.0 - 6.0) / image_size[1]  # 0,12 tibia (< low=0,15, > ground=0,08)
    positions, timestamps, interpolated = _make_standing_sequence(340, image_size=image_size)
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 191, 271, height_px=40.0, image_height=image_size[1])

    # Ras du sol (0,12 tibia) de 141 à 160 et de 171 à 190 ; contact au sol de 161 à 170 (42 ms)
    for lm in (RIGHT_HEEL, RIGHT_FOOT_INDEX):
        positions[130:161, lm, 1] = np.minimum(positions[130:161, lm, 1], y_near_ground)
        positions[171:202, lm, 1] = np.minimum(positions[171:202, lm, 1], y_near_ground)
    positions[161:171, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = y_ground

    # Contrôle sans NaN : 2 phases
    baseline = detect_single_support_phases(positions, timestamps, interpolated, image_size)
    assert len(baseline.phases) == 2

    # Une seule image de la pointe droite manque loin du contact (150) : toujours 2 phases
    positions[150, RIGHT_FOOT_INDEX, :] = np.nan
    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    assert all(p.has_internal_gap is False for p in result.phases)


def test_detect_single_support_refuses_mixed_gap_with_short_ground_contact_even_if_heel_high() -> (
    None
):
    """Isole la règle unique de `_gap_has_ground_contact` : même si le talon reste au-dessus de
    0,30 tibia sur l'image manquante (150), le contact lisible (161..170) dans un écart >= 80 ms
    interdit la fusion."""
    image_size = (432, 320)
    y_ground = 300.0 / image_size[1]
    y_near_ground = (300.0 - 6.0) / image_size[1]  # 0,12 tibia
    y_high_heel = (300.0 - 17.5) / image_size[1]  # 0,35 tibia (> heel_ground_threshold=0,30)
    positions, timestamps, interpolated = _make_standing_sequence(340, image_size=image_size)
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 191, 271, height_px=40.0, image_height=image_size[1])

    positions[130:161, RIGHT_FOOT_INDEX, 1] = np.minimum(
        positions[130:161, RIGHT_FOOT_INDEX, 1], y_near_ground
    )
    positions[171:202, RIGHT_FOOT_INDEX, 1] = np.minimum(
        positions[171:202, RIGHT_FOOT_INDEX, 1], y_near_ground
    )
    positions[161:171, RIGHT_FOOT_INDEX, 1] = y_ground
    # Talon haut pendant le pivot sur la pointe : `_heel_proves_continuity` accepterait seul
    positions[130:202, RIGHT_HEEL, 1] = np.minimum(positions[130:202, RIGHT_HEEL, 1], y_high_heel)
    positions[150, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    assert all(p.has_internal_gap is False for p in result.phases)


def test_detect_single_support_rejects_toe_gap_when_heel_stays_in_ground_zone_throughout() -> None:
    """Isole la preuve positive du talon : si un trou court (21 ms) masque tout le contact au sol
    tandis que le talon reste plat dans la zone sol (<= 0,30), le recollage est refusé."""
    image_size = (432, 320)
    y_ground = 300.0 / image_size[1]
    y_near_ground = (300.0 - 6.0) / image_size[1]  # 0,12 tibia (> 0,08)
    positions, timestamps, interpolated = _make_standing_sequence(340, image_size=image_size)
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 191, 271, height_px=40.0, image_height=image_size[1])

    for lm in (RIGHT_HEEL, RIGHT_FOOT_INDEX):
        positions[130:202, lm, 1] = np.minimum(positions[130:202, lm, 1], y_near_ground)
    # Contact au sol bref (161..165 = 21 ms < 80 ms) entièrement masqué sur la pointe ;
    # le talon reste à 0,0 sans rebond sur tout le sous-trou.
    positions[161:166, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = y_ground
    positions[161:166, RIGHT_FOOT_INDEX, :] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    assert all(p.has_internal_gap is False for p in result.phases)


@pytest.mark.parametrize(
    ("mask_start", "mask_end"),
    [
        (130, 153),
        (132, 153),
        (134, 153),
        (128, 156),
    ],
)
def test_detect_single_support_does_not_merge_when_heel_stays_grounded_beyond_subgap(
    mask_start: int,
    mask_end: int,
) -> None:
    """Régression B3 (scen4) : contact au sol (141..150) masqué sur la pointe et suivi d'un
    plateau à 0,12 tibia (151..180) ; le talon reste au sol sur tout l'écart (>= 80 ms)."""
    image_size = (432, 320)
    y_ground = 300.0 / image_size[1]
    y_near_ground = (300.0 - 6.0) / image_size[1]  # 0,12 tibia (< low=0,15, > ground=0,08)
    positions, timestamps, interpolated = _make_standing_sequence(320, image_size=image_size)
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 181, 261, height_px=40.0, image_height=image_size[1])

    # Contact au sol 141..150 (42 ms), puis pied lu à 0,12 tibia en perspective de 151 à 180
    positions[141:151, [RIGHT_HEEL, RIGHT_FOOT_INDEX], 1] = y_ground
    for lm in (RIGHT_HEEL, RIGHT_FOOT_INDEX):
        positions[151:192, lm, 1] = np.minimum(positions[151:192, lm, 1], y_near_ground)

    # Contrôle sans NaN : 2 phases distinctes
    baseline = detect_single_support_phases(positions, timestamps, interpolated, image_size)
    assert len(baseline.phases) == 2

    # Contact entièrement masqué sur la pointe : toujours 2 phases, aucune fusion
    positions[mask_start:mask_end, RIGHT_FOOT_INDEX, :] = np.nan
    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    assert all(p.has_internal_gap is False for p in result.phases)


def test_detect_single_support_catches_heel_rebound_into_next_segment() -> None:
    """Isole le rebond du talon vers le segment suivant (`post_gap_max`) : même si la plage
    talon <= 0,30 dans l'écart dure < 80 ms (75 ms) et plafonne à 0,125 avant `s`, la montée
    du second tour dans `s..e` bloque la fusion."""
    image_size = (432, 320)
    y_near_ground = (300.0 - 6.0) / image_size[1]  # 0,12 tibia
    y_high_heel = (300.0 - 17.5) / image_size[1]  # 0,35 tibia (> 0,30)
    positions, timestamps, interpolated = _make_standing_sequence(320, image_size=image_size)
    _add_lift_bump(positions, 60, 140, height_px=40.0, image_height=image_size[1])
    _add_lift_bump(positions, 155, 235, height_px=40.0, image_height=image_size[1])

    # Pivot sur pointe avant la pose (136..140 : pointe 0,12, talon 0,35),
    # contact plat 141..149 (37,5 ms), puis 0,12 jusqu'à l'entrée du 2e tour (150..158)
    positions[136:141, RIGHT_FOOT_INDEX, 1] = y_near_ground
    positions[136:141, RIGHT_HEEL, 1] = y_high_heel
    for lm in (RIGHT_HEEL, RIGHT_FOOT_INDEX):
        positions[150:159, lm, 1] = np.minimum(positions[150:159, lm, 1], y_near_ground)

    # Contrôle sans NaN : 2 phases (écart 135..160 = 104 ms >= 80 ms, contact à 0,0)
    baseline = detect_single_support_phases(positions, timestamps, interpolated, image_size)
    assert len(baseline.phases) == 2

    # Masque pointe 138..149 : couvre le contact, talon = 0,35 en 138..140 (preuve positive OK),
    # durée talon <= 0,30 sur 141..159 = 75 ms < 80 ms, max avant `s` = 0,125 < 0,15.
    positions[138:150, RIGHT_FOOT_INDEX, :] = np.nan
    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    assert all(p.has_internal_gap is False for p in result.phases)


def _add_wrist_low_bump(
    positions: NDArray[np.float64],
    center: int,
    half_width: int,
    depth_px: float,
    *,
    image_height: int = 320,
    wrists: tuple[int, ...] = (LEFT_WRIST, RIGHT_WRIST),
) -> None:
    """Abaisse les poignets (+y en coordonnées image) selon une demi-sinusoïde centrée en
    `center` : posée sur une ligne de base plate, sa proéminence vaut `depth_px / tibia_px`."""
    start = center - half_width
    end = center + half_width
    indices = np.arange(start, end + 1)
    profile = np.sin(np.pi * (indices - start) / (end - start))
    delta_y = (depth_px / image_height) * profile
    for lm in wrists:
        positions[indices, lm, 1] += delta_y


def test_detect_hand_low_points_interior_peak() -> None:
    """Point bas intérieur propre : daté à ± 1 image, source 'both', R1 False, aucun trou."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=120, half_width=40, depth_px=30.0)

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.unreadable_intervals == []
    assert len(result.low_points) == 1
    lp = result.low_points[0]
    assert abs(lp.frame - 120) <= 1
    assert lp.time_s == pytest.approx(timestamps[lp.frame])
    assert lp.prominence_tibia == pytest.approx(0.60, abs=0.05)
    assert lp.wrist_source == "both"
    assert lp.has_interpolated_window is False


def test_detect_hand_low_points_rejects_peak_near_nan_gap_and_traces_ca5() -> None:
    """Bosse étroite (proéminence ~0,27 > 0,15 dans le segment) à 7 images d'un trou NaN
    (< demi-fenêtre 12 img) : seule la marge d'une demi-fenêtre la rejette (CA5)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=120, half_width=10, depth_px=25.0)
    positions[128:160, [LEFT_WRIST, RIGHT_WRIST], :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 127
    assert result.unreadable_intervals[0].end_frame == 160


def test_detect_hand_low_points_rejects_peak_at_video_edge_by_margin() -> None:
    """Verrouille la marge d'une demi-fenêtre (12 img) au bord de la vidéo : un pic à l'image 6
    (où les deux poignets sont valides) ne doit être rejeté que par la marge."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        200, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Pic en 6 (< half_win=12), descente jusqu'à 25 (proéminence ~0,30 tibia)
    indices = np.arange(0, 26)
    profile = np.sin(np.pi * (indices + 6) / 31.0)
    for lm in (LEFT_WRIST, RIGHT_WRIST):
        positions[indices, lm, 1] += (15.0 / image_size[1]) * profile

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []


def test_detect_hand_low_points_filters_by_prominence() -> None:
    """Proéminence 0,10 tibia (5 px) rejetée, 0,20 tibia (10 px) retenue (écart 0,80 s)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        450, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=100, half_width=35, depth_px=5.0)
    _add_wrist_low_bump(positions, center=292, half_width=35, depth_px=10.0)

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 292) <= 1


def test_detect_hand_low_points_enforces_min_distance_between_prominent_peaks() -> None:
    """Deux pics tous deux proéminents (0,40 et 0,70 tibia) séparés de 0,20 s (< 0,35 s) :
    seul le plus proéminent est conservé."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        350, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=120, half_width=24, depth_px=20.0)
    _add_wrist_low_bump(positions, center=168, half_width=24, depth_px=35.0)

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 168) <= 1


def test_detect_hand_low_points_keeps_prominent_peak_under_rising_baseline() -> None:
    """Justesse (point 1) : si la ligne de base monte (+0,80 tibia) et crée un pic plus haut
    en y mais moins proéminent à < 0,35 s du vrai point bas (120), celui-ci n'est pas écrasé."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_wrist_low_bump(positions, center=120, half_width=25, depth_px=30.0)

    # Rapprochement de l'athlète : la ligne de base monte de +40 px (+0,80 tibia > 0,60)
    # et forme un micro-sommet en 195 (0,31 s après 120) de proéminence 0,06 tibia (< 0,15).
    baseline_px = np.zeros(360, dtype=np.float64)
    baseline_px[150:196] = np.linspace(0.0, 40.0, 46)
    baseline_px[196:211] = np.linspace(40.0, 37.0, 15)
    baseline_px[211:] = 37.0
    for lm in (LEFT_WRIST, RIGHT_WRIST):
        positions[:, lm, 1] += baseline_px / image_size[1]

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 120) <= 1


def test_detect_hand_low_points_breaks_min_distance_tie_by_prominence_not_y_height() -> None:
    """Justesse (point 1) : entre deux pics > 0,15 tibia séparés de 0,31 s (< 0,35 s),
    celui de plus forte proéminence (0,60 en 120) bat celui de plus grand y (0,18 en 195)."""
    image_size = (432, 320)
    tibia_px = 50.0
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    _add_wrist_low_bump(positions, center=120, half_width=25, depth_px=30.0)

    # Montée de ligne de base (+35 px) + creux suffisant pour une proéminence de 0,18 tibia en 195
    baseline_px = np.zeros(360, dtype=np.float64)
    baseline_px[150:196] = np.linspace(0.0, 40.0, 46)
    baseline_px[196:215] = np.linspace(40.0, 30.0, 19)
    baseline_px[215:] = 30.0
    for lm in (LEFT_WRIST, RIGHT_WRIST):
        positions[:, lm, 1] += baseline_px / image_size[1]

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 120) <= 1


def test_detect_hand_low_points_flags_interpolated_wrist_inside_smoothing_window() -> None:
    """R1 : vrai si un poignet utilisé dans la fenêtre est interpolé (hors sommet) ;
    faux si l'interpolation est hors fenêtre ou portée par un poignet NaN non utilisé."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        480, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=120, half_width=35, depth_px=30.0)
    _add_wrist_low_bump(positions, center=320, half_width=35, depth_px=30.0)

    # Pic 1 (120) : poignet gauche interpolé à 114 (dans [108, 132], mais != 120) -> True
    interpolated[114, LEFT_WRIST] = True
    # Hors fenêtre des deux pics -> ne doit pas contaminer le pic 2
    interpolated[220, LEFT_WRIST] = True
    # Dans la fenêtre du pic 2 (315 in [308, 332]), mais poignet droit NaN (non utilisé) -> False
    positions[315, RIGHT_WRIST, :] = np.nan
    interpolated[315, RIGHT_WRIST] = True

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 2
    assert result.low_points[0].has_interpolated_window is True
    assert result.low_points[1].has_interpolated_window is False


def test_detect_hand_low_points_records_wrist_source_per_peak() -> None:
    """Source : 'both' seulement si les deux poignets sont fiables sur toute la fenêtre
    (même si les deux sont présents à l'image exacte du sommet)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        450, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=100, half_width=35, depth_px=30.0)
    _add_wrist_low_bump(positions, center=300, half_width=35, depth_px=30.0)
    # Au sommet 300, les deux poignets sont fiables, mais le droit manque en 290..293 (< 12 img)
    positions[290:294, RIGHT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 2
    assert [lp.wrist_source for lp in result.low_points] == ["both", "single"]


def test_detect_hand_low_points_is_consistent_across_framerates() -> None:
    """R8 : 120 i/s vs 240 i/s avec écart 0,45 s (54 img à 120 i/s < 84) et trou à 0,075 s
    (9 img à 120 i/s < 12) : interdit tout codage en dur en nombre d'images."""
    image_size = (432, 320)
    pos_240, ts_240, interp_240 = _make_standing_sequence(
        600, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(pos_240, center=120, half_width=20, depth_px=20.0)
    _add_wrist_low_bump(pos_240, center=228, half_width=20, depth_px=30.0)
    _add_wrist_low_bump(pos_240, center=384, half_width=20, depth_px=25.0)
    pos_240[402:440, [LEFT_WRIST, RIGHT_WRIST], :] = np.nan

    pos_120, ts_120, interp_120 = _make_standing_sequence(
        300, fps=120.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(pos_120, center=60, half_width=10, depth_px=20.0)
    _add_wrist_low_bump(pos_120, center=114, half_width=10, depth_px=30.0)
    _add_wrist_low_bump(pos_120, center=192, half_width=10, depth_px=25.0)
    pos_120[201:220, [LEFT_WRIST, RIGHT_WRIST], :] = np.nan

    res_240 = detect_hand_low_points(pos_240, ts_240, interp_240, image_size)
    res_120 = detect_hand_low_points(pos_120, ts_120, interp_120, image_size)

    assert len(res_240.low_points) == 3
    assert len(res_120.low_points) == 3
    for lp_120, lp_240 in zip(res_120.low_points, res_240.low_points, strict=True):
        assert lp_120.time_s == pytest.approx(lp_240.time_s, abs=0.015)


@pytest.mark.parametrize(
    ("kwargs", "expected_match"),
    [
        ({"savgol_window_s": 0.0}, "savgol_window_s"),
        ({"savgol_window_s": float("nan")}, "savgol_window_s"),
        ({"min_prominence_tibia": 0.0}, "min_prominence_tibia"),
        ({"min_prominence_tibia": float("nan")}, "min_prominence_tibia"),
        ({"min_distance_s": -0.1}, "min_distance_s"),
        ({"min_distance_s": float("nan")}, "min_distance_s"),
    ],
)
def test_detect_hand_low_points_rejects_invalid_and_nan_parameters(
    kwargs: dict[str, float],
    expected_match: str,
) -> None:
    """Les paramètres non positifs ou NaN lèvent ValueError."""
    positions, timestamps, interpolated = _make_standing_sequence(20)
    with pytest.raises(ValueError, match=expected_match):
        detect_hand_low_points(positions, timestamps, interpolated, (432, 320), **kwargs)


def test_detect_hand_low_points_rejects_two_to_one_wrist_switch_without_motion() -> None:
    """Faux positif 382 : une bascule 2 -> 1 poignet avec écart D - G = 0,40 tibia (20 px)
    sur des poignets immobiles ne doit créer aucun point bas."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Poignets immobiles écartés de 0,40 tibia (20 px) ; le gauche disparaît à l'image 120
    positions[:, LEFT_WRIST, 1] = 150.0 / image_size[1]
    positions[:, RIGHT_WRIST, 1] = 170.0 / image_size[1]
    positions[120:, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []


def test_detect_hand_low_points_applies_margin_before_min_distance() -> None:
    """Protège l'ordre marge -> écart minimal : un pic plus proéminent mais collé à un trou
    (< demi-fenêtre) est rejeté avant de pouvoir éliminer un vrai pic intérieur voisin."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    positions[80:111, [LEFT_WRIST, RIGHT_WRIST], :] = np.nan
    # Pic en 118 (7 img du bord < 12, proéminence ~0,45) + vrai pic en 165 (0,20 s < 0,35 s)
    _add_wrist_low_bump(positions, center=118, half_width=8, depth_px=35.0)
    _add_wrist_low_bump(positions, center=165, half_width=20, depth_px=15.0)

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 165) <= 1


def test_detect_hand_low_points_enforces_min_distance_across_nan_gap() -> None:
    """L'écart minimal de 0,35 s s'applique globalement, même si un trou NaN sépare deux pics."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        320, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Pics en 110 (0,30 tibia) et 175 (0,60 tibia), séparés de 65 img (0,27 s < 0,35 s) par un trou
    _add_wrist_low_bump(positions, center=110, half_width=15, depth_px=15.0)
    positions[135:149, [LEFT_WRIST, RIGHT_WRIST], :] = np.nan
    _add_wrist_low_bump(positions, center=175, half_width=15, depth_px=30.0)

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 175) <= 1


def test_detect_hand_low_points_offset_compensation_preserves_trough_before_peak() -> None:
    """Isole la compensation d'offset : un vrai pic de 0,40 tibia (20 px) centré en 140
    pendant une perte de poignet (130..149, écart D - G = 0,40 tibia) devient un creux entre
    129 et 150 si l'on retire la compensation d'offset."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Poignet gauche 20 px (0,40 tibia) plus bas en image que le droit
    positions[:, LEFT_WRIST, 1] = 170.0 / image_size[1]
    positions[:, RIGHT_WRIST, 1] = 150.0 / image_size[1]
    _add_wrist_low_bump(positions, center=140, half_width=35, depth_px=20.0)

    # Gauche absent sur 130..149 (20 img <= 24) : sans compensation (+10 px), le sommet à 140
    # (170 px) passe sous 129 et 150 (177,6 px) et disparaît.
    positions[130:150, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 140) <= 1
    assert result.low_points[0].wrist_source == "single"


def test_detect_hand_low_points_cuts_blind_switch_between_single_wrists() -> None:
    """Constat 2 (pont aveugle) : bascule directe G seul -> D seul sans image commune `both_valid`
    coupe le segment (0 point bas et intervalle illisible CA5 autour de la coupure)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    positions[:, LEFT_WRIST, 1] = 140.0 / image_size[1]
    positions[:, RIGHT_WRIST, 1] = 165.0 / image_size[1]
    # G seul sur 0..119, puis D seul sur 120..299 (aucune image avec les deux poignets)
    positions[120:, LEFT_WRIST, :] = np.nan
    positions[:120, RIGHT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 118
    assert result.unreadable_intervals[0].end_frame == 121


def test_detect_hand_low_points_rejects_excessive_offset_drift_even_on_short_run() -> None:
    """Constat 1 / cas 425 : une plage mono-poignet courte (16 img <= 24) mais avec dérive
    d'offset de 0,50 tibia (> 0,10) sur un poignet plat est rejetée en illisible (CA5)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Poignet droit plat à 170 px ; gauche à 157,5 px avant 130 (-0,25 tibia) et à 182,5 px
    # après 145 (+0,25 tibia) -> dérive de 0,50 tibia sur 16 images (0,067 s < 0,10 s).
    positions[:, RIGHT_WRIST, 1] = 170.0 / image_size[1]
    positions[:130, LEFT_WRIST, 1] = 157.5 / image_size[1]
    positions[146:, LEFT_WRIST, 1] = 182.5 / image_size[1]
    positions[130:146, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 129
    assert result.unreadable_intervals[0].end_frame == 146


def test_detect_hand_low_points_preserves_peak_across_wrist_relay() -> None:
    """Relais G <-> D autour du sommet (cosinus de période 0,9 s, proéminence 0,25 tibia) :
    chaque segment mono-poignet reste <= 0,10 s (24 img) de son ancre commune `both_valid`."""
    image_size = (432, 320)
    tibia_px = 50.0
    n_frames = 360
    positions, timestamps, interpolated = _make_standing_sequence(
        n_frames, fps=240.0, image_size=image_size, tibia_px=tibia_px
    )
    t_idx = np.arange(n_frames, dtype=np.float64)
    wave_px = 6.25 * np.cos(2.0 * np.pi * (t_idx - 180.0) / 216.0)
    for lm in (LEFT_WRIST, RIGHT_WRIST):
        positions[:, lm, 1] = (160.0 + wave_px) / image_size[1]

    # D absent sur 166..180 (15 img <= 24),
    # ancre commune `both_valid` sur 181..185 (5 img = 0,02 s),
    # puis G absent sur 186..195 (10 img <= 24).
    positions[166:181, RIGHT_WRIST, :] = np.nan
    positions[186:196, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    lp = result.low_points[0]
    assert abs(lp.frame - 180) <= 2
    assert lp.wrist_source == "single"


def test_detect_hand_low_points_propagates_r1_from_offset_anchor_outside_window() -> None:
    """Constat 5 (R1) : une ancre d'offset interpolée hors de la fenêtre de lissage ±12 img
    propage has_interpolated_window = True à toute la plage reconstruite."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=140, half_width=25, depth_px=30.0)
    # Plage mono-poignet 125..144 (20 img <= 24), ancre gauche sur 120..124 (hors [128, 152])
    positions[125:145, LEFT_WRIST, :] = np.nan
    interpolated[122, LEFT_WRIST] = True

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 140) <= 1
    assert result.low_points[0].has_interpolated_window is True


def test_detect_hand_low_points_breaks_exact_prominence_tie_by_earlier_frame() -> None:
    """Constat 4 : égalité exacte de proéminence garantie par symétrie exacte du signal ->
    l'image la plus précoce (150) l'emporte sur 200."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        350, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Construction exactement symétrique autour de 174.5 (150 et 200 séparés de 50 img = 0,208 s)
    half_y = np.full(175, 160.0 / image_size[1], dtype=np.float64)
    bump_idx = np.arange(135, 166)
    half_y[bump_idx] += (20.0 / image_size[1]) * np.sin(np.pi * (bump_idx - 135) / 30.0)
    full_y = np.concatenate([half_y, half_y[::-1]])
    for lm in (LEFT_WRIST, RIGHT_WRIST):
        positions[:, lm, 1] = full_y

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert result.low_points[0].frame == 150


def test_detect_hand_low_points_preserves_trough_flank_on_0_20s_single_wrist_run() -> None:
    """Cas 982 sur reference-01 : un point bas single (0,22 tibia) situé 10 images avant une
    ancre unique `both_valid` mais dont le creux gauche remonte à 0,208 s (50 img) de l'ancre
    ne doit pas voir sa proéminence tronquée par la coupure de durée."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Bosse de 11 px (0,22 tibia) centrée en 150, creux gauche en 110 (50 img = 0,208 s avant 160)
    _add_wrist_low_bump(positions, center=150, half_width=40, depth_px=11.0)
    # D absent sur 0..159, ancre unique `both_valid` à droite à partir de 160
    positions[:160, RIGHT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 150) <= 1
    assert result.low_points[0].wrist_source == "single"


def test_detect_hand_low_points_caps_single_wrist_extrapolation_duration() -> None:
    """Isole le plafond de durée (0,25 s = 60 img) : une bosse à 79 img (0,33 s) d'une ancre
    unique est masquée en illisible (CA5), même à dérive nulle."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    # Both valid sur 0..100, puis gauche disparaît dès 101 ; bosse centrée en 180 (+79 img = 0,33 s)
    _add_wrist_low_bump(positions, center=180, half_width=10, depth_px=20.0)
    positions[101:, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 160
    assert result.unreadable_intervals[0].end_frame == 359


def test_detect_hand_low_points_single_anchor_before_eliminates_false_peak_on_rise() -> None:
    """Cas 382 / check5 : écart D - G = 0,40 tibia (20 px), G perdu en 150 (ancre avant uniquement)
    et remontée des mains à partir de 160 -> 0 point bas avec compensation (faux pic sans)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        300, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    rise_px = np.zeros(300, dtype=np.float64)
    rise_px[160:240] = np.linspace(0.0, 35.0, 80)
    rise_px[240:] = 35.0
    positions[:, LEFT_WRIST, 1] = (150.0 - rise_px) / image_size[1]
    positions[:, RIGHT_WRIST, 1] = (170.0 - rise_px) / image_size[1]
    positions[150:, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []


def test_detect_hand_low_points_single_anchor_after_compensates_and_caps_duration() -> None:
    """Branche symétrique (`offset_after` seul) : G absent sur 0..199 (ancre droite en 200),
    descente des mains sur 110..190 puis plateau avec écart 0,40 tibia -> compensation sans faux
    pic et plafond de 0,25 s (60 img) avant 200 (images 0..140 illisibles)."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    desc_px = np.zeros(360, dtype=np.float64)
    desc_px[:110] = -35.0
    desc_px[110:190] = np.linspace(-35.0, 0.0, 80)
    positions[:, LEFT_WRIST, 1] = (150.0 + desc_px) / image_size[1]
    positions[:, RIGHT_WRIST, 1] = (170.0 + desc_px) / image_size[1]
    positions[:200, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []
    assert result.unreadable_intervals == [
        UnreadableInterval(
            start_frame=0,
            end_frame=140,
            start_time_s=float(timestamps[0]),
            end_time_s=float(timestamps[140]),
            duration_s=float(timestamps[140] - timestamps[0]),
        )
    ]


def test_detect_hand_low_points_preserves_low_drift_peak_on_long_two_anchor_run() -> None:
    """Question 4 : une plage encadrée par deux ancres de plus de 0,25 s (80 img = 0,33 s)
    mais à dérive nulle conserve son point bas (0,30 tibia) au lieu d'être coupée à 60 img."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        360, fps=240.0, image_size=image_size, tibia_px=50.0
    )
    _add_wrist_low_bump(positions, center=180, half_width=30, depth_px=15.0)
    positions[140:220, LEFT_WRIST, :] = np.nan

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.unreadable_intervals == []
    assert len(result.low_points) == 1
    assert abs(result.low_points[0].frame - 180) <= 1
    assert result.low_points[0].wrist_source == "single"


def test_detect_hand_low_points_single_frame_video_is_unreadable_ca5() -> None:
    """Régression CA5 : une vidéo d'une seule image ne peut pas être lissée et déclare [0, 0]."""
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        1, fps=240.0, image_size=image_size, tibia_px=50.0
    )

    result = detect_hand_low_points(positions, timestamps, interpolated, image_size)

    assert result.low_points == []
    assert result.unreadable_intervals == [
        UnreadableInterval(
            start_frame=0,
            end_frame=0,
            start_time_s=float(timestamps[0]),
            end_time_s=float(timestamps[0]),
            duration_s=0.0,
        )
    ]


def _make_low_point(
    frame: int,
    fps: float = 240.0,
    *,
    prominence_tibia: float = 0.40,
    wrist_source: Literal["both", "single"] = "both",
    has_interpolated_window: bool = False,
) -> HandLowPoint:
    """Construit un HandLowPoint synthétique pour les tests unitaires de detect_turns."""
    return HandLowPoint(
        frame=frame,
        time_s=frame / fps,
        prominence_tibia=prominence_tibia,
        wrist_source=wrist_source,
        has_interpolated_window=has_interpolated_window,
    )


def _make_support_phase(
    liftoff_frame: int | None,
    touchdown_frame: int | None,
    peak_frame: int,
    fps: float = 240.0,
    *,
    has_interpolated_boundary: bool = False,
    has_internal_gap: bool = False,
) -> SingleSupportPhase:
    """Construit une SingleSupportPhase synthétique pour les tests unitaires de detect_turns."""
    liftoff_t = liftoff_frame / fps if liftoff_frame is not None else None
    touchdown_t = touchdown_frame / fps if touchdown_frame is not None else None
    duration_s = (
        touchdown_t - liftoff_t if liftoff_t is not None and touchdown_t is not None else None
    )
    return SingleSupportPhase(
        liftoff_frame=liftoff_frame,
        touchdown_frame=touchdown_frame,
        liftoff_time_s=liftoff_t,
        touchdown_time_s=touchdown_t,
        duration_s=duration_s,
        peak_frame=peak_frame,
        peak_time_s=peak_frame / fps,
        lifted_label="right",
        label_consistent=True,
        has_interpolated_boundary=has_interpolated_boundary,
        has_internal_gap=has_internal_gap,
    )


def test_detect_turns_nominal_three_turns_and_end_to_end_ca9() -> None:
    """3 tours complets à 240 i/s + vrai test CA9 de bout en bout (pied droit synthétique
    posé 40 ms avant le point bas passé par T07a -> T07b -> T07c : Δ = 40 ms ± 1 image)."""
    fps = 240.0
    image_size = (432, 320)
    positions, timestamps, interpolated = _make_standing_sequence(
        800, fps=fps, image_size=image_size, tibia_px=50.0
    )
    # 3 tours de 0,80 s (192 img) : points bas en 100, 292, 484, 676
    for center in (100, 292, 484, 676):
        _add_wrist_low_bump(positions, center=center, half_width=35, depth_px=25.0)
    # Tour 1 : lever 160, pose 240 ; Tour 2 : lever 352, pose 432 ;
    # Tour 3 (CA9) : lever 586, pose 666 (10 img = 41,67 ms avant 676 -> 40 ms ± 1/240 s).
    # T07d : écart de levers 234/192 = 1,22 × le précédent, dans la bande de chaînage.
    _add_lift_bump(positions, 160, 240, height_px=25.0, image_height=image_size[1])
    _add_lift_bump(positions, 352, 432, height_px=25.0, image_height=image_size[1])
    _add_lift_bump(positions, 586, 666, height_px=25.0, image_height=image_size[1])

    support_res = detect_single_support_phases(positions, timestamps, interpolated, image_size)
    low_point_res = detect_hand_low_points(positions, timestamps, interpolated, image_size)
    result = detect_turns(support_res, low_point_res, positions, timestamps, interpolated)

    assert len(result.turns) == 3
    t1, t2, t3 = result.turns
    assert t1.turn_index == 1
    assert t1.duration_s == pytest.approx(192.0 / fps, abs=1.0 / fps)
    assert t1.single_support_s == pytest.approx(80.0 / fps, abs=2.0 / fps)
    assert t1.double_support_s == pytest.approx(112.0 / fps, abs=2.0 / fps)
    assert t1.delta_s == pytest.approx(52.0 / fps, abs=2.0 / fps)
    assert t1.phi_ratio == pytest.approx(52.0 / 192.0, abs=0.015)

    # CA9 : 40 ms ± 1 image (1/240 s)
    assert t3.delta_s == pytest.approx(0.040, abs=1.0 / fps)
    assert t3.double_support_s is None
    assert all(not t.duration_low_confidence for t in result.turns)
    assert all(not t.support_low_confidence for t in result.turns)
    assert all(not t.delta_low_confidence for t in result.turns)


def test_detect_turns_entry_gap_boundary_on_normal_cycle() -> None:
    """Seuil d'entrée 0,75 s sur un cycle normal (<= 1,30 s) : accepté à 0,70 s, rejeté à 0,80 s
    (et moulinets antérieurs exclus)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(900, fps=fps)

    # 1. Moulinet en 50, point bas d'entrée en 200 à 0,70 s (168 img) du 1er lever (368) -> accepté
    lp_ok = [_make_low_point(50, fps), _make_low_point(200, fps), _make_low_point(440, fps)]
    phases = [_make_support_phase(368, 420, 394, fps)]
    res_ok = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=lp_ok, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_ok.turns) == 1
    assert res_ok.turns[0].start_low_point == lp_ok[1]
    assert res_ok.turns[0].duration_s == pytest.approx(240.0 / fps)

    # 2. Point bas à 0,80 s (> 0,75 s) du 1er lever (392), cycle 1,10 s <= 1,30 s -> rejeté
    lp_far = [_make_low_point(200, fps), _make_low_point(464, fps)]
    phases_far = [_make_support_phase(392, 444, 418, fps)]
    res_far = detect_turns(
        SupportDetectionResult(phases=phases_far, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=lp_far, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_far.turns) == 1
    assert res_far.turns[0].start_low_point is None
    assert res_far.turns[0].end_low_point == lp_far[1]
    assert res_far.turns[0].duration_s is None
    assert res_far.turns[0].phi_ratio is None
    assert res_far.turns[0].duration_low_confidence is True
    assert res_far.turns[0].delta_low_confidence is False


def test_detect_turns_constat_1_single_phase_in_long_span_has_no_super_turn() -> None:
    """Constat 1 : point bas intermédiaire masqué (cycle de 1,40 s > 1,30 s) avec 1 seule phase
    ne crée pas de super-tour fiable (duration_s None, duration_low_confidence True)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    # 100 -> 436 = 336 img = 1,40 s ; phase (256..336) à 0,65 s de 100 et 0,75 s de 436
    low_points = [_make_low_point(100, fps), _make_low_point(436, fps)]
    phases = [_make_support_phase(256, 336, 296, fps)]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 1
    t = result.turns[0]
    assert t.duration_s is None
    assert t.phi_ratio is None
    assert t.duration_low_confidence is True


def test_detect_turns_constat_2_empty_cycle_preserves_turn_count_and_breaks_double_support() -> (
    None
):
    """Constat 2 : si T07a rate la phase du cycle 2 sans zone illisible, 3 tours sont émis,
    le tour 3 garde l'index 3 et double_support_s du tour 1 vaut None (pas 1,27 s)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(800, fps=fps)
    low_points = [
        _make_low_point(100, fps),
        _make_low_point(292, fps),
        _make_low_point(484, fps),
        _make_low_point(676, fps),
    ]
    phases = [
        _make_support_phase(160, 240, 200, fps),
        _make_support_phase(544, 624, 584, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 3
    assert [t.turn_index for t in result.turns] == [1, 2, 3]
    assert result.turns[0].double_support_s is None
    assert result.turns[1].support_phase is None
    assert result.turns[1].duration_s == pytest.approx(192.0 / fps)
    assert result.turns[1].support_low_confidence is True
    assert result.turns[1].delta_low_confidence is True
    assert result.turns[1].duration_low_confidence is False
    assert result.turns[2].delta_s == pytest.approx(52.0 / fps)


def test_detect_turns_constat_3_two_phases_before_first_low_point_do_not_share_closure() -> None:
    """Constat 3 : deux phases avant le 1er point bas détecté ne se ferment pas sur le même
    point bas (la 1re a end_low_point=None et delta_low_confidence=True)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    low_points = [_make_low_point(484, fps)]
    phases = [
        _make_support_phase(200, 280, 240, fps),
        _make_support_phase(352, 432, 392, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].end_low_point is None
    assert result.turns[0].delta_s is None
    assert result.turns[0].delta_low_confidence is True
    assert result.turns[1].end_low_point == low_points[0]
    assert result.turns[1].delta_s == pytest.approx(52.0 / fps)
    assert result.turns[1].delta_low_confidence is False


def test_detect_turns_constat_4_two_fast_turns_in_short_span_emit_both_turns() -> None:
    """Constat 4 : deux tours rapides de 0,55 s (1,10 s < 1,30 s) avec point bas intermédiaire
    masqué (2 levers dans le même cycle) émettent les 2 tours sans jeter de phase."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(500, fps=fps)
    # 100 -> 364 = 264 img = 1,10 s (< 1,30 s), avec 2 appuis (140..190 et 272..322)
    low_points = [_make_low_point(100, fps), _make_low_point(364, fps)]
    phases = [
        _make_support_phase(140, 190, 165, fps),
        _make_support_phase(272, 322, 297, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].start_low_point == low_points[0]
    assert result.turns[0].end_low_point is None
    assert result.turns[0].duration_s is None
    assert result.turns[1].start_low_point is None
    assert result.turns[1].end_low_point == low_points[1]
    assert result.turns[1].delta_s == pytest.approx(42.0 / fps)


def test_detect_turns_constat_8_and_hindelang_without_low_points() -> None:
    """Constat 8 + chemin Hindelang (aucun point bas) : deux fragments coupés par un trou interne
    (lever, None) + (None, pose) sont regroupés en 1 tour, et unreadable_intervals est fusionné."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(600, fps=fps)
    phases = [
        _make_support_phase(100, None, 130, fps),
        _make_support_phase(None, 180, 155, fps),
        _make_support_phase(290, 360, 325, fps),
    ]
    iv_foot = UnreadableInterval(135, 150, 135.0 / fps, 150.0 / fps, 15.0 / fps)
    iv_wrist = UnreadableInterval(145, 220, 145.0 / fps, 220.0 / fps, 75.0 / fps)

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[iv_foot]),
        LowPointDetectionResult(low_points=[], unreadable_intervals=[iv_wrist]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].single_support_s == pytest.approx(80.0 / fps)
    assert result.turns[0].double_support_s == pytest.approx(110.0 / fps)
    assert result.turns[0].duration_low_confidence is True
    assert result.turns[0].delta_low_confidence is True
    assert result.turns[1].double_support_s is None
    assert len(result.unreadable_intervals) == 1
    assert result.unreadable_intervals[0].start_frame == 135
    assert result.unreadable_intervals[0].end_frame == 220


def test_detect_turns_trailing_phases_after_last_low_point() -> None:
    """Branche phases suivant le dernier point bas : le 1er tour suivant s'ouvre sur last_lp
    avec end_low_point=None, et le suivant a start_low_point=None."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    low_points = [_make_low_point(100, fps)]
    phases = [
        _make_support_phase(160, 240, 200, fps),
        _make_support_phase(352, 432, 392, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].start_low_point == low_points[0]
    assert result.turns[0].end_low_point is None
    assert result.turns[0].double_support_s == pytest.approx(112.0 / fps)
    assert result.turns[1].start_low_point is None
    assert result.turns[1].end_low_point is None


def test_detect_turns_h12_closure_vs_nearest_and_late_touchdown() -> None:
    """H12 : utilise toujours le point bas de clôture (pas le plus proche à l'ouverture),
    et donne Δ < 0 sans saut de +T_k quand une pose tombe après le point bas de clôture."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    low_points = [_make_low_point(100, fps), _make_low_point(292, fps), _make_low_point(484, fps)]
    # Tour 1 : pose en 184 (à 0,35 s de 100 < 0,45 s de 292) -> Δ_1 = +0,45 s (clôture, pas -0,35 s)
    # Tour 2 : pose tardive en 490 (6 img après 484) -> Δ_2 = -6 / 240 s
    phases = [
        _make_support_phase(120, 184, 152, fps),
        _make_support_phase(360, 490, 425, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert result.turns[0].delta_s == pytest.approx((292.0 - 184.0) / fps)
    assert result.turns[1].delta_s == pytest.approx(-6.0 / fps)
    assert result.turns[1].phi_ratio == pytest.approx(-6.0 / 192.0)


def test_detect_turns_ca5_mid_support_occlusion_and_r3_thresholds() -> None:
    """CA5 (durée ~342 ms à 240 i/s = 82 img) + R3 : masque au milieu de l'appui lève support
    sans lever delta ; masque local sur la pose lève delta_low_confidence ; frontière 0,80."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(800, fps=fps)
    low_points = [_make_low_point(100, fps), _make_low_point(340, fps), _make_low_point(580, fps)]
    # Tour 1 : appui 150..270 (120 img = 0,50 s), masque complet de 82 img (168..249 = 342 ms)
    # Tour 2 : appui 390..510, masque local autour de la pose 510 (508..512) -> delta_low_conf True
    phases = [
        _make_support_phase(150, 270, 210, fps),
        _make_support_phase(390, 510, 450, fps),
    ]
    positions[168:250, :, :] = np.nan
    positions[508:513, [LEFT_HEEL, RIGHT_HEEL, LEFT_FOOT_INDEX, RIGHT_FOOT_INDEX], :] = np.nan

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    t1, t2 = result.turns
    assert t1.support_low_confidence is True
    assert t1.duration_low_confidence is False
    assert t1.delta_low_confidence is False
    assert t2.delta_low_confidence is True


def test_detect_turns_selects_primary_phase_r1_r8_and_validation() -> None:
    """Sélection de la phase complète face à un fragment court, propagation R1, invariance R8
    (120 vs 240 i/s) et validation ValueError des paramètres."""
    pos_240, ts_240, interp_240 = _make_standing_sequence(700, fps=240.0)
    lp_240 = [
        _make_low_point(100, 240.0),
        _make_low_point(292, 240.0, has_interpolated_window=True),
        _make_low_point(484, 240.0),
    ]
    # Fragment court (110..None) + phase complète (160..240) dans le même cycle
    ph_240 = [
        _make_support_phase(110, None, 120, 240.0),
        _make_support_phase(160, 240, 200, 240.0),
        _make_support_phase(352, 432, 392, 240.0),
    ]

    pos_120, ts_120, interp_120 = _make_standing_sequence(350, fps=120.0)
    lp_120 = [
        _make_low_point(50, 120.0),
        _make_low_point(146, 120.0, has_interpolated_window=True),
        _make_low_point(242, 120.0),
    ]
    ph_120 = [
        _make_support_phase(80, 120, 100, 120.0),
        _make_support_phase(176, 216, 196, 120.0),
    ]

    res_240 = detect_turns(
        SupportDetectionResult(phases=ph_240, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=lp_240, unreadable_intervals=[]),
        pos_240,
        ts_240,
        interp_240,
    )
    res_120 = detect_turns(
        SupportDetectionResult(phases=ph_120, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=lp_120, unreadable_intervals=[]),
        pos_120,
        ts_120,
        interp_120,
    )

    assert len(res_240.turns) == 2
    assert res_240.turns[0].single_support_s == pytest.approx(80.0 / 240.0)
    assert res_240.turns[0].has_interpolated_event is True
    for t_120, t_240 in zip(res_120.turns, res_240.turns, strict=True):
        assert t_120.duration_s == pytest.approx(t_240.duration_s)
        assert t_120.delta_s == pytest.approx(t_240.delta_s)
        assert t_120.phi_ratio == pytest.approx(t_240.phi_ratio)

    with pytest.raises(ValueError, match="max_entry_gap_s"):
        detect_turns(
            SupportDetectionResult(phases=[], unreadable_intervals=[]),
            LowPointDetectionResult(low_points=[], unreadable_intervals=[]),
            pos_240,
            ts_240,
            interp_240,
            max_entry_gap_s=0.0,
        )
    with pytest.raises(ValueError, match="max_turn_duration_s"):
        detect_turns(
            SupportDetectionResult(phases=[], unreadable_intervals=[]),
            LowPointDetectionResult(low_points=[], unreadable_intervals=[]),
            pos_240,
            ts_240,
            interp_240,
            max_turn_duration_s=-1.0,
        )
    with pytest.raises(ValueError, match="min_reliable_ratio"):
        detect_turns(
            SupportDetectionResult(phases=[], unreadable_intervals=[]),
            LowPointDetectionResult(low_points=[], unreadable_intervals=[]),
            pos_240,
            ts_240,
            interp_240,
            min_reliable_ratio=1.5,
        )


def test_detect_turns_constats_1_2_do_not_bridge_double_support_across_missed_turn() -> None:
    """Constats 1 & 2 : si un point bas ET un appui sont ratés (double appui apparent 1,27 s)
    ou si un pas d'entrée parasite précède le 1er vrai appui (3,54 s), t_double vaut None."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(1400, fps=fps)

    # Cas A : pas parasite en 50..80 (duration 30 img), puis vrais tours en 900 -> 1092 -> 1284
    lp_a = [_make_low_point(900, fps), _make_low_point(1092, fps), _make_low_point(1284, fps)]
    ph_a = [
        _make_support_phase(50, 80, 65, fps),
        _make_support_phase(960, 1040, 1000, fps),
        _make_support_phase(1152, 1232, 1192, fps),
    ]
    res_a = detect_turns(
        SupportDetectionResult(phases=ph_a, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=lp_a, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_a.turns) == 2
    assert res_a.turns[0].double_support_s == pytest.approx((1152.0 - 1040.0) / fps)
    assert res_a.turns[1].double_support_s is None

    # Cas B : point bas 292 ET appui 2 ratés -> t_double apparent = (544 - 240) / 240 = 1,267 s
    lp_b = [_make_low_point(100, fps), _make_low_point(484, fps), _make_low_point(676, fps)]
    ph_b = [
        _make_support_phase(160, 240, 200, fps),
        _make_support_phase(544, 624, 584, fps),
    ]
    res_b = detect_turns(
        SupportDetectionResult(phases=ph_b, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=lp_b, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert res_b.turns[0].double_support_s is None


def test_detect_turns_constat_2_does_not_merge_fragments_across_low_point_or_long_span() -> None:
    """Constat 2 : deux fragments (lever, None) + (None, pose) séparés par un point bas ou
    durant > 0,65 s (ex. 1,13 s) ne sont pas fusionnés en un faux appui de 1,13 s."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    low_points = [_make_low_point(100, fps), _make_low_point(292, fps), _make_low_point(484, fps)]
    # Fragment 1 en 160 (tour 1), point bas en 292, fragment 2 pose en 432 (tour 2)
    # : écart total de 272 img (1,13 s > 0,65 s)
    phases = [
        _make_support_phase(160, None, 200, fps),
        _make_support_phase(None, 432, 392, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].single_support_s is None
    assert result.turns[1].single_support_s is None
    assert result.turns[1].delta_s == pytest.approx((484.0 - 432.0) / fps)


def test_detect_turns_constat_3_long_span_checks_compatibility_before_proximity() -> None:
    """Constat 3 : sur un cycle > 1,30 s au 1er tour où dist_start = 0,85 s (> 0,75 s d'entrée)
    mais dist_end = 0,95 s (<= 1,30 s), la borne de fin est conservée (Δ non perdu)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    # 100 -> 532 = 432 img = 1,80 s (> 1,30 s) ; lever en 304 (0,85 s après 100, 0,95 s avant 532)
    low_points = [_make_low_point(100, fps), _make_low_point(532, fps)]
    phases = [_make_support_phase(304, 384, 344, fps)]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 1
    assert result.turns[0].start_low_point is None
    assert result.turns[0].end_low_point == low_points[1]
    assert result.turns[0].delta_s == pytest.approx((532.0 - 384.0) / fps)
    assert result.turns[0].delta_low_confidence is False


def test_detect_turns_constat_4_ignores_windup_step_and_post_release_recovery_step() -> None:
    """Constat 4 : un pas d'ajustement avant deux cycles vides de moulinets et un pas de
    récupération après le lâcher (> 0,75 s après le dernier point bas) ne créent pas de tours."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(1400, fps=fps)
    # 50..242 : pas parasite pendant moulinet ; 242..434 et 434..626 : 2 cycles vides moulinet ;
    # 626 -> 818 -> 1010 : 2 vrais tours ; 1200..1260 : pas de récupération (0,79 s > 0,75 s)
    low_points = [
        _make_low_point(50, fps),
        _make_low_point(242, fps),
        _make_low_point(434, fps),
        _make_low_point(626, fps),
        _make_low_point(818, fps),
        _make_low_point(1010, fps),
    ]
    phases = [
        _make_support_phase(110, 170, 140, fps),
        _make_support_phase(686, 766, 726, fps),
        _make_support_phase(878, 958, 918, fps),
        _make_support_phase(1200, 1260, 1230, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].start_low_point == low_points[3]
    assert result.turns[1].end_low_point == low_points[5]


def test_detect_turns_ca5_342ms_mask_anywhere_in_turn_flags_low_confidence() -> None:
    """Constat 5 (CA5) : un masquage complet de 342 ms (82 img à 240 i/s) placé en double appui
    (loin d'un appui réaliste de 0,33 s et des points bas) lève support_low_confidence."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(700, fps=fps)
    low_points = [_make_low_point(100, fps), _make_low_point(292, fps), _make_low_point(484, fps)]
    # Tour 1 : 100 -> 292 (0,80 s), appui réaliste 120..200 (0,33 s), masque 82 img en 205..286
    phases = [
        _make_support_phase(120, 200, 160, fps),
        _make_support_phase(352, 432, 392, fps),
    ]
    positions[205:287, :, :] = np.nan

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert result.turns[0].support_low_confidence is True
    assert result.turns[0].low_confidence is True


def test_detect_turns_hindelang_with_distant_windup_low_points() -> None:
    """Vrai scénario Hindelang : deux points bas avant les tours (659, 1048) suivis de 3 appuis
    enchaînés 1,80 s (> 0,75 s) après 1048 -> 3 tours à bornes None (pas 0 tour)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(2100, fps=fps)
    low_points = [_make_low_point(659, fps), _make_low_point(1048, fps)]
    phases = [
        _make_support_phase(1479, 1554, 1516, fps),
        _make_support_phase(1669, 1736, 1702, fps),
        _make_support_phase(1815, 1880, 1847, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 3
    assert all(t.start_low_point is None and t.end_low_point is None for t in result.turns)
    assert [t.single_support_s for t in result.turns] == pytest.approx(
        [75.0 / fps, 67.0 / fps, 65.0 / fps]
    )
    assert result.turns[0].double_support_s == pytest.approx(115.0 / fps)
    assert result.turns[1].double_support_s == pytest.approx(79.0 / fps)
    assert result.turns[2].double_support_s is None
    assert all(
        t.duration_low_confidence and not t.support_low_confidence and t.delta_low_confidence
        for t in result.turns
    )


def test_detect_turns_reviewer_a_missed_second_turn_keeps_all_four_turns() -> None:
    """Point A : 4 tours [lp_0..lp_4] où T07a rate l'appui du tour 2 -> conserve les 4 tours."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(1000, fps=fps)
    low_points = [_make_low_point(100 + 192 * i, fps) for i in range(5)]
    phases = [
        _make_support_phase(160, 240, 200, fps),
        _make_support_phase(544, 624, 584, fps),
        _make_support_phase(736, 816, 776, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 4
    assert [t.turn_index for t in result.turns] == [1, 2, 3, 4]
    assert result.turns[0].support_phase == phases[0]
    assert result.turns[1].support_phase is None
    assert result.turns[1].support_low_confidence is True
    assert result.turns[2].support_phase == phases[1]
    assert result.turns[3].support_phase == phases[2]


def test_detect_turns_reviewer_b_pre_low_point_adjustment_step_does_not_open_windups() -> None:
    """Point B : un pas d'ajustement avant le 1er point bas suivi de 2 cycles vides de moulinets
    et de 2 vrais tours ne produit que les 2 vrais tours (pas 5 tours)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(1100, fps=fps)
    low_points = [_make_low_point(200 + 192 * i, fps) for i in range(5)]
    phases = [
        _make_support_phase(120, 170, 145, fps),
        _make_support_phase(644, 724, 684, fps),
        _make_support_phase(836, 916, 876, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[0].start_low_point == low_points[2]
    assert result.turns[1].end_low_point == low_points[4]


def test_detect_turns_reviewer_c_post_release_recovery_step_excluded() -> None:
    """Point C : après 2 tours fermés et poignets lisibles, un pas de récupération 0,60 s après
    la dernière pose est exclu (2 tours, turns[1].double_support_s is None)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(800, fps=fps)
    low_points = [_make_low_point(100, fps), _make_low_point(292, fps), _make_low_point(484, fps)]
    phases = [
        _make_support_phase(160, 240, 200, fps),
        _make_support_phase(352, 432, 392, fps),
        _make_support_phase(576, 636, 606, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[1].double_support_s is None


def test_detect_turns_reviewer_d_three_chained_phases_before_first_low_point() -> None:
    """Point D : un point bas en 700 précédé de 3 appuis enchaînés produit 3 tours."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(800, fps=fps)
    low_points = [_make_low_point(700, fps)]
    phases = [
        _make_support_phase(160, 240, 200, fps),
        _make_support_phase(352, 432, 392, fps),
        _make_support_phase(544, 624, 584, fps),
    ]

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 3
    assert result.turns[0].end_low_point is None
    assert result.turns[1].end_low_point is None
    assert result.turns[2].end_low_point == low_points[0]


def test_detect_turns_ca5_mask_in_last_turn_double_support_without_low_points() -> None:
    """Mineur CA5 : sur un tour sans point bas, un masquage de 342 ms (82 img à 240 i/s)
    pendant le double appui du dernier tour lève support_low_confidence."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(600, fps=fps)
    phases = [
        _make_support_phase(100, 180, 140, fps),
        _make_support_phase(290, 370, 330, fps),
    ]
    positions[380:462, :, :] = np.nan

    result = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=[], unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2
    assert result.turns[1].support_low_confidence is True


def test_detect_turns_pre_low_points_with_trailing_lp_and_missed_support() -> None:
    """Relecture 3 (ajout d'un point bas) : 3 appuis avant lp_0 + 1 point bas post-lâcher
    donnent 3 tours (pas 0) ; 4 tours avant lp_0 avec 1 appui raté donnent 4 tours (pas 1)."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(1100, fps=fps)

    # Sous-cas 1 : 3 appuis avant 700 + point bas post-lâcher en 892 -> 3 tours
    res_trailing_lp = detect_turns(
        SupportDetectionResult(
            phases=[
                _make_support_phase(160, 240, 200, fps),
                _make_support_phase(352, 432, 392, fps),
                _make_support_phase(544, 624, 584, fps),
            ],
            unreadable_intervals=[],
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(700, fps), _make_low_point(892, fps)],
            unreadable_intervals=[],
        ),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_trailing_lp.turns) == 3
    assert res_trailing_lp.turns[2].end_low_point is not None
    assert res_trailing_lp.turns[2].end_low_point.frame == 700

    # Sous-cas 2 : 4 tours avant 900 avec appui 2 raté par T07a -> 4 tours (dont tour 2 vide)
    res_missed = detect_turns(
        SupportDetectionResult(
            phases=[
                _make_support_phase(160, 240, 200, fps),
                _make_support_phase(544, 624, 584, fps),
                _make_support_phase(736, 816, 776, fps),
            ],
            unreadable_intervals=[],
        ),
        LowPointDetectionResult(low_points=[_make_low_point(900, fps)], unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_missed.turns) == 4
    assert res_missed.turns[1].support_phase is None
    assert res_missed.turns[1].support_low_confidence is True


def test_detect_turns_ignores_trailing_empty_cycle_and_chained_recovery_steps() -> None:
    """Relecture 3 : un cycle vide après le lâcher ne crée pas de tour fantôme, et deux pas
    de récupération enchaînés après des tours fermés (poignets lisibles) sont exclus."""
    fps = 240.0
    positions, timestamps, interpolated = _make_standing_sequence(1000, fps=fps)

    # Sous-cas 1 : cycle vide [484, 676] après 2 vrais tours -> 2 tours (pas 3)
    res_empty_tail = detect_turns(
        SupportDetectionResult(
            phases=[
                _make_support_phase(160, 240, 200, fps),
                _make_support_phase(352, 432, 392, fps),
            ],
            unreadable_intervals=[],
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(i, fps) for i in (100, 292, 484, 676)],
            unreadable_intervals=[],
        ),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_empty_tail.turns) == 2

    # Sous-cas 2 : 2 pas de récupération enchaînés (576..636 et 720..780) après 2 tours fermés
    res_two_recovery = detect_turns(
        SupportDetectionResult(
            phases=[
                _make_support_phase(160, 240, 200, fps),
                _make_support_phase(352, 432, 392, fps),
                _make_support_phase(576, 636, 606, fps),
                _make_support_phase(720, 780, 750, fps),
            ],
            unreadable_intervals=[],
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(i, fps) for i in (100, 292, 484)],
            unreadable_intervals=[],
        ),
        positions,
        timestamps,
        interpolated,
    )
    assert len(res_two_recovery.turns) == 2
    assert res_two_recovery.turns[1].double_support_s is None


# --- T07d : spécification de la décision unique « est-ce un tour ? » -------------------------
# Écrits rouges avant la refonte (fiche .scratch/T07d-decision-unique-tour.md). Scénarios
# synthétiques à 240 i/s, appuis de 80 images, cadence nominale de 192 images (0,80 s) entre
# levers.


def _t07d_phase(liftoff: int, length: int = 80) -> SingleSupportPhase:
    """Appui simple synthétique de `length` images à partir du lever `liftoff`."""
    return _make_support_phase(liftoff, liftoff + length, liftoff + length // 2)


def _t07d_turns(
    phases: list[SingleSupportPhase], low_point_frames: list[int], n_frames: int
) -> TurnDetectionResult:
    positions, timestamps, interpolated = _make_standing_sequence(n_frames, fps=240.0)
    return detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(
            low_points=[_make_low_point(f) for f in low_point_frames], unreadable_intervals=[]
        ),
        positions,
        timestamps,
        interpolated,
    )


def _t07d_supports(result: TurnDetectionResult) -> list[SingleSupportPhase | None]:
    return [t.support_phase for t in result.turns]


def test_t07d_a1_missed_support_after_first_low_point_keeps_preceding_chain() -> None:
    """A1 : levers 160/352/(544 raté)/736 au rythme de 192 img, points bas 508/700/892 ->
    4 tours, l'appui raté devenant un tour vide signalé (aujourd'hui : 1 tour)."""
    phases = [_t07d_phase(160), _t07d_phase(352), _t07d_phase(736)]

    result = _t07d_turns(phases, [508, 700, 892], 1000)

    assert _t07d_supports(result) == [phases[0], phases[1], None, phases[2]]
    assert result.turns[2].low_confidence


@pytest.mark.parametrize("low_point_frames", [[100], [100, 292]], ids=["lp100", "lp100_292"])
def test_t07d_a2_n1_short_step_off_rhythm_is_not_a_turn(low_point_frames: list[int]) -> None:
    """A2 (C d'origine) et N1 : levers 160/352 au rythme de 192 img, puis un pas court
    (40 img) 268 img (1,40 × la cadence) après le dernier lever -> 2 tours, sans `t_double`
    vers ce pas ; ajouter le point bas 292 ne doit rien changer (aujourd'hui : 3 tours, puis 1)."""
    phases = [_t07d_phase(160), _t07d_phase(352), _t07d_phase(620, length=40)]

    result = _t07d_turns(phases, low_point_frames, 800)

    assert _t07d_supports(result) == [phases[0], phases[1]]
    assert result.turns[1].double_support_s is None


def test_t07d_n1_missed_closing_low_point_keeps_last_turn_in_rhythm() -> None:
    """N1 : moulinets (100, 340), entrée 600, points bas 792/984/1176(/1368), levers
    660/852/1044/1236 -> 4 tours avec ou sans le point bas de clôture 1368 ; sans lui, le dernier
    tour garde son appui et `end_low_point = None` (aujourd'hui : 3 tours)."""
    phases = [_t07d_phase(f) for f in (660, 852, 1044, 1236)]
    with_closure = _t07d_turns(phases, [100, 340, 600, 792, 984, 1176, 1368], 1500)
    without_closure = _t07d_turns(phases, [100, 340, 600, 792, 984, 1176], 1500)

    assert _t07d_supports(with_closure) == phases
    assert _t07d_supports(without_closure) == phases
    assert without_closure.turns[-1].end_low_point is None


def test_t07d_a3_adding_closing_low_point_never_removes_turns() -> None:
    """A3 (monotonie) : points bas tous les 192 img, levers 160/736/928 (deux appuis ratés de
    suite en plein lancer). Ajouter le point bas de clôture 1060 ne doit retirer aucun appui des
    tours (avant T07d : 4 tours sans lui, 2 avec, l'appui 160 étant perdu). Q2 : un trou de
    3 × la cadence coupe la chaîne, l'appui 160 n'est un tour dans aucun des deux cas."""
    phases = [_t07d_phase(160), _t07d_phase(736), _t07d_phase(928)]
    without_closure = _t07d_turns(phases, [100 + 192 * i for i in range(5)], 1200)
    with_closure = _t07d_turns(phases, [100 + 192 * i for i in range(6)], 1200)

    kept_without = [p for p in _t07d_supports(without_closure) if p is not None]
    kept_with = [p for p in _t07d_supports(with_closure) if p is not None]
    assert kept_with == kept_without
    assert len(with_closure.turns) >= len(without_closure.turns)
    # Q2 (décision 2026-12-15) : un trou de 3 × la cadence coupe la chaîne → tours 736 et 928
    assert _t07d_supports(with_closure) == [phases[1], phases[2]]
    assert _t07d_supports(without_closure) == [phases[1], phases[2]]


@pytest.mark.parametrize(("step_length", "expected"), [(40, 2), (80, 4)])
def test_t07d_q3_step_at_twice_the_cadence_after_last_turn(step_length: int, expected: int) -> None:
    """Q3 / N2 (décision 2026-12-15) : levers 160/352 au rythme de 192 img, puis un appui en 760
    (2,13 × la cadence, bande « appui raté »). Court (40 img < 0,8 × 80) : pas de récupération,
    retiré avec le tour vide qui le précède → 2 tours. Durée normale (80 img) : tour 4 avec un
    tour vide signalé avant lui → 4 tours."""
    phases = [_t07d_phase(160), _t07d_phase(352), _t07d_phase(760, length=step_length)]

    result = _t07d_turns(phases, [100, 292, 484, 676], 1000)

    assert len(result.turns) == expected
    if expected == 2:
        assert _t07d_supports(result) == [phases[0], phases[1]]
    else:
        assert _t07d_supports(result) == [phases[0], phases[1], None, phases[2]]
        assert result.turns[2].support_low_confidence


def test_t07d_q2_two_supports_far_apart_without_cadence_keep_one_turn() -> None:
    """Q2 / N4 (décision finale 2026-12-15, 2e relecture) : deux appuis seulement, 2,4 s d'écart,
    aucun écart de tour mesurable. « Tour + appui raté + tour » est indiscernable de « pas
    d'ajustement + tour » : la chaîne est coupée et le départage par points bas garde 736."""
    phases = [_t07d_phase(160), _t07d_phase(736)]

    result = _t07d_turns(phases, [900], 1000)

    assert _t07d_supports(result) == [phases[1]]
    assert result.turns[0].end_low_point is not None
    assert result.turns[0].end_low_point.frame == 900


@pytest.mark.parametrize(
    "low_point_frames",
    [[800, 992, 1184, 1376], [240, 520, 800, 992, 1184, 1376], [800, 896, 992, 1184, 1376]],
    ids=["base", "moulinets", "parasite"],
)
def test_t07d_monotony_added_low_points_never_remove_supports(
    low_point_frames: list[int],
) -> None:
    """Monotonie (relecture T07d) : appuis 860, 1052 et 1436 (l'appui 1244 raté). Ajouter des
    points bas de moulinets ou un point bas parasite ne retire aucun appui. Le point bas 1376
    clôt le tour vide (sans lui, l'appui 1436 serait un pas tardif non prouvé, 3e relecture H4)."""
    phases = [_t07d_phase(860), _t07d_phase(1052), _t07d_phase(1436)]

    result = _t07d_turns(phases, low_point_frames, 1700)

    assert _t07d_supports(result) == [phases[0], phases[1], None, phases[2]]


def test_t07d_isolated_steps_far_apart_are_not_chained_as_missed_supports() -> None:
    """2e relecture (H-b) : trois pas isolés tous les 2,5 s, sans point bas : aucun écart de tour
    n'est mesuré, donc aucun appui raté n'est inventé → un seul tour."""
    phases = [_t07d_phase(f) for f in (160, 760, 1360)]

    result = _t07d_turns(phases, [], 1600)

    assert len(result.turns) == 1


def test_t07d_recovery_step_at_1_35_cadence_without_closing_low_point_is_dropped() -> None:
    """2e relecture (M-a) : 4 tours au rythme de 192 img, puis un pas de durée normale à
    + 259 img (1,35 ×) sans point bas de clôture à ≤ 1,30 s : pas de récupération → 4 tours."""
    phases = [_t07d_phase(f) for f in (160, 352, 544, 736, 995)]

    result = _t07d_turns(phases, [100, 292, 484, 676, 868], 1400)

    assert _t07d_supports(result) == phases[:4]


def test_t07d_support_cut_in_three_fragments_is_one_support() -> None:
    """2e relecture (M-c) : un appui découpé en 3 fragments (levers 160, 240, 250) ; le 3e est
    à 90 img du 1er mais à 10 img du 2e : regroupement par le dernier membre → 3 tours."""
    frag1 = _make_support_phase(160, 200, 180)
    frag2 = _make_support_phase(240, 245, 242)
    frag3 = _make_support_phase(250, 330, 290)
    phases = [frag1, frag2, frag3, _t07d_phase(442), _t07d_phase(634)]

    result = _t07d_turns(phases, [100, 292, 484, 676], 900)

    assert len(result.turns) == 3
    assert None not in _t07d_supports(result)


def test_t07d_support_without_liftoff_keeps_the_rhythm() -> None:
    """Ancre (relecture T07d) : un appui sans lever (lever masqué, pose 240) ne doit pas fausser
    le rythme : son ancre est estimée à pose − durée médiane d'appui, pas à son pic → 3 tours."""
    first = _make_support_phase(None, 240, 200)
    phases = [first, _t07d_phase(352), _t07d_phase(544)]

    result = _t07d_turns(phases, [100, 292, 484, 676], 800)

    assert _t07d_supports(result) == phases


def test_t07d_occluded_trailing_support_keeps_its_turn() -> None:
    """Régression évitée (relecture T07d) : appuis 160 et 352, pieds illisibles sur 530..640,
    là où tombe le lever suivant attendu (544) → un 3e tour vide signalé, borné 484 → 676."""
    positions, timestamps, interpolated = _make_standing_sequence(800, fps=240.0)
    occlusion = UnreadableInterval(530, 640, 530 / 240.0, 640 / 240.0, 110 / 240.0)
    result = detect_turns(
        SupportDetectionResult(
            phases=[_t07d_phase(160), _t07d_phase(352)], unreadable_intervals=[occlusion]
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(f) for f in (100, 292, 484, 676)],
            unreadable_intervals=[],
        ),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 3
    last = result.turns[2]
    assert last.support_phase is None
    assert last.support_low_confidence
    assert last.start_low_point is not None and last.start_low_point.frame == 484
    assert last.end_low_point is not None and last.end_low_point.frame == 676


def test_t07d_occlusion_until_end_of_video_adds_at_most_one_turn() -> None:
    """2e relecture (H-a) : pieds illisibles de 530 jusqu'à la fin d'une vidéo de 4000 images :
    au plus un tour vide est ajouté (prouvé ici par le point bas de clôture 676) → 3 tours."""
    n = 4000
    positions, timestamps, interpolated = _make_standing_sequence(n, fps=240.0)
    occlusion = UnreadableInterval(530, n - 1, 530 / 240.0, (n - 1) / 240.0, (n - 531) / 240.0)
    result = detect_turns(
        SupportDetectionResult(
            phases=[_t07d_phase(160), _t07d_phase(352)], unreadable_intervals=[occlusion]
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(f) for f in (100, 292, 484, 676)],
            unreadable_intervals=[],
        ),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 3


def test_t07d_occlusion_until_end_without_low_point_adds_no_turn() -> None:
    """2e relecture (H-a) : même occlusion jusqu'à la fin mais sans point bas après 352 : rien ne
    prouve un 3e tour (athlète sorti du champ après le lâcher) → 2 tours."""
    n = 4000
    positions, timestamps, interpolated = _make_standing_sequence(n, fps=240.0)
    occlusion = UnreadableInterval(530, n - 1, 530 / 240.0, (n - 1) / 240.0, (n - 531) / 240.0)
    result = detect_turns(
        SupportDetectionResult(
            phases=[_t07d_phase(160), _t07d_phase(352)], unreadable_intervals=[occlusion]
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(f) for f in (100, 292, 484)], unreadable_intervals=[]
        ),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 2


def test_t07d_split_support_with_low_point_between_fragments_keeps_chain() -> None:
    """3e relecture (H1, monotonie) : appui 544 découpé en (lever 544, —) et (—, pose 664). Un
    point bas parasite en 600 entre les fragments ne doit pas couper la chaîne : l'appui est
    recomposé (lever du fragment, pose de l'autre) → 5 tours avec ou sans le point bas 600."""
    phases = [
        _t07d_phase(160),
        _t07d_phase(352),
        _make_support_phase(544, None, 560),
        _make_support_phase(None, 664, 620),
        _t07d_phase(736),
        _t07d_phase(928),
    ]

    for low_point_frames in ([100, 292, 484, 676, 868, 1060], [100, 292, 484, 600, 676, 868, 1060]):
        result = _t07d_turns(phases, low_point_frames, 1300)
        supports = _t07d_supports(result)
        assert len(result.turns) == 5
        assert phases[4] in supports and phases[5] in supports
        assert supports[2] is not None and supports[2].liftoff_frame == 544


def test_t07d_split_support_with_noise_liftoff_and_parasite_low_point_keeps_chain() -> None:
    """4e relecture (H-a) : bruit de lever (510, —) avant le vrai fragment (544, —) + (—, 664),
    et point bas parasite 600 qui empêche la fusion amont. La recomposition prend le lever le
    plus tardif avant la pose (544), pas le plus tôt (510) → 5 tours avec ou sans le point bas."""
    phases = [
        _t07d_phase(160),
        _t07d_phase(352),
        _make_support_phase(510, None, 515),
        _make_support_phase(544, None, 560),
        _make_support_phase(None, 664, 620),
        _t07d_phase(736),
        _t07d_phase(928),
    ]

    for low_point_frames in ([100, 292, 484, 676, 868, 1060], [100, 292, 484, 600, 676, 868, 1060]):
        result = _t07d_turns(phases, low_point_frames, 1300)
        supports = _t07d_supports(result)
        assert len(result.turns) == 5
        assert phases[5] in supports and phases[6] in supports


def test_t07d_full_parasite_support_closer_than_min_spacing_is_still_grouped() -> None:
    """4e relecture (H-b) : appui complet parasite de 68 img (0,85 × la médiane) en 666, à 70 img
    du vrai lever 736. La règle « deux appuis complets jamais regroupés » ne vaut qu'entre appuis
    à ≥ 0,35 s l'un de l'autre : ici ils sont regroupés → 5 tours, 736 et 928 gardés."""
    phases = [
        _t07d_phase(160),
        _t07d_phase(352),
        _t07d_phase(544),
        _make_support_phase(666, 734, 700),
        _t07d_phase(736),
        _t07d_phase(928),
    ]

    result = _t07d_turns(phases, [100, 292, 484, 676, 868, 1060], 1300)

    supports = _t07d_supports(result)
    assert len(result.turns) == 5
    assert phases[4] in supports and phases[5] in supports


def test_t07d_parasite_low_point_just_after_virtual_missed_turn_is_not_proof() -> None:
    """4e relecture (M-a) : pas tardif à 2,20 × (1158) et point bas parasite en 960, 13 img après
    le milieu supposé (947). La preuve du tour vide doit tomber près de sa clôture attendue
    [milieu + 0,5 u ; dernier lever] → 4 tours, pas 6 (tour vide de 0,38 s < H8)."""
    phases = [_t07d_phase(f) for f in (160, 352, 544, 736, 1158)]

    result = _t07d_turns(phases, [100, 292, 484, 676, 868, 960], 1600)

    assert _t07d_supports(result) == phases[:4]


def test_t07d_missed_last_support_needs_low_point_proof() -> None:
    """4e relecture (B-c) : la paire explicite du test de monotonie. Appuis 860, 1052, 1436 (1244
    raté) : sans point bas qui clôt le tour vide, 1436 est un pas tardif non prouvé → 2 tours ;
    avec 1376 → 4 tours. Un point bas ajouté n'a fait qu'ajouter des tours."""
    phases = [_t07d_phase(860), _t07d_phase(1052), _t07d_phase(1436)]

    without = _t07d_turns(phases, [800, 992, 1184], 1700)
    with_proof = _t07d_turns(phases, [800, 992, 1184, 1376], 1700)

    assert _t07d_supports(without) == phases[:2]
    assert _t07d_supports(with_proof) == [phases[0], phases[1], None, phases[2]]


def test_t07d_brief_foot_glitch_after_last_turn_adds_no_turn() -> None:
    """3e relecture (H2) : pieds illisibles 20 img (920..940) après le dernier tour ; l'appui
    attendu (928..1008) reste lisible à 85 % et aucun point bas ne clôt de tour → 4 tours."""
    n = 1600
    positions, timestamps, interpolated = _make_standing_sequence(n, fps=240.0)
    glitch = UnreadableInterval(920, 940, 920 / 240.0, 940 / 240.0, 20 / 240.0)
    result = detect_turns(
        SupportDetectionResult(
            phases=[_t07d_phase(f) for f in (160, 352, 544, 736)], unreadable_intervals=[glitch]
        ),
        LowPointDetectionResult(
            low_points=[_make_low_point(f) for f in (100, 292, 484, 676, 868)],
            unreadable_intervals=[],
        ),
        positions,
        timestamps,
        interpolated,
    )

    assert len(result.turns) == 4


@pytest.mark.parametrize(
    ("phases", "low_point_frames", "kept"),
    [
        (
            [_t07d_phase(f, length=60) for f in (160, 360, 505, 610)]
            + [_make_support_phase(557, 567, 562)],
            [],
            4,
        ),
        (
            [_t07d_phase(f) for f in (160, 352, 544, 736)]
            + [_make_support_phase(220, 225, 222), _make_support_phase(290, 295, 292)],
            [100, 292, 484, 676, 868],
            4,
        ),
    ],
    ids=["bruit-entre-tours-courts", "deux-bruits-double-appui"],
)
def test_t07d_noise_fragment_never_merges_two_full_supports(
    phases: list[SingleSupportPhase], low_point_frames: list[int], kept: int
) -> None:
    """3e relecture (H3) : un fragment de bruit entre deux appuis complets ne les fond pas en
    un seul par regroupement « glissant » : deux appuis complets de durée normale = deux tours."""
    ordered = sorted(phases, key=lambda p: p.peak_frame)
    result = _t07d_turns(ordered, low_point_frames, 1100)

    assert len(result.turns) == kept
    assert all(
        s is not None and s.duration_s is not None and s.duration_s > 0.2
        for s in _t07d_supports(result)
    )


@pytest.mark.parametrize("step_offset", [355, 422], ids=["1.85x", "2.20x"])
def test_t07d_late_recovery_step_after_virtual_missed_support_is_dropped(step_offset: int) -> None:
    """3e relecture (H4) : 4 tours à 192 img, puis un pas de durée normale à 1,85 × ou 2,20 × la
    cadence, sans point bas pour clore ni le pas ni le tour vide supposé → 4 tours, pas 6."""
    phases = [_t07d_phase(f) for f in (160, 352, 544, 736, 736 + step_offset)]

    result = _t07d_turns(phases, [100, 292, 484, 676, 868], 1600)

    assert _t07d_supports(result) == phases[:4]


def test_t07d_short_step_removal_does_not_cascade_to_late_last_turn() -> None:
    """3e relecture (M1) : dernier tour un peu tardif (800, 1,33 ×) puis pas court (1050,
    40 img). Q3 retire le pas court ; la règle du pas tardif ne s'applique pas en cascade →
    le tour 800 reste (N1 : un point bas de clôture manqué garde le dernier tour)."""
    phases = [_t07d_phase(f) for f in (160, 352, 544, 800)] + [_t07d_phase(1050, length=40)]

    result = _t07d_turns(phases, [100, 292, 484, 676], 1400)

    assert _t07d_supports(result) == phases[:4]


def test_t07d_adjustment_step_before_entry_does_not_steal_first_turn() -> None:
    """Pas d'ajustement (relecture T07d) : appui 160 puis tours 448/640/832 au rythme de 192 img.
    Le premier écart (288 img, 1,2 s) est plausible mais hors rythme de l'écart suivant
    (192 / 288 = 0,67) : la chaîne se coupe avant 448, qui reste un tour → 3 tours."""
    phases = [_t07d_phase(f) for f in (160, 448, 640, 832)]

    result = _t07d_turns(phases, [388, 580, 772, 964], 1100)

    assert _t07d_supports(result) == phases[1:]


def test_t07d_turns_shortening_by_27_percent_stay_chained() -> None:
    """Raccourcissement (relecture T07d) : écarts de levers 200, 145, 105 img (rapports 0,725) :
    des tours qui raccourcissent vite restent une seule chaîne → 4 tours."""
    phases = [_t07d_phase(f, length=60) for f in (160, 360, 505, 610)]

    result = _t07d_turns(phases, [], 800)

    assert _t07d_supports(result) == phases


def test_t07d_equal_chains_are_separated_by_low_points() -> None:
    """Choix de la chaîne (décision 2026-12-15) : deux chaînes de 2 appuis, coupées par un écart
    de 2,85 × la cadence ; seule la seconde est entourée de points bas → elle est gardée."""
    phases = [_t07d_phase(f) for f in (160, 352, 900, 1092)]

    result = _t07d_turns(phases, [840, 1032, 1224], 1400)

    assert _t07d_supports(result) == [phases[2], phases[3]]
    assert [t.start_low_point.frame if t.start_low_point else None for t in result.turns] == [
        840,
        1032,
    ]


def test_t07d_two_supports_closer_than_min_spacing_are_one_support() -> None:
    """Fragments (décision 2026-12-15) : deux appuis complets dont les levers sont à 70 img
    (0,29 s < 0,35 s) sont un même appui découpé ; on garde le principal (le plus long)."""
    short = _make_support_phase(160, 200, 180)
    main = _make_support_phase(230, 310, 270)
    nxt = _t07d_phase(422)

    result = _t07d_turns([short, main, nxt], [100, 292, 484], 700)

    assert _t07d_supports(result) == [main, nxt]


# --- T07e (partie B) : R3 sur SupportDetectionResult.unreadable_intervals --------------------
# Fenêtre asymétrique de 50 ms par borne datée (dérivée de config.py) :
# - lever t_LD : [t_LD - (0,015 + 0,020), t_LD + 0,015] = [t_LD - 35 ms, t_LD + 15 ms]
# - pose  t_PD : [t_PD - 0,015, t_PD + (0,015 + 0,020)] = [t_PD - 15 ms, t_PD + 35 ms]
# Seuil R3 : faible confiance si recouvrement illisible > 20 % (> 10 ms) sur au moins une borne.


def _make_unreadable_interval_s(start_s: float, end_s: float, fps: float) -> UnreadableInterval:
    """Construit un UnreadableInterval (convention T06) à partir de bornes en secondes."""
    start_frame = round(start_s * fps)
    end_frame = round(end_s * fps)
    s_t = start_frame / fps
    e_t = end_frame / fps
    return UnreadableInterval(
        start_frame=start_frame,
        end_frame=end_frame,
        start_time_s=s_t,
        end_time_s=e_t,
        duration_s=e_t - s_t,
    )


def _run_t07e_b_turns(
    unreadable_intervals: list[UnreadableInterval],
    fps: float = 240.0,
) -> TurnDetectionResult:
    """Deux tours complets avec positions entièrement finies ; seul unreadable_intervals varie.

    Chronologie (secondes exactes à 120, 200 et 240 i/s) :
    - points bas : 0,50 s, 1,30 s, 2,10 s ;
    - tour 1 : lever 0,75 s, pose 1,05 s ; tour 2 : lever 1,55 s, pose 1,85 s.
    """
    n_frames = round(3.0 * fps)
    positions, timestamps, interpolated = _make_standing_sequence(n_frames, fps=fps)
    low_points = [
        _make_low_point(round(0.50 * fps), fps),
        _make_low_point(round(1.30 * fps), fps),
        _make_low_point(round(2.10 * fps), fps),
    ]
    phases = [
        _make_support_phase(round(0.75 * fps), round(1.05 * fps), round(0.90 * fps), fps),
        _make_support_phase(round(1.55 * fps), round(1.85 * fps), round(1.70 * fps), fps),
    ]
    return detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=unreadable_intervals),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )


@pytest.mark.parametrize(
    (
        "boundary",
        "gap_s",
        "expected_delta_low",
        "expect_double_support",
        "expected_turn2_support_low",
    ),
    [
        ("liftoff", (0.725, 0.750), False, True, False),
        ("touchdown", (1.050, 1.075), True, False, False),
        ("next_liftoff", (1.550, 1.5625), False, True, True),
    ],
)
def test_t07e_b1_unreadable_in_boundary_window_flags_support_and_delta(
    boundary: str,
    gap_s: tuple[float, float],
    expected_delta_low: bool,
    expect_double_support: bool,
    expected_turn2_support_low: bool,
) -> None:
    """B1 : zone illisible (> 20 %) dans la fenêtre d'une borne utilisée par le tour 1.

    - liftoff (25 ms = 50 % avant t_LD) : double_support_s présent, support T1 = True.
    - touchdown (25 ms = 50 % après t_PD) : has_intervening_foot_gap annule double_support_s,
      mais single_support_s et delta_s utilisent t_PD -> support T1 = True, delta T1 = True.
    - next_liftoff (12,5 ms = 25 % après t_LD,k+1, start_frame == liftoff_frame) :
      double_support_s reste présent -> support T1 = True et support T2 = True.
    """
    iv = _make_unreadable_interval_s(gap_s[0], gap_s[1], fps=240.0)
    result = _run_t07e_b_turns([iv], fps=240.0)
    turn1, turn2 = result.turns[0], result.turns[1]

    assert turn1.single_support_s is not None
    if expect_double_support:
        assert turn1.double_support_s == pytest.approx(0.50), f"borne {boundary}"
    else:
        assert turn1.double_support_s is None, f"borne {boundary}"

    assert turn1.support_low_confidence is True, f"borne {boundary}"
    assert turn1.delta_low_confidence is expected_delta_low, f"borne {boundary}"
    assert turn1.duration_low_confidence is False

    assert turn2.support_low_confidence is expected_turn2_support_low, f"borne {boundary}"
    assert turn2.delta_low_confidence is False
    assert turn2.duration_low_confidence is False


def test_t07e_b1_next_liftoff_gap_cancelling_double_support_only_flags_turn2() -> None:
    """B1 (garde-fou double appui) : une zone [1,525 ; 1,550 s] avant t_LD,k+1 annule
    turn1.double_support_s via has_intervening_foot_gap. Le tour 1 n'utilise plus t_LD,k+1
    et reste donc en confiance normale ; seul le tour 2 (dont c'est le lever) est signalé."""
    iv = _make_unreadable_interval_s(1.525, 1.550, fps=240.0)
    result = _run_t07e_b_turns([iv], fps=240.0)
    turn1, turn2 = result.turns[0], result.turns[1]

    assert turn1.double_support_s is None
    assert turn1.support_low_confidence is False
    assert turn1.delta_low_confidence is False
    assert turn1.duration_low_confidence is False

    assert turn2.support_low_confidence is True
    assert turn2.delta_low_confidence is False
    assert turn2.duration_low_confidence is False


def test_t07e_b2_unreadable_outside_boundary_windows_stays_reliable() -> None:
    """B2 (non-régression, vert attendu avant correctif) : une zone au milieu de l'appui
    simple [0,80 ; 1,00 s] et une zone côté intérieur [243/240 ; 248/240 s] (marge volontaire
    de 1,67 ms avant [t_PD - 15 ms = 1,035 s]) laissent les drapeaux R3 à False."""
    fps = 240.0
    intervals = [
        _make_unreadable_interval_s(0.800, 1.000, fps=fps),
        _make_unreadable_interval_s(243 / fps, 248 / fps, fps=fps),
    ]
    result = _run_t07e_b_turns(intervals, fps=fps)
    turn1 = result.turns[0]

    assert turn1.double_support_s == pytest.approx(0.50)
    assert turn1.support_low_confidence is False
    assert turn1.delta_low_confidence is False
    assert turn1.duration_low_confidence is False


def test_t07e_b3_two_subthreshold_intervals_whose_sum_exceeds_threshold() -> None:
    """B3 : deux zones disjointes de 8,33 ms (16,7 % chacune < 20 %) dans la fenêtre de t_PD.

    Vérifie d'abord la prémisse (chaque zone isolée laisse les drapeaux à False), puis
    l'additivité (les deux zones réunies = 16,67 ms = 33,3 % > 20 % lèvent support et delta)."""
    fps = 240.0
    iv_left = _make_unreadable_interval_s(250 / fps, 252 / fps, fps=fps)
    iv_right = _make_unreadable_interval_s(255 / fps, 257 / fps, fps=fps)

    res_left = _run_t07e_b_turns([iv_left], fps=fps)
    assert res_left.turns[0].double_support_s == pytest.approx(0.50)
    assert res_left.turns[0].support_low_confidence is False
    assert res_left.turns[0].delta_low_confidence is False
    assert res_left.turns[0].duration_low_confidence is False

    res_right = _run_t07e_b_turns([iv_right], fps=fps)
    assert res_right.turns[0].double_support_s is None
    assert res_right.turns[0].support_low_confidence is False
    assert res_right.turns[0].delta_low_confidence is False
    assert res_right.turns[0].duration_low_confidence is False

    res_both = _run_t07e_b_turns([iv_left, iv_right], fps=fps)
    turn1 = res_both.turns[0]
    assert turn1.double_support_s is None
    assert turn1.support_low_confidence is True
    assert turn1.delta_low_confidence is True
    assert turn1.duration_low_confidence is False


def test_t07e_b4_exact_threshold_80_percent_reliable_is_false_and_above_is_true() -> None:
    """B4 : à 200 i/s (dt = 5 ms), exactement 10 ms illisibles sur 50 ms (80 % fiables)
    donne False ; 15 ms (70 % fiables) donne True, sans annuler double_support_s."""
    fps = 200.0
    at_threshold = _make_unreadable_interval_s(1.040, 1.050, fps=fps)
    res_exact = _run_t07e_b_turns([at_threshold], fps=fps)
    assert res_exact.turns[0].double_support_s == pytest.approx(0.50)
    assert res_exact.turns[0].support_low_confidence is False
    assert res_exact.turns[0].delta_low_confidence is False
    assert res_exact.turns[0].duration_low_confidence is False

    above_threshold = _make_unreadable_interval_s(1.035, 1.050, fps=fps)
    res_above = _run_t07e_b_turns([above_threshold], fps=fps)
    assert res_above.turns[0].double_support_s == pytest.approx(0.50)
    assert res_above.turns[0].support_low_confidence is True
    assert res_above.turns[0].delta_low_confidence is True
    assert res_above.turns[0].duration_low_confidence is False


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_t07e_b5_cadence_invariance_120_vs_240_same_physical_intervals(fps: float) -> None:
    """B5 (R8) : mêmes intervalles physiques en secondes (25 ms dans la fenêtre de pose,
    puis 200 ms à l'intérieur hors fenêtre) donnent les mêmes drapeaux à 120 et 240 i/s."""
    in_window = _make_unreadable_interval_s(1.050, 1.075, fps=fps)
    res_in = _run_t07e_b_turns([in_window], fps=fps)
    assert res_in.turns[0].double_support_s is None
    assert res_in.turns[0].support_low_confidence is True
    assert res_in.turns[0].delta_low_confidence is True
    assert res_in.turns[0].duration_low_confidence is False

    out_window = _make_unreadable_interval_s(0.800, 1.000, fps=fps)
    res_out = _run_t07e_b_turns([out_window], fps=fps)
    assert res_out.turns[0].double_support_s == pytest.approx(0.50)
    assert res_out.turns[0].support_low_confidence is False
    assert res_out.turns[0].delta_low_confidence is False
    assert res_out.turns[0].duration_low_confidence is False


def test_t07e_b6_asymmetry_and_outer_lookahead_band() -> None:
    """Prouve l'asymétrie et l'inclusion du lookahead (+20..+35 ms côté extérieur) à 200 i/s.

    - Lever (0,750 s, fenêtre [0,715 ; 0,765]) : [0,715 ; 0,730] (15 ms au-delà du lookahead)
      lève support_low_confidence ; [0,765 ; 0,780] (côté intérieur) laisse False.
    - Pose (1,050 s, fenêtre [1,035 ; 1,085]) : [1,070 ; 1,085] (15 ms au-delà du lookahead)
      lève support_low_confidence et delta_low_confidence ; [1,020 ; 1,035] laisse False.
    """
    fps = 200.0

    # Lever : bande extérieure [-35 ; -20 ms] -> True ; côté intérieur [+15 ; +30 ms] -> False
    res_ld_outer = _run_t07e_b_turns([_make_unreadable_interval_s(0.715, 0.730, fps=fps)], fps=fps)
    assert res_ld_outer.turns[0].double_support_s == pytest.approx(0.50)
    assert res_ld_outer.turns[0].support_low_confidence is True
    assert res_ld_outer.turns[0].delta_low_confidence is False
    assert res_ld_outer.turns[0].duration_low_confidence is False

    res_ld_inner = _run_t07e_b_turns([_make_unreadable_interval_s(0.765, 0.780, fps=fps)], fps=fps)
    assert res_ld_inner.turns[0].double_support_s == pytest.approx(0.50)
    assert res_ld_inner.turns[0].support_low_confidence is False
    assert res_ld_inner.turns[0].delta_low_confidence is False
    assert res_ld_inner.turns[0].duration_low_confidence is False

    # Pose : bande extérieure [+20 ; +35 ms] -> True ; côté intérieur [-30 ; -15 ms] -> False
    res_pd_outer = _run_t07e_b_turns([_make_unreadable_interval_s(1.070, 1.085, fps=fps)], fps=fps)
    assert res_pd_outer.turns[0].double_support_s is None
    assert res_pd_outer.turns[0].support_low_confidence is True
    assert res_pd_outer.turns[0].delta_low_confidence is True
    assert res_pd_outer.turns[0].duration_low_confidence is False

    res_pd_inner = _run_t07e_b_turns([_make_unreadable_interval_s(1.020, 1.035, fps=fps)], fps=fps)
    assert res_pd_inner.turns[0].double_support_s == pytest.approx(0.50)
    assert res_pd_inner.turns[0].support_low_confidence is False
    assert res_pd_inner.turns[0].delta_low_confidence is False
    assert res_pd_inner.turns[0].duration_low_confidence is False


def test_t07e_b7_window_clipped_to_video_bounds() -> None:
    """Fenêtre tronquée à [timestamps[0], timestamps[-1]] près du bord de vidéo (200 i/s).

    Pose à 1,050 s sur une vidéo se terminant à 1,055 s -> fenêtre tronquée [1,035 ; 1,055]
    (20 ms au lieu de 50 ms) :
    - sans zone illisible : 0 % -> False (le hors-vidéo ne compte pas comme illisible) ;
    - avec 5 ms illisibles [1,040 ; 1,045] : 5/20 = 25 % > 20 % -> True (serait 10 % non tronqué).
    """
    fps = 200.0
    n_frames = 212  # timestamps[-1] = 211 / 200 = 1,055 s
    positions, timestamps, interpolated = _make_standing_sequence(n_frames, fps=fps)
    low_points = [_make_low_point(100, fps), _make_low_point(211, fps)]
    phases = [_make_support_phase(150, 210, 180, fps)]

    res_clean = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert res_clean.turns[0].support_low_confidence is False
    assert res_clean.turns[0].delta_low_confidence is False
    assert res_clean.turns[0].duration_low_confidence is False

    iv = _make_unreadable_interval_s(1.040, 1.045, fps=fps)
    res_gap = detect_turns(
        SupportDetectionResult(phases=phases, unreadable_intervals=[iv]),
        LowPointDetectionResult(low_points=low_points, unreadable_intervals=[]),
        positions,
        timestamps,
        interpolated,
    )
    assert res_gap.turns[0].support_low_confidence is True
    assert res_gap.turns[0].delta_low_confidence is True
    assert res_gap.turns[0].duration_low_confidence is False


# --- T07e (partie A réduite) : invariance de cadence sur appui traversé par une zone illisible ---


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_t07e_a1_mid_support_toe_gap_with_visible_heel_fuses_consistently(fps: float) -> None:
    """A1 : avec talon droit visible et élevé pendant un trou de pointe de 0,15 s au milieu
    d'un appui de 0,35 s, T07a fusionne en une seule phase et l'écart entre 240 et 120 i/s
    reste borné par un pas de la cadence la plus basse (1/120 s)."""
    image_size = (432, 320)
    n_frames = round(1.20 * fps)
    positions, timestamps, interpolated = _make_standing_sequence(
        n_frames, fps=fps, image_size=image_size
    )
    _add_lift_bump(
        positions, round(0.40 * fps), round(0.75 * fps), height_px=25.0, image_height=image_size[1]
    )

    gap_mask = (timestamps > 0.50) & (timestamps < 0.65)
    positions[gap_mask, RIGHT_FOOT_INDEX] = np.nan

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 1
    phase = result.phases[0]
    assert phase.liftoff_frame is not None
    assert phase.touchdown_frame is not None
    assert phase.lifted_label == "right"
    assert abs(timestamps[phase.liftoff_frame] - 0.40) <= 1.0 / 120.0 + 1e-9
    assert abs(timestamps[phase.touchdown_frame] - 0.75) <= 1.0 / 120.0 + 1e-9


def test_t07e_a1_direct_cadence_invariance_between_120_and_240_fps() -> None:
    """B1 / R8 : compare directement les instants détectés à 240 i/s et à 120 i/s sur la même
    chronologie en secondes (écart <= 1/120 s)."""
    image_size = (432, 320)
    phases_by_fps: dict[float, list[SingleSupportPhase]] = {}
    ts_by_fps: dict[float, NDArray[np.float64]] = {}

    for fps in (240.0, 120.0):
        n_frames = round(1.20 * fps)
        positions, timestamps, interpolated = _make_standing_sequence(
            n_frames, fps=fps, image_size=image_size
        )
        _add_lift_bump(
            positions,
            round(0.40 * fps),
            round(0.75 * fps),
            height_px=25.0,
            image_height=image_size[1],
        )
        gap_mask = (timestamps > 0.50) & (timestamps < 0.65)
        positions[gap_mask, RIGHT_FOOT_INDEX] = np.nan

        res = detect_single_support_phases(positions, timestamps, interpolated, image_size)
        assert len(res.phases) == 1
        phases_by_fps[fps] = res.phases
        ts_by_fps[fps] = timestamps

    p240 = phases_by_fps[240.0][0]
    p120 = phases_by_fps[120.0][0]
    assert p240.liftoff_frame is not None and p120.liftoff_frame is not None
    assert p240.touchdown_frame is not None and p120.touchdown_frame is not None

    t_lift_240 = float(ts_by_fps[240.0][p240.liftoff_frame])
    t_lift_120 = float(ts_by_fps[120.0][p120.liftoff_frame])
    t_down_240 = float(ts_by_fps[240.0][p240.touchdown_frame])
    t_down_120 = float(ts_by_fps[120.0][p120.touchdown_frame])

    assert abs(t_lift_240 - t_lift_120) <= 1.0 / 120.0 + 1e-9
    assert abs(t_down_240 - t_down_120) <= 1.0 / 120.0 + 1e-9


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_t07e_a2_split_support_fragments_rejoin_in_detect_turns(fps: float) -> None:
    """A2 : vérifie le recollement dans `detect_turns` de deux fragments `(lever, None)` +
    `(None, pose)` produits par T07a lorsque le talon est manquant sur la zone."""
    image_size = (432, 320)
    n_frames = round(1.80 * fps)
    positions, timestamps, interpolated = _make_standing_sequence(
        n_frames, fps=fps, image_size=image_size
    )
    _add_lift_bump(
        positions, round(0.55 * fps), round(0.90 * fps), height_px=25.0, image_height=image_size[1]
    )

    gap_mask = (timestamps > 0.67) & (timestamps < 0.79)
    positions[gap_mask, RIGHT_FOOT_INDEX] = np.nan
    positions[gap_mask, RIGHT_HEEL] = np.nan

    supports = detect_single_support_phases(positions, timestamps, interpolated, image_size)
    assert len(supports.phases) == 2
    assert supports.phases[0].liftoff_frame is not None
    assert supports.phases[0].touchdown_frame is None
    assert supports.phases[1].liftoff_frame is None
    assert supports.phases[1].touchdown_frame is not None

    low_points = LowPointDetectionResult(
        low_points=[
            _make_low_point(round(0.30 * fps), fps),
            _make_low_point(round(1.15 * fps), fps),
        ],
        unreadable_intervals=[],
    )
    turns = detect_turns(supports, low_points, positions, timestamps, interpolated)

    assert len(turns.turns) == 1
    turn = turns.turns[0]
    assert turn.support_phase is not None
    assert turn.support_phase.liftoff_frame == supports.phases[0].liftoff_frame
    assert turn.support_phase.touchdown_frame == supports.phases[1].touchdown_frame
    assert turn.single_support_s == pytest.approx(0.35, abs=1.0 / 120.0 + 1e-9)
    assert turn.support_low_confidence is True


def test_t07e_a2_t06_gap_threshold_boundary_240_vs_120_fps() -> None:
    """A2 (frontière T06) : un trou de talon de 0,1000 s (24/240) est interpolé par T06 à 240 i/s,
    tandis qu'un trou de ~0,1083 s (13/120 > 0,10 s) reste NaN et scinde l'appui à 120 i/s."""
    from hammer.pipeline.interpolation import interpolate_short_gaps

    image_size = (432, 320)

    # 240 i/s : 24 pas = 0,1000 s -> interpolé par T06 -> une seule phase
    n240 = round(1.50 * 240.0)
    pos240, ts240, interp240 = _make_standing_sequence(n240, fps=240.0, image_size=image_size)
    _add_lift_bump(pos240, round(0.40 * 240.0), round(0.75 * 240.0), 25.0, image_height=320)
    s240 = round(0.50 * 240.0)
    e240 = s240 + 24
    assert ts240[e240] - ts240[s240] == pytest.approx(0.10, abs=1e-9)
    pos240[s240 + 1 : e240, [RIGHT_HEEL, RIGHT_FOOT_INDEX]] = np.nan
    filled240, mask240 = interpolate_short_gaps(pos240, ts240)
    res240 = detect_single_support_phases(filled240, ts240, mask240, image_size)
    assert len(res240.phases) == 1

    # 120 i/s : 13 pas = 0,1083 s > 0,10 s -> non interpolé -> deux fragments ouverts
    n120 = round(1.50 * 120.0)
    pos120, ts120, interp120 = _make_standing_sequence(n120, fps=120.0, image_size=image_size)
    _add_lift_bump(pos120, round(0.40 * 120.0), round(0.75 * 120.0), 25.0, image_height=320)
    s120 = round(0.50 * 120.0)
    e120 = s120 + 13
    assert ts120[e120] - ts120[s120] > 0.10
    pos120[s120 + 1 : e120, [RIGHT_HEEL, RIGHT_FOOT_INDEX]] = np.nan
    filled120, mask120 = interpolate_short_gaps(pos120, ts120)
    res120 = detect_single_support_phases(filled120, ts120, mask120, image_size)
    assert len(res120.phases) == 2


@pytest.mark.parametrize("fps", [120.0, 240.0])
def test_t07e_a3_touchdown_inside_unreadable_gap_does_not_fuse_phases(fps: float) -> None:
    """A3 (garde-fou) : pointe illisible sur ]0,50 ; 0,70 s[, talon lisible qui prouve le pied
    levé au bord du trou puis se repose au sol sur [0,55 ; 0,65 s] (pose de 0,10 s) avant de
    remonter. Seule `_heel_proves_continuity` refuse la fusion : la pointe n'a aucune image
    lisible dans l'écart et le talon donne une preuve positive. Mutation vérifiée à la main
    (2026-12-15) : garde forcée à True → une seule phase fusionnée, ce test échoue."""
    image_size = (432, 320)
    n_frames = round(1.30 * fps)
    positions, timestamps, interpolated = _make_standing_sequence(
        n_frames, fps=fps, image_size=image_size
    )
    lift_s = 0.25
    down_s = 0.95
    _add_lift_bump(
        positions,
        round(lift_s * fps),
        round(down_s * fps),
        height_px=35.0,
        image_height=image_size[1],
    )
    toe_gap = (timestamps > 0.50) & (timestamps < 0.70)
    positions[toe_gap, RIGHT_FOOT_INDEX] = np.nan
    heel_down = (timestamps >= 0.55) & (timestamps <= 0.65)
    positions[heel_down, RIGHT_HEEL, 1] = 300.0 / image_size[1]  # talon au sol

    result = detect_single_support_phases(positions, timestamps, interpolated, image_size)

    assert len(result.phases) == 2
    first, second = result.phases
    assert first.liftoff_frame is not None and first.touchdown_frame is None
    assert second.liftoff_frame is None and second.touchdown_frame is not None
    assert abs(timestamps[first.liftoff_frame] - lift_s) <= 1.0 / 120.0 + 1e-9
    assert abs(timestamps[second.touchdown_frame] - down_s) <= 1.0 / 120.0 + 1e-9


# --- T07h : ancrage absolu H1 (pied levé contre latéralité déclarée) ------------------------


def _t07h_turn(index: int, lifted: Literal["left", "right"] | None) -> TurnMetrics:
    """Tour synthétique : appui levé du côté `lifted`, ou tour vide si `None`."""
    support = None
    if lifted is not None:
        base = _make_support_phase(100 * index, 100 * index + 80, 100 * index + 40)
        support = SingleSupportPhase(
            liftoff_frame=base.liftoff_frame,
            touchdown_frame=base.touchdown_frame,
            liftoff_time_s=base.liftoff_time_s,
            touchdown_time_s=base.touchdown_time_s,
            duration_s=base.duration_s,
            peak_frame=base.peak_frame,
            peak_time_s=base.peak_time_s,
            lifted_label=lifted,
            label_consistent=True,
            has_interpolated_boundary=False,
        )
    return TurnMetrics(
        turn_index=index,
        start_low_point=None,
        end_low_point=None,
        support_phase=support,
        duration_s=None,
        single_support_s=None,
        double_support_s=None,
        delta_s=None,
        phi_ratio=None,
        duration_low_confidence=False,
        support_low_confidence=lifted is None,
        delta_low_confidence=False,
        has_interpolated_event=False,
    )


def test_t07h_nominal_right_handed_turns_raise_no_flag() -> None:
    turns = [_t07h_turn(k, "right") for k in (1, 2, 3)]

    check = check_handedness_anchoring(turns, "right")

    assert check.expected_label == "right"
    assert check.mismatched_turns == []
    assert not check.global_inversion


def test_t07h_one_inverted_turn_is_flagged_without_global_inversion() -> None:
    turns = [_t07h_turn(1, "right"), _t07h_turn(2, "left"), _t07h_turn(3, "right")]

    check = check_handedness_anchoring(turns, "right")

    assert check.mismatched_turns == [2]
    assert not check.global_inversion


def test_t07h_all_inverted_turns_mean_global_inversion() -> None:
    """Échange miroir global laissé par T05 : tous les appuis sont « left » chez un droitier."""
    turns = [_t07h_turn(k, "left") for k in (1, 2, 3)]

    check = check_handedness_anchoring(turns, "right")

    assert check.mismatched_turns == [1, 2, 3]
    assert check.global_inversion


def test_t07h_half_inverted_is_not_global_inversion() -> None:
    """Seuil strict : il faut plus de la moitié des tours avec appui en désaccord."""
    turns = [_t07h_turn(1, "right"), _t07h_turn(2, "left")]

    check = check_handedness_anchoring(turns, "right")

    assert check.mismatched_turns == [2]
    assert not check.global_inversion


def test_t07h_left_handed_thrower_with_left_supports_raises_no_flag() -> None:
    turns = [_t07h_turn(k, "left") for k in (1, 2, 3)]

    check = check_handedness_anchoring(turns, "left")

    assert check.expected_label == "left"
    assert check.mismatched_turns == []
    assert not check.global_inversion


def test_t07h_empty_turns_are_ignored() -> None:
    """Un tour vide (appui raté, T07d) n'a pas de pied levé : ni accord ni désaccord."""
    turns = [_t07h_turn(1, "right"), _t07h_turn(2, None), _t07h_turn(3, "left")]

    check = check_handedness_anchoring(turns, "right")

    assert check.mismatched_turns == [3]
    assert not check.global_inversion


def test_t07h_no_turns_raise_no_flag() -> None:
    check = check_handedness_anchoring([], "right")

    assert check.mismatched_turns == []
    assert not check.global_inversion


def test_t07h_check_does_not_modify_turns() -> None:
    turns = [_t07h_turn(k, "left") for k in (1, 2)]
    before = list(turns)

    check_handedness_anchoring(turns, "right")

    assert turns == before


# --- T07g : hauteur du pied droit exposée pour series.json ------------------------------------


def test_right_foot_height_is_zero_standing_and_positive_when_right_foot_lifted() -> None:
    """`right_foot_height_tibia` = signal d'appui de T07a : 0 debout, > 0 pied droit levé
    (en longueurs de tibia), NaN là où un point du pied manque."""
    image_size = (432, 320)
    positions, _, _ = _make_standing_sequence(400, fps=240.0, image_size=image_size, tibia_px=50.0)
    _add_lift_bump(positions, 160, 240, height_px=25.0, image_height=image_size[1])
    positions[300, 30] = np.nan  # talon droit manquant

    height = right_foot_height_tibia(positions, image_size)

    assert height.shape == (400,)
    assert height[50] == pytest.approx(0.0, abs=1e-9)
    assert height[200] == pytest.approx(0.5, abs=0.05)
    assert np.isnan(height[300])


@pytest.mark.parametrize("image_size", [(0, 320), (432, 0), (432, -320)])
def test_right_foot_height_rejects_invalid_image_size(image_size: tuple[int, int]) -> None:
    """Relecture T07g (L-3) : fonction publique, mêmes validations que T07a sur `image_size`."""
    positions, _, _ = _make_standing_sequence(10)

    with pytest.raises(ValueError, match="image_size"):
        right_foot_height_tibia(positions, image_size)
