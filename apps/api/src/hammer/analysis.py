"""Analyse complète d'une vidéo (T07g, Jalon 1) : assemblage du pipeline et fichiers de sortie.

Hors pipeline (mode PRODUIRE) : ce module enchaîne les étapes de `hammer.pipeline` et écrit les
résultats ; il ne calcule rien lui-même (AGENTS.md). Il est appelé par la CLI
(`python -m hammer analyze`) et le sera par la tâche de fond de l'API (tâche 10).

Sorties, toutes sous `data/<id>/` et nulle part ailleurs (vie privée) :
- `summary.json` : synthèse au format du contrat d'API §7.2 (unités d'affichage du contrat :
  s, ms, m/s, m, cm) ; une valeur absente vaut `null`, jamais 0 ;
- `series.json` : séries image par image (s, m/s, m, longueurs de tibia) et événements ;
- `landmarks.json` : points image normalisés, pour le squelette ;
- `curves.png` : courbes du Jalon 1, si l'extra `plots` (matplotlib) est installé.

L'identifiant est un UUID v7 (§7.3), jamais dérivé du nom de la vidéo.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from hammer.pipeline.cleaning import fix_left_right_swaps, mark_missing
from hammer.pipeline.events import (
    HandednessCheck,
    LowPointDetectionResult,
    SupportDetectionResult,
    TurnDetectionResult,
    TurnMetrics,
    check_handedness_anchoring,
    detect_hand_low_points,
    detect_single_support_phases,
    detect_turns,
    right_foot_height_tibia,
)
from hammer.pipeline.interpolation import interpolate_short_gaps
from hammer.pipeline.metrics import (
    HandSpeed,
    TurnRadiusSummary,
    TurnSpeedSummary,
    arm_radius,
    hand_speed,
    turn_radius_summary,
    turn_speed_summary,
)
from hammer.pipeline.pose import PoseSequence, create_detector, estimate_pose
from hammer.video import VideoInfo, read_video_info

Handedness = Literal["right", "left"]

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
DEFAULT_CACHE_DIR = DEFAULT_DATA_DIR / "t09"
MODEL_PATH = DEFAULT_DATA_DIR / "models" / "pose_landmarker_heavy.task"

# R9 : sous cette cadence de capture, un instant d'appui porte la mention « imprécis ».
IMPRECISE_BELOW_FPS = 120.0
_LEFT_SHOULDER, _RIGHT_SHOULDER, _LEFT_WRIST, _RIGHT_WRIST = 11, 12, 15, 16
# Points utiles aux métriques (épaules, poignets, genoux, chevilles, talons, pointes).
_TRACKED = (11, 12, 15, 16, 25, 26, 27, 28, 29, 30, 31, 32)
_FEET = [29, 30, 31, 32]  # talons et pointes : la hauteur du pied droit en dépend


class AnalysisError(Exception):
    """Analyse impossible (vidéo, cache ou modèle)."""


# --- identifiant -------------------------------------------------------------------------------


def uuid7(now_ms: int | None = None) -> UUID:
    """UUID version 7 (RFC 9562) : 48 bits de millisecondes Unix puis 74 bits aléatoires.

    Écrit ici car la bibliothèque standard ne l'a qu'à partir de Python 3.14. Pas de compteur
    monotone dans une même milliseconde (facultatif, RFC 9562 §6.2) : l'ordre des analyses vient
    de `created_at` (§7.3).
    """
    ms = int(time.time() * 1000) if now_ms is None else now_ms
    rand = int.from_bytes(os.urandom(10), "big")  # 80 bits, 74 utilisés
    value = (ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76  # version
    value |= ((rand >> 62) & 0xFFF) << 64  # rand_a, 12 bits
    value |= 0b10 << 62  # variante RFC 9562
    value |= rand & ((1 << 62) - 1)  # rand_b, 62 bits
    return UUID(int=value)


# --- entrée : pose estimée ou cache -------------------------------------------------------------


@dataclass(frozen=True)
class LoadedPose:
    pose: PoseSequence
    image_size: tuple[int, int]
    from_cache: bool


def _video_size(video: Path) -> tuple[int, int]:
    import cv2

    capture = cv2.VideoCapture(str(video))
    try:
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()
    if width <= 0 or height <= 0:
        raise AnalysisError(f"vidéo illisible : {video}")
    return width, height


def _load_cache(
    npz: Path, capture_fps: float, video_frames: int, video_size: tuple[int, int]
) -> LoadedPose | None:
    """Relit un cache `<stem>_pose.npz` de `scripts/t09_rejeu.py extract` (Q5) s'il correspond
    à la vidéo : même cadence de capture, même nombre d'images, même taille d'image. Sinon
    `None` (MediaPipe sera relancé) : un cache de même nom mais d'une autre vidéo n'est jamais
    relu (relecture T07g, H-1). Contrôle léger, pas une empreinte du fichier."""
    try:
        with np.load(npz) as z:
            fps = float(z["capture_fps"])
            world, image, vis = z["w"], z["i"], z["v"]
            width, height = (int(v) for v in z["image_size"])
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile) as exc:
        raise AnalysisError(f"cache de pose illisible : {npz.name} ({exc})") from exc
    if (
        not math.isclose(fps, capture_fps)
        or world.shape[0] != video_frames
        or (width, height) != video_size
    ):
        return None
    timestamps = np.arange(world.shape[0], dtype=np.float64) / capture_fps  # R8
    pose = PoseSequence(world, image, vis, timestamps)
    return LoadedPose(pose, (width, height), from_cache=True)


def load_pose(
    video: Path,
    capture_fps: float,
    *,
    cache_dir: Path | None = None,
    model_path: Path = MODEL_PATH,
) -> LoadedPose:
    """Pose de la vidéo : cache `cache_dir/<stem>_pose.npz` s'il correspond à la vidéo (voir
    `_load_cache`), sinon MediaPipe Heavy. N'écrit jamais de cache (rien hors de `data/<id>/`)."""
    if cache_dir is not None:
        npz = cache_dir / f"{video.stem}_pose.npz"
        if npz.is_file():
            frames = read_video_info(video, capture_fps).frames
            cached = _load_cache(npz, capture_fps, frames, _video_size(video))
            if cached is not None:
                return cached
    if not model_path.is_file():
        raise AnalysisError(f"modèle MediaPipe introuvable : {model_path}")
    size = _video_size(video)
    with create_detector(model_path) as detector:
        pose = estimate_pose(video, capture_fps, detector)
    return LoadedPose(pose, size, from_cache=False)


