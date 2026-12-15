"""T07g — `hammer analyze` et `hammer.analysis` : orchestration et fichiers de sortie.

Aucune vraie vidéo : la pose est une `PoseSequence` synthétique injectée (`pose_loader`) ou un
cache `.npz` synthétique ; la vidéo est celle de `conftest.synthetic_video` (métadonnées seules).
Scénario à réponse connue (temps en secondes, R8) : 3 tours de 0,80 s, points bas des mains en
0,4167 / 1,2167 / 2,0167 / 2,8167 s, levers du pied droit 0,25 s après chaque point bas
d'ouverture, appuis de 0,333 s ; poignets sur un cercle de 0,50 m à 1,25 tr/s dans le plan
horizontal (vitesse attendue 2π·0,5·1,25 ≈ 3,93 m/s).
"""

import builtins
import json
import math
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
import pytest
from synthetic_pose import (
    IMAGE_SIZE,
    LOW_POINTS_S,
    N_LANDMARKS,
    RADIUS_M,
    TURNS_PER_S,
)
from synthetic_pose import loader as _loader
from synthetic_pose import synthetic_pose as _synthetic_pose

from hammer.__main__ import main
from hammer.analysis import (
    AnalysisError,
    analyze_pose,
    build_series,
    build_summary,
    load_pose,
    run_analysis,
    uuid7,
)
from hammer.pipeline.pose import PoseSequence


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


# --- identifiant -------------------------------------------------------------------------------


def test_uuid7_has_version_7_variant_and_time_prefix() -> None:
    value = uuid7(now_ms=0x0123456789AB)

    assert value.version == 7
    assert value.variant == "specified in RFC 4122"
    assert value.int >> 80 == 0x0123456789AB
    assert uuid7(now_ms=1) != uuid7(now_ms=1)  # partie aléatoire


def test_uuid7_sorts_by_time() -> None:
    assert str(uuid7(now_ms=1_000)) < str(uuid7(now_ms=2_000))


# --- chaîne d'analyse --------------------------------------------------------------------------


@pytest.mark.parametrize("fps", [240.0, 120.0])
def test_analyze_pose_finds_three_known_turns_at_both_cadences(fps: float) -> None:
    """3 tours de 0,80 s ; Δ = point bas de clôture − pose = 0,2167 s ; vitesse ≈ 3,93 m/s ;
    rayon des bras 0,50 m sans perte. Mêmes valeurs à 120 et 240 i/s (R8)."""
    result = analyze_pose(_synthetic_pose(fps), fps, IMAGE_SIZE)
    summary = build_summary(result, "id", None)
    kpis = summary["kpis"]

    assert kpis["turns"] == 3
    assert kpis["turnDurationsS"] == pytest.approx([0.8] * 3, abs=2.0 / fps)
    assert kpis["rightFootLeadMs"] == pytest.approx([216.7] * 3, abs=1000.0 / fps + 0.1)
    expected_v = 2.0 * math.pi * RADIUS_M * TURNS_PER_S
    assert kpis["handsSpeedMaxMps"] == pytest.approx([expected_v] * 3, rel=0.02)
    assert kpis["radiusMeanM"] == pytest.approx([RADIUS_M] * 3, abs=0.005)
    assert kpis["radiusLossMaxCm"] == pytest.approx([0.0] * 3, abs=0.2)
    assert summary["quality"]["anchoring"]["mismatchedTurns"] == []


def test_summary_units_follow_api_contract() -> None:
    """Q2 : unités du contrat §7.2 à la frontière JSON (s, ms, m/s, m, cm)."""
    result = analyze_pose(_synthetic_pose(240.0), 240.0, IMAGE_SIZE)
    summary = build_summary(result, "abc", None)

    assert set(summary) >= {"id", "status", "video", "kpis", "quality", "error", "turns"}
    assert summary["status"] == "done"
    assert set(summary["kpis"]) >= {
        "turns",
        "turnDurationsS",
        "rightFootLeadMs",
        "doubleSupportS",
        "handsSpeedMaxMps",
        "radiusLossMaxCm",
    }
    first = summary["turns"][0]
    assert first["rightFootLeadMs"] == pytest.approx(
        1000.0 * first["endLowPointS"] - 1000.0 * first["touchdownS"], abs=0.2
    )
    assert summary["video"]["captureFps"] == 240.0
    assert summary["quality"]["timingPrecisionMs"] == pytest.approx(4.17, abs=0.01)


