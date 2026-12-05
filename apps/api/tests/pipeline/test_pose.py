from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from hammer.pipeline.cleaning import mark_missing
from hammer.pipeline.pose import PoseSequence, create_detector, estimate_pose
from hammer.video import VideoError


@dataclass(frozen=True)
class _FakeLandmark:
    x: float
    y: float
    z: float
    visibility: float


@dataclass(frozen=True)
class _FakePoseResult:
    pose_world_landmarks: list[list[_FakeLandmark]]
    pose_landmarks: list[list[_FakeLandmark]]


class _FakeEmptyDetector:
    """Faux détecteur qui ne détecte personne et enregistre les timestamp_ms reçus."""

    def __init__(self) -> None:
        self.timestamps_ms: list[int] = []

    def detect_for_video(self, image: object, timestamp_ms: int) -> _FakePoseResult:
        del image
        self.timestamps_ms.append(timestamp_ms)
        return _FakePoseResult(pose_world_landmarks=[], pose_landmarks=[])


class _FakeAlternatingDetector:
    """Détecte une pose sur les images paires et personne sur les images impaires."""

    def __init__(self) -> None:
        self._call_count = 0

    def detect_for_video(self, image: object, timestamp_ms: int) -> _FakePoseResult:
        del image, timestamp_ms
        frame_idx = self._call_count
        self._call_count += 1

        if frame_idx % 2 == 1:
            return _FakePoseResult(pose_world_landmarks=[], pose_landmarks=[])

        world_person_0 = [
            _FakeLandmark(
                x=float(j),
                y=float(j) + 0.1,
                z=float(j) + 0.2,
                visibility=0.6 + j * 0.01,
            )
            for j in range(33)
        ]
        # Visibilité volontairement différente (0.1) pour prouver qu'on lit pose_world_landmarks
        image_person_0 = [
            _FakeLandmark(x=100.0 + j, y=200.0 + j, z=300.0 + j, visibility=0.1) for j in range(33)
        ]
        # Seconde personne factice pour vérifier que seule la personne [0] est conservée
        dummy_person_1 = [_FakeLandmark(x=-999.0, y=-999.0, z=-999.0, visibility=0.1)] * 33

        return _FakePoseResult(
            pose_world_landmarks=[world_person_0, dummy_person_1],
            pose_landmarks=[image_person_0, dummy_person_1],
        )


def test_estimate_pose_empty_video_respects_r8_and_cleaning_contract(
    synthetic_video: Path,
) -> None:
    # synthetic_video est encodée à 30 i/s (30 images) ; on déclare 240 i/s pour prouver R8
    capture_fps = 240.0
    n_frames = 30
    detector = _FakeEmptyDetector()

    result = estimate_pose(synthetic_video, capture_fps, detector)
    assert isinstance(result, PoseSequence)

    assert result.world_positions.shape == (n_frames, 33, 3)
    assert result.image_positions.shape == (n_frames, 33, 3)
    assert result.visibilities.shape == (n_frames, 33)
    assert result.timestamps.shape == (n_frames,)

    assert np.all(np.isnan(result.world_positions))
    assert np.all(np.isnan(result.image_positions))
    assert np.all(np.isnan(result.visibilities))

    expected_timestamps = np.arange(n_frames, dtype=np.float64) / capture_fps
    assert result.timestamps == pytest.approx(expected_timestamps)

    # Valeurs calculées à la main pour 240 i/s (indépendantes de la formule de pose.py)
    assert len(detector.timestamps_ms) == n_frames
    assert detector.timestamps_ms[:7] == [0, 4, 8, 12, 16, 20, 25]
    assert detector.timestamps_ms[-1] == 120

    # Compatibilité directe avec mark_missing
    cleaned = mark_missing(result.world_positions, result.visibilities, result.timestamps)
    assert cleaned.shape == (n_frames, 33, 3)
    assert np.all(np.isnan(cleaned))


def test_estimate_pose_copies_landmarks_and_handles_alternating_detections(
    synthetic_video: Path,
) -> None:
    detector = _FakeAlternatingDetector()
    result = estimate_pose(synthetic_video, capture_fps=240.0, detector=detector)

    # Images impaires -> NaN partout
    assert np.all(np.isnan(result.world_positions[1::2]))
    assert np.all(np.isnan(result.image_positions[1::2]))
    assert np.all(np.isnan(result.visibilities[1::2]))

    # Images paires -> personne [0], bon indice j, pas d'inversion world/image, bonne visibility
    indices = np.arange(33, dtype=np.float64)
    for i in range(0, 30, 2):
        assert result.world_positions[i, :, 0] == pytest.approx(indices)
        assert result.world_positions[i, :, 1] == pytest.approx(indices + 0.1)
        assert result.world_positions[i, :, 2] == pytest.approx(indices + 0.2)

        assert result.image_positions[i, :, 0] == pytest.approx(100.0 + indices)
        assert result.image_positions[i, :, 1] == pytest.approx(200.0 + indices)
        assert result.image_positions[i, :, 2] == pytest.approx(300.0 + indices)

        assert result.visibilities[i] == pytest.approx(0.6 + indices * 0.01)


def test_estimate_pose_raises_video_error_on_unreadable_file(tmp_path: Path) -> None:
    bad_video = tmp_path / "corrupted.mp4"
    bad_video.write_bytes(b"not a video")

    with pytest.raises(VideoError):
        estimate_pose(bad_video, capture_fps=240.0, detector=_FakeEmptyDetector())


@pytest.mark.parametrize(
    "invalid_fps",
    [0.0, -30.0, 1000.1, float("nan"), float("inf")],
)
def test_estimate_pose_rejects_invalid_capture_fps(
    synthetic_video: Path,
    invalid_fps: float,
) -> None:
    with pytest.raises(ValueError, match="capture_fps"):
        estimate_pose(synthetic_video, capture_fps=invalid_fps, detector=_FakeEmptyDetector())


def test_create_detector_raises_if_model_missing(tmp_path: Path) -> None:
    missing_model = tmp_path / "absent.task"
    with pytest.raises(FileNotFoundError):
        create_detector(missing_model)