# --- chaîne d'analyse ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TurnSummary:
    turn: TurnMetrics
    speed: TurnSpeedSummary | None  # None si le tour n'a pas ses deux points bas
    radius: TurnRadiusSummary | None
    anchoring_mismatch: bool

    @property
    def low_confidence_reasons(self) -> list[str]:
        """Métriques du tour à faible confiance (R3 composite, cadrage §7.2) : un tour est
        « faible confiance » dès qu'une seule l'est, ou que son pied levé contredit H1."""
        reasons = [
            name
            for name, flag in (
                ("duration", self.turn.duration_low_confidence),
                ("support", self.turn.support_low_confidence),
                ("lead", self.turn.delta_low_confidence),
                ("speed", self.speed is not None and self.speed.low_confidence),
                ("radius", self.radius is not None and self.radius.low_confidence),
                ("anchoring", self.anchoring_mismatch),
            )
            if flag
        ]
        return reasons

    @property
    def low_confidence(self) -> bool:
        return bool(self.low_confidence_reasons)


@dataclass(frozen=True)
class AnalysisResult:
    capture_fps: float
    image_size: tuple[int, int]
    handedness: Handedness
    timestamps: NDArray[np.float64]
    image_positions: NDArray[np.float64]  # nettoyées et interpolées (T04 → T06b)
    interpolated: NDArray[np.bool_]
    supports: SupportDetectionResult
    low_points: LowPointDetectionResult
    turns: TurnDetectionResult
    speed: HandSpeed
    radius: NDArray[np.float64]
    right_foot_height: NDArray[np.float64]
    anchoring: HandednessCheck
    per_turn: list[TurnSummary]