def test_r9_imprecise_below_120_fps() -> None:
    at_60 = build_summary(analyze_pose(_synthetic_pose(60.0), 60.0, IMAGE_SIZE), "a", None)
    at_120 = build_summary(analyze_pose(_synthetic_pose(120.0), 120.0, IMAGE_SIZE), "b", None)

    assert at_60["quality"]["imprecise"] is True
    assert at_120["quality"]["imprecise"] is False


def test_r3_low_confidence_propagates_to_turn_and_quality() -> None:
    """CA5 : poignet gauche masqué 0,34 s pendant le tour 2 → vitesse et rayon à faible
    confiance sur ce tour, confiance globale « low »."""
    pose = _synthetic_pose(240.0, wrist_gap_s=(1.30, 1.64))
    summary = build_summary(analyze_pose(pose, 240.0, IMAGE_SIZE), "x", None)

    second = summary["turns"][1]
    assert second["lowConfidence"] is True
    assert second["flags"]["radius"] is True
    assert summary["quality"]["confidence"] == "low"


def test_r1_interpolated_wrist_frames_are_marked_in_series() -> None:
    """CA4 : un trou de 6 images (< 100 ms) sur le poignet est interpolé et marqué, sur la
    courbe de vitesse comme sur celle du rayon ; la hauteur du pied n'est pas touchée."""
    fps = 120.0
    pose = _synthetic_pose(fps)
    pose.visibilities[156:162, 15] = 0.0  # 6 images exactement
    series = build_series(analyze_pose(pose, fps, IMAGE_SIZE))

    speed_marked = [i for i, flag in enumerate(series["interpolated"]["handsSpeed"]) if flag]
    assert speed_marked == list(range(156, 162))
    assert [i for i, f in enumerate(series["interpolated"]["radius"]) if f] == speed_marked
    assert not any(series["interpolated"]["rightFootHeight"])
    assert series["units"]["handsSpeed"] == "m/s"


def test_r1_interpolated_foot_frames_are_marked_on_foot_height_curve() -> None:
    """R1 (relecture T07g, M-2) : un talon droit interpolé est signalé sur `rightFootHeight`."""
    fps = 120.0
    pose = _synthetic_pose(fps)
    pose.visibilities[60:64, 30] = 0.0  # talon droit, 4 images
    series = build_series(analyze_pose(pose, fps, IMAGE_SIZE))

    foot_marked = [i for i, f in enumerate(series["interpolated"]["rightFootHeight"]) if f]
    assert foot_marked == list(range(60, 64))
    assert not any(series["interpolated"]["handsSpeed"])


def test_longest_gap_is_measured_on_the_analysed_span() -> None:
    """Relecture T07g (M-3) : `longestGapMs` a le même support que les autres ratios de
    `quality` (tours fermés) ; un poignet masqué avant le 1er point bas n'y entre pas."""
    fps = 240.0
    pose = _synthetic_pose(fps)
    pose.visibilities[0:60, 15] = 0.0  # 250 ms avant le 1er point bas (0,4167 s)
    summary = build_summary(analyze_pose(pose, fps, IMAGE_SIZE), "x", None)

    assert summary["quality"]["longestGapMs"] == pytest.approx(0.0)


def test_low_confidence_reasons_are_readable() -> None:
    """Relecture T07g (M-5) : un tour « faible confiance » dit pourquoi (métriques en cause)."""
    pose = _synthetic_pose(240.0, wrist_gap_s=(1.30, 1.64))
    summary = build_summary(analyze_pose(pose, 240.0, IMAGE_SIZE), "x", None)

    second = summary["turns"][1]
    assert "radius" in second["lowConfidenceReasons"]
    assert summary["turns"][0]["lowConfidenceReasons"] == []


