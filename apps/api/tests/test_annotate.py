import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from hammer.__main__ import main
from hammer.annotate import (
    Event,
    events_to_json,
    find_anomalies,
    load_frames,
    navigate,
    pair_events,
)
from hammer.video import VideoError


def test_load_frames_lit_toutes_les_images_dans_l_ordre(synthetic_video: Path) -> None:
    frames = load_frames(synthetic_video)

    assert len(frames) == 30
    # Image i de la vidéo synthétique : gris uniforme i * 8 (JPEG : tolérance de compression).
    for i in (0, 1, 15, 29):
        image = cv2.imdecode(np.frombuffer(frames[i], dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None
        assert float(image.mean()) == pytest.approx(i * 8, abs=3)


def test_load_frames_leve_video_error_si_fichier_absent(tmp_path: Path) -> None:
    with pytest.raises(VideoError, match="introuvable"):
        load_frames(tmp_path / "absente.mp4")


@pytest.mark.parametrize(
    ("index", "key", "expected"),
    [
        (5, ord("d"), 6),
        (5, ord("a"), 4),
        (5, ord("w"), 15),
        (15, ord("s"), 5),
        (0, ord("a"), 0),
        (3, ord("s"), 0),
        (29, ord("d"), 29),
        (25, ord("w"), 29),
        (5, ord("z"), 5),
    ],
)
def test_navigate_reste_dans_la_video(index: int, key: int, expected: int) -> None:
    assert navigate(index, key, n_frames=30) == expected


def test_pair_events_apparie_pose_et_lever_suivant_dans_l_ordre_des_images() -> None:
    events = [
        Event("touchdown", 30),
        Event("takeoff", 5),  # la vidéo commence pied posé : lever sans pose avant
        Event("takeoff", 20),
        Event("touchdown", 10),
    ]

    assert pair_events(events) == [
        {"touchdown": None, "takeoff": 5},
        {"touchdown": 10, "takeoff": 20},
        {"touchdown": 30, "takeoff": None},  # la vidéo finit pied posé
    ]


def test_find_anomalies_vide_pour_une_alternance_correcte() -> None:
    events = [Event("takeoff", 5), Event("touchdown", 10), Event("takeoff", 20)]

    assert find_anomalies(events) == []


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        (
            [Event("touchdown", 10), Event("touchdown", 20), Event("takeoff", 30)],
            "deux poses de suite (images 10 et 20)",
        ),
        (
            [Event("takeoff", 10), Event("takeoff", 20)],
            "deux levers de suite (images 10 et 20)",
        ),
        ([Event("touchdown", 10), Event("touchdown", 10)], "doublon : pose notée deux fois"),
        (
            [Event("touchdown", 10), Event("takeoff", 10)],
            "pose et lever notés sur la même image 10",
        ),
    ],
)
def test_find_anomalies_signale_les_sequences_incoherentes(
    events: list[Event], expected: str
) -> None:
    warnings = find_anomalies(events)

    assert any(expected in warning for warning in warnings), warnings


def test_events_to_json_suit_le_format_de_la_verite_terrain() -> None:
    text = events_to_json("hindelang", 240.0, [Event("touchdown", 412), Event("takeoff", 498)])

    assert json.loads(text) == {
        "video": "hindelang",
        "source": "",
        "capture_fps": 240.0,
        "right_foot": [{"touchdown": 412, "takeoff": 498}],
        "hand_low_points": [],
    }


def test_events_to_json_liste_les_points_bas_tries_sans_doublon() -> None:
    events = [
        Event("low_point", 700),
        Event("takeoff", 498),
        Event("low_point", 508),
        Event("touchdown", 412),
        Event("low_point", 508),
    ]

    document = json.loads(events_to_json("reference-01", 240.0, events))

    assert document["hand_low_points"] == [508, 700]
    assert document["right_foot"] == [{"touchdown": 412, "takeoff": 498}]


def test_pair_events_ignore_les_points_bas() -> None:
    events = [Event("takeoff", 5), Event("low_point", 8), Event("touchdown", 10)]

    assert pair_events(events) == [
        {"touchdown": None, "takeoff": 5},
        {"touchdown": 10, "takeoff": None},
    ]


def test_find_anomalies_les_points_bas_ne_cassent_pas_l_alternance_des_appuis() -> None:
    events = [
        Event("low_point", 2),
        Event("takeoff", 5),
        Event("low_point", 7),
        Event("low_point", 9),
        Event("touchdown", 10),
    ]

    assert find_anomalies(events) == []


def test_find_anomalies_signale_un_point_bas_note_deux_fois() -> None:
    warnings = find_anomalies([Event("low_point", 12), Event("low_point", 12)])

    assert any("doublon : point bas noté deux fois" in warning for warning in warnings), warnings


def test_annotate_exige_capture_fps(synthetic_video: Path) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["annotate", str(synthetic_video)])
    assert exc_info.value.code == 2


def test_load_frames_leve_video_error_si_fichier_illisible(tmp_path: Path) -> None:
    path = tmp_path / "pas-une-video.mp4"
    path.write_bytes(b"ceci n'est pas une video")

    with pytest.raises(VideoError):
        load_frames(path)


def test_annotate_refuse_start_negatif(synthetic_video: Path) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["annotate", str(synthetic_video), "--capture-fps", "240", "--start", "-1"])
    assert exc_info.value.code == 2


def test_annotate_refuse_cadence_au_dela_du_maximum(
    synthetic_video: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["annotate", str(synthetic_video), "--capture-fps", "2400"])

    assert code == 1
    assert "faute de frappe" in capsys.readouterr().out


def test_annotate_retourne_1_quand_fichier_absent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["annotate", str(tmp_path / "absente.mp4"), "--capture-fps", "240"])

    assert code == 1
    assert "introuvable" in capsys.readouterr().out