def analyze_pose(
    pose: PoseSequence,
    capture_fps: float,
    image_size: tuple[int, int],
    handedness: Handedness = "right",
) -> AnalysisResult:
    """Enchaîne T05 → T04 → T06b → T07a/b/c/d → T07f → T07h, comme `scripts/t09_rejeu.py`."""
    fixed, _ = fix_left_right_swaps(pose)
    t = fixed.timestamps
    world = mark_missing(fixed.world_positions, fixed.visibilities, t)
    image = fixed.image_positions.copy()
    image[~np.all(np.isfinite(world), axis=-1)] = np.nan
    image, interpolated = interpolate_short_gaps(image, t)

    supports = detect_single_support_phases(image, t, interpolated, image_size)
    lows = detect_hand_low_points(image, t, interpolated, image_size)
    turns = detect_turns(supports, lows, image, t, interpolated)
    speed = hand_speed(world, t, interpolated)
    radius = arm_radius(world, t, interpolated)
    anchoring = check_handedness_anchoring(turns.turns, handedness)

    per_turn: list[TurnSummary] = []
    for k in turns.turns:
        sp: TurnSpeedSummary | None = None
        rr: TurnRadiusSummary | None = None
        if k.start_low_point is not None and k.end_low_point is not None:
            s, e = k.start_low_point.frame, k.end_low_point.frame
            sp = turn_speed_summary(speed, t, s, e)
            rr = turn_radius_summary(radius, t, s, e)
        per_turn.append(TurnSummary(k, sp, rr, k.turn_index in anchoring.mismatched_turns))

    return AnalysisResult(
        capture_fps=capture_fps,
        image_size=image_size,
        handedness=handedness,
        timestamps=t,
        image_positions=image,
        interpolated=interpolated,
        supports=supports,
        low_points=lows,
        turns=turns,
        speed=speed,
        radius=radius,
        right_foot_height=right_foot_height_tibia(image, image_size),
        anchoring=anchoring,
        per_turn=per_turn,
    )


# --- sérialisation (unités du contrat §7.2, frontière d'affichage) ------------------------------


def _num(x: float | None, scale: float = 1.0, digits: int = 4) -> float | None:
    """Valeur JSON : `None` pour absent ou non fini (jamais 0), sinon arrondie."""
    if x is None or not math.isfinite(x):
        return None
    return round(float(x) * scale, digits)


def _series(values: NDArray[np.float64], digits: int = 4) -> list[float | None]:
    return [None if not math.isfinite(v) else round(float(v), digits) for v in values.tolist()]


def _longest_run(mask: NDArray[np.bool_]) -> int:
    best = run = 0
    for flag in mask.tolist():
        run = run + 1 if flag else 0
        best = max(best, run)
    return best


def _analysed_span(result: AnalysisResult) -> slice:
    """Images des tours fermés (du 1er point bas d'ouverture au dernier de clôture) ; toute la
    vidéo s'il n'y en a aucun. Support de `reliableRatio` et `interpolatedRatio`."""
    closed = [
        (k.turn.start_low_point.frame, k.turn.end_low_point.frame)
        for k in result.per_turn
        if k.turn.start_low_point is not None and k.turn.end_low_point is not None
    ]
    if not closed:
        return slice(0, result.timestamps.shape[0])
    return slice(min(s for s, _ in closed), max(e for _, e in closed) + 1)