def test_open_turn_values_are_null_not_zero() -> None:
    """Hindelang : un tour sans point bas de clôture a des métriques `null`, jamais 0."""
    pose = _synthetic_pose(240.0, low_points_s=LOW_POINTS_S[:3])
    summary = build_summary(analyze_pose(pose, 240.0, IMAGE_SIZE), "x", None)

    last = summary["turns"][-1]
    assert last["endLowPointS"] is None
    assert last["rightFootLeadMs"] is None
    assert last["handsSpeedMaxMps"] is None
    assert summary["kpis"]["radiusLossMaxCm"][-1] is None


# --- fichiers et CLI ---------------------------------------------------------------------------


def test_run_analysis_writes_only_under_data_id(tmp_path: Path, synthetic_video: Path) -> None:
    """Q4 : tout est écrit sous `data_dir/<uuid7>/`, identifiant indépendant du nom de la vidéo
    (nom piégé avec `..`)."""
    tricky = synthetic_video.parent / "..lancer..de Marie.avi"
    tricky.write_bytes(synthetic_video.read_bytes())
    data_dir = tmp_path / "data"

    run = run_analysis(
        tricky, 240.0, data_dir=data_dir, plots=False, pose_loader=_loader(_synthetic_pose(240.0))
    )

    assert UUID(run.analysis_id).version == 7
    assert "Marie" not in run.analysis_id
    assert [p.name for p in data_dir.iterdir()] == [run.analysis_id]
    assert sorted(p.name for p in run.out_dir.iterdir()) == [
        "landmarks.json",
        "series.json",
        "summary.json",
    ]
    summary = _read(run.out_dir / "summary.json")
    assert summary["id"] == run.analysis_id
    landmarks = _read(run.out_dir / "landmarks.json")
    assert len(landmarks["points"]) == summary["video"]["frames"]
    assert len(landmarks["points"][0]) == N_LANDMARKS


