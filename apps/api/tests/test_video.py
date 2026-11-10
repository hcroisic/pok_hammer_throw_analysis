import math
from pathlib import Path

import cv2
import pytest

import hammer.video
from hammer.video import VideoError, read_video_info


def test_read_video_info_lit_images_et_cadence_quand_video_synthetique(
    synthetic_video: Path,
) -> None:
    info = read_video_info(synthetic_video)

    assert info.frames == 30
    assert info.file_fps == pytest.approx(30.0)
    assert info.file_duration_s == pytest.approx(30 / 30.0)
    assert info.capture_fps is None
    assert info.real_duration_s is None


def test_read_video_info_utilise_cadence_capture_quand_ralenti_declare(
    synthetic_video: Path,
) -> None:
    info = read_video_info(synthetic_video, capture_fps=240.0)

    # R8 : 30 images capturées à 240 i/s durent 30/240 = 0,125 s, pas 1 s.
    assert info.real_duration_s == pytest.approx(30 / 240.0)
    assert info.file_duration_s == pytest.approx(1.0)


def test_read_video_info_leve_video_error_quand_fichier_absent(tmp_path: Path) -> None:
    with pytest.raises(VideoError, match="introuvable"):
        read_video_info(tmp_path / "absent.mp4")


def test_read_video_info_leve_video_error_quand_fichier_non_video(tmp_path: Path) -> None:
    path = tmp_path / "pas_une_video.mp4"
    path.write_text("ceci n'est pas une vidéo")

    with pytest.raises(VideoError):
        read_video_info(path)


@pytest.mark.parametrize("capture_fps", [0.0, -30.0, math.nan, math.inf])
def test_read_video_info_refuse_cadence_capture_quand_non_positive(
    synthetic_video: Path, capture_fps: float
) -> None:
    with pytest.raises(ValueError):
        read_video_info(synthetic_video, capture_fps=capture_fps)


class FakeCapture:
    """Remplace cv2.VideoCapture : renvoie des métadonnées choisies par le test."""

    def __init__(self, frames: float, fps: float) -> None:
        self._props = {cv2.CAP_PROP_FRAME_COUNT: frames, cv2.CAP_PROP_FPS: fps}

    def isOpened(self) -> bool:  # noqa: N802 (API de cv2)
        return True

    def get(self, prop: int) -> float:
        return self._props[prop]

    def release(self) -> None:
        pass


def fake_video(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, frames: float, fps: float
) -> Path:
    monkeypatch.setattr(hammer.video.cv2, "VideoCapture", lambda _: FakeCapture(frames, fps))
    path = tmp_path / "fausse.mp4"
    path.write_bytes(b"")
    return path


def test_read_video_info_donne_duree_fichier_nan_quand_cadence_fichier_nulle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = fake_video(monkeypatch, tmp_path, frames=30.0, fps=0.0)

    info = read_video_info(path, capture_fps=240.0)

    assert math.isnan(info.file_duration_s)
    assert info.real_duration_s == pytest.approx(30 / 240.0)


@pytest.mark.parametrize("frames", [0.0, -1.0, math.nan, math.inf])
def test_read_video_info_leve_video_error_quand_nombre_images_invalide(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, frames: float
) -> None:
    path = fake_video(monkeypatch, tmp_path, frames=frames, fps=30.0)

    with pytest.raises(VideoError, match="aucune image"):
        read_video_info(path)