def build_summary(
    result: AnalysisResult, analysis_id: str, video: VideoInfo | None
) -> dict[str, Any]:
    """`summary.json` au format de `GET /analyses/{id}` (§7.2), plus le détail par tour."""
    turns = result.per_turn
    span = _analysed_span(result)
    reliable = result.speed.reliable[span]
    tracked_interp = result.interpolated[span][:, _TRACKED]
    # Même support que les deux ratios (relecture T07g, M-3) : images des tours fermés.
    wrists = result.image_positions[span][:, [_LEFT_WRIST, _RIGHT_WRIST], :2]
    wrist_missing = ~np.all(np.isfinite(wrists), axis=(1, 2))
    precision_ms = 1000.0 / result.capture_fps
    any_low = any(k.low_confidence for k in turns)
    confidence = "low" if (not turns or any_low or result.anchoring.global_inversion) else "high"
    frames = int(result.timestamps.shape[0])

    return {
        "id": analysis_id,
        "status": "done",
        "progress": 1.0,
        "video": {
            "captureFps": result.capture_fps,
            "fileFps": None if video is None else _num(video.file_fps, digits=3),
            "frames": frames,
            "durationS": _num(frames / result.capture_fps, digits=3),
        },
        "handedness": result.handedness,
        "kpis": {
            "turns": len(turns),
            "turnDurationsS": [_num(k.turn.duration_s, digits=3) for k in turns],
            "rightFootLeadMs": [_num(k.turn.delta_s, 1000.0, 1) for k in turns],
            "singleSupportS": [_num(k.turn.single_support_s, digits=3) for k in turns],
            "doubleSupportS": [_num(k.turn.double_support_s, digits=3) for k in turns],
            # m/s (R5) ; renommé de `handsSpeedMaxMs` en T11.
            "handsSpeedMaxMps": [
                None if k.speed is None else _num(k.speed.v_max_mps, digits=2) for k in turns
            ],
            "radiusMeanM": [
                None if k.radius is None else _num(k.radius.mean_m, digits=3) for k in turns
            ],
            "radiusLossMaxCm": [
                None if k.radius is None else _num(k.radius.max_loss_m, 100.0, 1) for k in turns
            ],
        },
        "turns": [_turn_detail(k) for k in turns],
        "quality": {
            "reliableRatio": _num(float(np.mean(reliable)) if reliable.size else None, digits=3),
            "interpolatedRatio": _num(
                float(np.mean(np.any(tracked_interp, axis=1))) if tracked_interp.size else None,
                digits=3,
            ),
            "longestGapMs": _num(_longest_run(wrist_missing) * precision_ms, digits=1),
            "timingPrecisionMs": _num(precision_ms, digits=2),
            "imprecise": result.capture_fps < IMPRECISE_BELOW_FPS,  # R9
            "confidence": confidence,
            "anchoring": {
                "expectedLiftedFoot": result.anchoring.expected_label,
                "mismatchedTurns": result.anchoring.mismatched_turns,
                "globalInversion": result.anchoring.global_inversion,
                "rotationSenseChecked": False,  # H2 : mesuré, non contrôlé (T07h)
            },
        },
        "error": None,
    }


def _turn_detail(k: TurnSummary) -> dict[str, Any]:
    turn = k.turn
    phase = turn.support_phase
    return {
        "index": turn.turn_index,
        "startLowPointS": None
        if turn.start_low_point is None
        else _num(turn.start_low_point.time_s),
        "endLowPointS": None if turn.end_low_point is None else _num(turn.end_low_point.time_s),
        "liftoffS": None if phase is None else _num(phase.liftoff_time_s),
        "touchdownS": None if phase is None else _num(phase.touchdown_time_s),
        "missedSupport": phase is None,
        "durationS": _num(turn.duration_s, digits=3),
        "rightFootLeadMs": _num(turn.delta_s, 1000.0, 1),
        "singleSupportS": _num(turn.single_support_s, digits=3),
        "doubleSupportS": _num(turn.double_support_s, digits=3),
        "handsSpeedMaxMps": None if k.speed is None else _num(k.speed.v_max_mps, digits=2),
        "handsSpeedMaxAtS": None if k.speed is None else _num(k.speed.t_v_max_s),
        "handsSpeedSource": None if k.speed is None else k.speed.v_max_source,
        "radiusMeanM": None if k.radius is None else _num(k.radius.mean_m, digits=3),
        "radiusLossMaxCm": None if k.radius is None else _num(k.radius.max_loss_m, 100.0, 1),
        "radiusLossAtS": None if k.radius is None else _num(k.radius.t_max_loss_s),
        "lowConfidence": k.low_confidence,
        "lowConfidenceReasons": k.low_confidence_reasons,
        "flags": {
            "duration": turn.duration_low_confidence,
            "support": turn.support_low_confidence,
            "lead": turn.delta_low_confidence,
            "speed": None if k.speed is None else k.speed.low_confidence,
            "radius": None if k.radius is None else k.radius.low_confidence,
            "interpolatedEvent": turn.has_interpolated_event,  # R1
            "anchoringMismatch": k.anchoring_mismatch,  # T07h
        },
    }