def test_missing_matplotlib_skips_curves_but_writes_json(
    tmp_path: Path, synthetic_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.startswith("matplotlib"):
            raise ImportError("extra plots absent")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    run = run_analysis(
        synthetic_video,
        240.0,
        data_dir=tmp_path,
        plots=True,
        pose_loader=_loader(_synthetic_pose(240.0)),
    )

    assert run.curves_written is False
    assert (run.out_dir / "summary.json").is_file()
    assert not (run.out_dir / "curves.png").exists()


def _write_cache(
    cache_dir: Path, stem: str, pose: PoseSequence, fps: float, size: tuple[int, int]
) -> None:
    np.savez_compressed(
        cache_dir / f"{stem}_pose.npz",
        w=pose.world_positions,
        i=pose.image_positions,
        v=pose.visibilities,
        t=pose.timestamps,
        capture_fps=np.float64(fps),
        image_size=np.array(size, dtype=np.int64),
        video=np.str_(stem),
    )


def _truncated(pose: PoseSequence, n: int) -> PoseSequence:
    return PoseSequence(
        pose.world_positions[:n],
        pose.image_positions[:n],
        pose.visibilities[:n],
        pose.timestamps[:n],
    )


def test_load_pose_reuses_cache_matching_the_video(tmp_path: Path, synthetic_video: Path) -> None:
    """Q5 : le cache `<stem>_pose.npz` évite MediaPipe s'il a la même cadence, le même nombre
    d'images et la même taille d'image que la vidéo (30 images 64×48)."""
    _write_cache(tmp_path, "synthetic", _truncated(_synthetic_pose(240.0), 30), 240.0, (64, 48))

    loaded = load_pose(synthetic_video, 240.0, cache_dir=tmp_path)

    assert loaded.from_cache
    assert loaded.image_size == (64, 48)
    assert loaded.pose.timestamps[-1] == pytest.approx(29 / 240.0)


@pytest.mark.parametrize(
    ("fps", "frames", "size"),
    [(120.0, 30, (64, 48)), (240.0, 792, (64, 48)), (240.0, 30, IMAGE_SIZE)],
    ids=["autre-cadence", "autre-nombre-images", "autre-taille"],
)
def test_load_pose_ignores_cache_of_another_video(
    tmp_path: Path, synthetic_video: Path, fps: float, frames: int, size: tuple[int, int]
) -> None:
    """Relecture T07g (H-1) : un cache de même nom mais d'une autre vidéo (cadence, nombre
    d'images ou taille différents) n'est jamais relu : MediaPipe est relancé."""
    _write_cache(tmp_path, "synthetic", _truncated(_synthetic_pose(240.0), frames), 240.0, size)

    with pytest.raises(AnalysisError, match="modèle MediaPipe introuvable"):
        load_pose(synthetic_video, fps, cache_dir=tmp_path, model_path=tmp_path / "absent")


def test_corrupt_cache_is_an_analysis_error(tmp_path: Path, synthetic_video: Path) -> None:
    """Relecture T07g (M-1) : un cache illisible donne une erreur claire, pas une trace."""
    (tmp_path / "synthetic_pose.npz").write_bytes(b"pas un npz")

    with pytest.raises(AnalysisError, match="cache"):
        load_pose(synthetic_video, 240.0, cache_dir=tmp_path)


def test_run_analysis_has_no_cache_by_default(tmp_path: Path, synthetic_video: Path) -> None:
    """Relecture T07g (H-1) : l'API (tâche 10) appellera `run_analysis` sans cache ; seule la CLI
    le demande. Par défaut, aucun `data/t09/*.npz` n'est relu."""
    import inspect

    assert inspect.signature(run_analysis).parameters["cache_dir"].default is None


def test_failed_write_leaves_no_partial_analysis(
    tmp_path: Path, synthetic_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Relecture T07g (M-1) : une écriture qui échoue ne laisse pas de `data/<id>/` partiel
    (pas de `summary.json` « done » sans séries)."""
    import hammer.analysis as analysis

    def boom(_result: object) -> dict[str, object]:
        raise RuntimeError("disque plein")

    monkeypatch.setattr(analysis, "build_series", boom)
    data_dir = tmp_path / "data"

    with pytest.raises(RuntimeError, match="disque plein"):
        run_analysis(
            synthetic_video, 240.0, data_dir=data_dir, pose_loader=_loader(_synthetic_pose(240.0))
        )

    assert not data_dir.exists() or list(data_dir.iterdir()) == []


def test_run_analysis_refuses_left_handed(tmp_path: Path, synthetic_video: Path) -> None:
    """Relecture T07g (L-2) : le refus des gauchers vit dans `run_analysis`, pas seulement
    dans la CLI (l'API l'appellera directement)."""
    with pytest.raises(AnalysisError, match="gaucher"):
        run_analysis(
            synthetic_video,
            240.0,
            handedness="left",
            data_dir=tmp_path,
            pose_loader=_loader(_synthetic_pose(240.0)),
        )


def test_cli_analyze_requires_capture_fps(synthetic_video: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["analyze", str(synthetic_video)])
    assert exc.value.code == 2


@pytest.mark.parametrize("value", ["0", "-240", "nan"])
def test_cli_analyze_rejects_non_positive_capture_fps(synthetic_video: Path, value: str) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["analyze", str(synthetic_video), "--capture-fps", value])
    assert exc.value.code == 2


def test_cli_analyze_refuses_left_handed(
    synthetic_video: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["analyze", str(synthetic_video), "--capture-fps", "240", "--handedness", "left"])

    assert code == 1
    assert "gaucher" in capsys.readouterr().err


@pytest.mark.parametrize("flag", ["turn", "speed", "radius", "anchoring", "none"])
def test_turn_low_confidence_aggregates_each_flag(flag: str) -> None:
    """R3 : un tour est « faible confiance » dès qu'une seule de ses métriques l'est (durée,
    appui, Δ, vitesse, rayon) ou que son pied levé contredit H1 (T07h)."""
    from dataclasses import replace

    from hammer.analysis import TurnSummary
    from hammer.pipeline.metrics import TurnRadiusSummary, TurnSpeedSummary

    result = analyze_pose(_synthetic_pose(240.0), 240.0, IMAGE_SIZE)
    base = result.per_turn[0]
    clean_turn = replace(
        base.turn,
        duration_low_confidence=False,
        support_low_confidence=False,
        delta_low_confidence=False,
    )
    summary = TurnSummary(
        turn=replace(clean_turn, delta_low_confidence=True) if flag == "turn" else clean_turn,
        speed=TurnSpeedSummary(4.0, 1.0, low_confidence=flag == "speed"),
        radius=TurnRadiusSummary(0.5, 0.0, 1.0, low_confidence=flag == "radius"),
        anchoring_mismatch=flag == "anchoring",
    )

    assert summary.low_confidence is (flag != "none")


# --- T10 : identifiant fourni par l'API, dossier existant, étapes ------------------------------


def _api_dir(data_dir: Path, analysis_id: str) -> Path:
    """Dossier tel que l'API le prépare : `data/<id>/video.mp4` déjà déposé."""
    out = data_dir / analysis_id
    out.mkdir(parents=True)
    (out / "video.mp4").write_bytes(b"video")
    return out


def test_run_analysis_writes_into_existing_dir_of_given_id(
    tmp_path: Path, synthetic_video: Path
) -> None:
    """T10 : l'API crée l'id et dépose la vidéo ; `run_analysis` écrit à côté, sans la toucher."""
    analysis_id = str(uuid7())
    out = _api_dir(tmp_path, analysis_id)

    run = run_analysis(
        synthetic_video,
        240.0,
        data_dir=tmp_path,
        analysis_id=analysis_id,
        plots=False,
        pose_loader=_loader(_synthetic_pose(240.0)),
    )

    assert run.analysis_id == analysis_id
    assert run.out_dir == out
    assert sorted(p.name for p in out.iterdir()) == [
        "landmarks.json",
        "series.json",
        "summary.json",
        "video.mp4",
    ]
    assert (out / "video.mp4").read_bytes() == b"video"
    assert _read(out / "summary.json")["id"] == analysis_id


def test_run_analysis_with_given_id_cleans_partial_on_failure(
    tmp_path: Path, synthetic_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T10 : un échec d'écriture ne laisse ni `.partial/` ni `summary.json` ; la vidéo reste."""
    import hammer.analysis as analysis

    def boom(_result: object) -> dict[str, object]:
        raise RuntimeError("disque plein")

    monkeypatch.setattr(analysis, "build_series", boom)
    analysis_id = str(uuid7())
    out = _api_dir(tmp_path, analysis_id)

    with pytest.raises(RuntimeError, match="disque plein"):
        run_analysis(
            synthetic_video,
            240.0,
            data_dir=tmp_path,
            analysis_id=analysis_id,
            pose_loader=_loader(_synthetic_pose(240.0)),
        )

    assert [p.name for p in out.iterdir()] == ["video.mp4"]


def test_run_analysis_with_given_id_requires_existing_dir(
    tmp_path: Path, synthetic_video: Path
) -> None:
    """T10 : un id fourni sans dossier préparé est une erreur de l'appelant."""
    with pytest.raises(AnalysisError, match="dossier"):
        run_analysis(
            synthetic_video,
            240.0,
            data_dir=tmp_path,
            analysis_id=str(uuid7()),
            pose_loader=_loader(_synthetic_pose(240.0)),
        )


def test_run_analysis_reports_stages_in_order(tmp_path: Path, synthetic_video: Path) -> None:
    """T10 : `on_stage` annonce pose, metrics puis writing (avancement et logs de l'API)."""
    stages: list[str] = []

    run_analysis(
        synthetic_video,
        240.0,
        data_dir=tmp_path,
        plots=False,
        on_stage=stages.append,
        pose_loader=_loader(_synthetic_pose(240.0)),
    )

    assert stages == ["pose", "metrics", "writing"]


def test_run_analysis_passes_model_path_to_mediapipe(tmp_path: Path, synthetic_video: Path) -> None:
    """T10 : l'API (Docker, `DATA_DIR=/app/data`) choisit le modèle ; sans pose_loader, un modèle
    absent donne une `AnalysisError` qui nomme le chemin reçu."""
    with pytest.raises(AnalysisError, match="ailleurs.task"):
        run_analysis(
            synthetic_video,
            240.0,
            data_dir=tmp_path,
            model_path=tmp_path / "ailleurs.task",
        )
