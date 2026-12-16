"""T12 — Vidéo synthétique des tests du front : ce que Playwright suppose d'elle.

Elle remplace toute vraie vidéo dans `make e2e` et `make screenshots` (vie privée) : chaque
image porte son numéro en code-barres, que les tests relisent sur une capture du lecteur.
"""

from pathlib import Path

import cv2
import pytest
from synthetic_video import BARCODE_BITS, read_frame_number, write_synthetic_video


def _landmarks(frames: int) -> dict[str, object]:
    """Un bonhomme immobile de 33 points ; le poignet gauche (15) manque sur l'image 2."""
    points = []
    for i in range(frames):
        frame: list[list[float] | None] = [[0.5, 0.2 + 0.02 * k] for k in range(33)]
        if i == 2:
            frame[15] = None
        points.append(frame)
    return {"captureFps": 240.0, "imageSize": [1920, 1080], "points": points}


def test_every_frame_carries_its_number(tmp_path: Path) -> None:
    video = write_synthetic_video(_landmarks(12), tmp_path / "s.webm", fps=29.947)

    capture = cv2.VideoCapture(str(video))
    numbers = []
    while True:
        ok, image = capture.read()
        if not ok:
            break
        numbers.append(read_frame_number(image))
    capture.release()

    assert numbers == list(range(12))


def test_size_and_frame_rate(tmp_path: Path) -> None:
    video = write_synthetic_video(_landmarks(5), tmp_path / "s.webm", fps=29.947)

    capture = cv2.VideoCapture(str(video))
    width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
    height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
    fps = capture.get(cv2.CAP_PROP_FPS)
    capture.release()

    assert (width, height) == (480, 270)
    assert fps == pytest.approx(29.947, abs=0.05)


def test_too_many_frames_for_the_barcode_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="code-barres"):
        write_synthetic_video(_landmarks(2**BARCODE_BITS + 1), tmp_path / "s.webm", fps=30)