def build_series(result: AnalysisResult) -> dict[str, Any]:
    """`series.json` (§7.2 `GET /analyses/{id}/series`) : unités SI, longueurs de tibia pour
    la hauteur du pied (coordonnées image, pas de mètres)."""
    events: list[dict[str, Any]] = [
        {"type": "lowPoint", "t": _num(lp.time_s), "frame": lp.frame}
        for lp in result.low_points.low_points
    ]
    for k in result.per_turn:
        phase = k.turn.support_phase
        if phase is None:
            continue
        if phase.liftoff_frame is not None:
            events.append(
                {
                    "type": "liftoff",
                    "t": _num(phase.liftoff_time_s),
                    "frame": phase.liftoff_frame,
                    "turn": k.turn.turn_index,
                }
            )
        if phase.touchdown_frame is not None:
            events.append(
                {
                    "type": "touchdown",
                    "t": _num(phase.touchdown_time_s),
                    "frame": phase.touchdown_frame,
                    "turn": k.turn.turn_index,
                }
            )
    events.sort(key=lambda ev: ev["frame"])
    interp = result.interpolated
    wrists_interp = interp[:, _LEFT_WRIST] | interp[:, _RIGHT_WRIST]
    shoulders_interp = interp[:, _LEFT_SHOULDER] | interp[:, _RIGHT_SHOULDER]
    feet_interp = np.any(interp[:, _FEET], axis=1)
    return {
        "units": {"t": "s", "handsSpeed": "m/s", "radius": "m", "rightFootHeight": "tibia"},
        "t": _series(result.timestamps, 5),
        "handsSpeed": _series(result.speed.speed_mps, 3),
        "handsSpeedSource": result.speed.wrist_source.tolist(),
        "radius": _series(result.radius, 4),
        "rightFootHeight": _series(result.right_foot_height, 3),
        "events": events,
        # R1 : un masque par courbe, d'après les points dont elle dépend (relecture T07g, M-2).
        "interpolated": {
            "handsSpeed": wrists_interp.tolist(),
            "radius": (wrists_interp | shoulders_interp).tolist(),
            "rightFootHeight": feet_interp.tolist(),
        },
        "reliable": result.speed.reliable.tolist(),
    }


def build_landmarks(result: AnalysisResult) -> dict[str, Any]:
    """`landmarks.json` : points image normalisés `[x, y]` (ou `null`) par image, pour le
    squelette, avec le masque `interpolated` (R1, CA6)."""
    pts = result.image_positions[:, :, :2]
    frames: list[list[list[float] | None]] = []
    for frame in pts:
        frames.append(
            [
                None
                if not np.all(np.isfinite(p))
                else [round(float(p[0]), 5), round(float(p[1]), 5)]
                for p in frame
            ]
        )
    return {
        "captureFps": result.capture_fps,
        "imageSize": list(result.image_size),
        "points": frames,
        "interpolated": result.interpolated.tolist(),
    }


# --- courbes (extra optionnel `plots`) ----------------------------------------------------------


def write_curves(result: AnalysisResult, target: Path) -> bool:
    """Trace vitesse des mains, rayon et hauteur du pied droit, avec les événements et les
    images interpolées. Renvoie False si matplotlib (extra `plots`) n'est pas installé."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False

    t = result.timestamps
    wrists_interp = result.interpolated[:, _LEFT_WRIST] | result.interpolated[:, _RIGHT_WRIST]
    fig, axes = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
    rows: list[tuple[NDArray[np.float64], str]] = [
        (result.speed.speed_mps, "vitesse des mains (m/s)"),
        (result.radius, "rayon des bras (m)"),
        (result.right_foot_height, "hauteur pied droit (tibia)"),
    ]
    for ax, (values, label) in zip(axes, rows, strict=True):
        ax.plot(t, values, lw=1.0, color="#1f5f99")
        ax.set_ylabel(label)
        ax.grid(alpha=0.3)
        for lp in result.low_points.low_points:
            ax.axvline(lp.time_s, color="#888888", lw=0.8, ls="--")
        for k in result.per_turn:
            phase = k.turn.support_phase
            if phase is not None and phase.touchdown_time_s is not None:
                ax.axvline(phase.touchdown_time_s, color="#c0392b", lw=0.8)
        if np.any(wrists_interp):
            ax.fill_between(
                t,
                0,
                1,
                where=wrists_interp,
                color="#e67e22",
                alpha=0.15,
                transform=ax.get_xaxis_transform(),
                label="interpolé (R1)",
            )
    axes[-1].set_xlabel("temps (s)")
    axes[0].set_title("Points bas des mains (tirets gris), poses du pied droit (rouge)")
    fig.tight_layout()
    fig.savefig(target, dpi=110)
    plt.close(fig)
    return True


# --- point d'entrée -----------------------------------------------------------------------------


@dataclass(frozen=True)
class AnalysisRun:
    analysis_id: str
    out_dir: Path
    result: AnalysisResult
    summary: dict[str, Any]
    from_cache: bool
    curves_written: bool
    elapsed_s: float


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")


_OUTPUT_FILES = (
    "series.json",
    "landmarks.json",
    "curves.png",
    "summary.json",
)  # summary en dernier


def run_analysis(
    video: Path,
    capture_fps: float,
    *,
    handedness: Handedness = "right",
    data_dir: Path = DEFAULT_DATA_DIR,
    cache_dir: Path | None = None,
    plots: bool = True,
    pose_loader: Callable[[Path, float], LoadedPose] | None = None,
    analysis_id: str | None = None,
    on_stage: Callable[[str], None] | None = None,
    model_path: Path = MODEL_PATH,
) -> AnalysisRun:
    """Analyse `video` et écrit ses résultats dans `data_dir/<id>/` (et nulle part ailleurs).

    - Sans `analysis_id` (CLI, T07g) : un `uuid7` est créé, et `data_dir/<id>/` n'apparaît qu'une
      fois complet (écriture dans `data_dir/.<id>.partial/`, puis renommage).
    - Avec `analysis_id` (API, T10) : `data_dir/<id>/` existe déjà et contient la vidéo ; les
      sorties sont écrites dans `<id>/.partial/`, puis déplacées dans `<id>/`, `summary.json` en
      dernier. En cas d'échec, `.partial/` est supprimé et la vidéo reste.
    - `on_stage` reçoit `"pose"`, `"metrics"` puis `"writing"` (avancement et logs de l'API).
    """
    if handedness != "right":
        raise AnalysisError("lanceur gaucher pas encore pris en charge (T07g)")
    if analysis_id is not None and not (data_dir / analysis_id).is_dir():
        raise AnalysisError(f"dossier de l'analyse absent : {analysis_id}")
    stage = on_stage if on_stage is not None else (lambda _name: None)
    start = time.perf_counter()
    info = read_video_info(video, capture_fps)
    stage("pose")
    loaded = (
        pose_loader(video, capture_fps)
        if pose_loader is not None
        else load_pose(video, capture_fps, cache_dir=cache_dir, model_path=model_path)
    )
    stage("metrics")
    try:
        result = analyze_pose(loaded.pose, capture_fps, loaded.image_size, handedness)
    except ValueError as exc:
        raise AnalysisError(f"analyse impossible : {exc}") from exc

    stage("writing")
    if analysis_id is None:
        analysis_id = str(uuid7())
        out_dir = data_dir / analysis_id
        # Dossier caché puis renommage : jamais de `data/<id>/` partiel avec un `summary.json`
        # « done » sans séries (relecture T07g, M-1).
        partial = data_dir / f".{analysis_id}.partial"
    else:
        out_dir = data_dir / analysis_id
        partial = out_dir / ".partial"
    partial.mkdir(parents=True, exist_ok=False)
    try:
        summary = build_summary(result, analysis_id, info)
        _write_json(partial / "summary.json", summary)
        _write_json(partial / "series.json", build_series(result))
        _write_json(partial / "landmarks.json", build_landmarks(result))
        curves = write_curves(result, partial / "curves.png") if plots else False
        if partial.parent == out_dir:
            for name in _OUTPUT_FILES:
                if (partial / name).exists():
                    (partial / name).replace(out_dir / name)
            partial.rmdir()
        else:
            partial.rename(out_dir)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        if partial.parent == out_dir:
            for name in _OUTPUT_FILES:
                (out_dir / name).unlink(missing_ok=True)
        raise
    return AnalysisRun(
        analysis_id=analysis_id,
        out_dir=out_dir,
        result=result,
        summary=summary,
        from_cache=loaded.from_cache,
        curves_written=curves,
        elapsed_s=time.perf_counter() - start,
    )
