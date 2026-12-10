"""Validation T09 : extraction MediaPipe mise en cache, puis rejeu de la chaîne T04 → T07c.

Hors pipeline (outil de validation, mode PRODUIRE) : n'écrit que dans `data/t09/` (ignoré par
git, vie privée) et n'écrit jamais dans `tests/fixtures/reference/`.

Depuis `apps/api` :

    uv run python scripts/t09_rejeu.py extract ../../data/videos/reference-01.mp4 --capture-fps 240
    uv run python scripts/t09_rejeu.py rejeu ../../data/t09/reference-01_pose.npz \\
        --reference tests/fixtures/reference/reference-01.json [--decimate 2]

`extract` ne relance pas MediaPipe si le cache existe (sauf `--force`). `rejeu` affiche les seuils
de `config.py` (gel T09), les événements détectés, les tours, et l'écart au repérage manuel.
L'appariement se fait en temps (R8) : chaque instant manuel reçoit au plus un instant détecté de
même nature, à moins de `--match-window-s` (0,10 s par défaut), par écart croissant ; un instant
détecté ne sert qu'une fois. La cible du cadrage (± 2 images à 240 i/s, soit ± 8,3 ms) est
exprimée en temps, quelle que soit la cadence rejouée.

`--decimate K` garde une image sur K **après** MediaPipe : il teste R8 sur la chaîne qui suit
l'estimation de pose, pas une vraie capture à 240 / K i/s (MediaPipe suit et lisse à 240 i/s).
"""

import argparse
import json
import math
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from numpy.typing import NDArray

from hammer.pipeline import config
from hammer.pipeline.cleaning import fix_left_right_swaps, mark_missing
from hammer.pipeline.events import (
    detect_hand_low_points,
    detect_single_support_phases,
    detect_turns,
)
from hammer.pipeline.interpolation import interpolate_short_gaps
from hammer.pipeline.pose import PoseSequence, create_detector, estimate_pose

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / "data" / "t09"
MODEL_PATH = REPO_ROOT / "data" / "models" / "pose_landmarker_heavy.task"
# Cible du cadrage (§2, §9) : ± 2 images à 240 i/s, soit ± 8,3 ms, quelle que soit la cadence.
TARGET_S = 2.0 / 240.0
_EPS_S = 1e-9


# --- extract -------------------------------------------------------------------------------


def _video_size(video: Path) -> tuple[int, int]:
    capture = cv2.VideoCapture(str(video))
    try:
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        capture.release()
    if width <= 0 or height <= 0:
        raise SystemExit(f"erreur : vidéo absente ou illisible : {video}")
    return width, height


def run_extract(video: Path, capture_fps: float, force: bool) -> int:
    target = CACHE_DIR / f"{video.stem}_pose.npz"
    if target.exists() and not force:
        print(f"cache présent, rien à faire : {target} (--force pour relancer MediaPipe)")
        return 0
    width, height = _video_size(video)
    print(f"MediaPipe Heavy sur {video.name} ({width}×{height}, {capture_fps:g} i/s) …", flush=True)
    with create_detector(MODEL_PATH) as detector:
        pose = estimate_pose(video, capture_fps, detector)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        target,
        w=pose.world_positions,
        i=pose.image_positions,
        v=pose.visibilities,
        t=pose.timestamps,
        capture_fps=np.float64(capture_fps),
        image_size=np.array([width, height], dtype=np.int64),
        video=np.str_(video.stem),
    )
    print(f"{pose.timestamps.shape[0]} images → {target}")
    return 0


# --- rejeu ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Cached:
    pose: PoseSequence
    video: str
    source_fps: float  # cadence de capture de la vidéo (avant décimation)
    capture_fps: float  # cadence rejouée (source_fps / decimate)
    image_size: tuple[int, int]


def _load(npz: Path, decimate: int) -> Cached:
    if not npz.is_file():
        raise SystemExit(f"erreur : cache introuvable : {npz} (lancer d'abord `extract`)")
    z = np.load(npz)
    source_fps = float(z["capture_fps"])
    capture_fps = source_fps / decimate
    keep = slice(None, None, decimate)
    world, image, vis = z["w"][keep], z["i"][keep], z["v"][keep]
    timestamps = np.arange(world.shape[0], dtype=np.float64) / capture_fps  # R8
    width, height = (int(v) for v in z["image_size"])
    pose = PoseSequence(world, image, vis, timestamps)
    video = Path(str(z["video"])).stem  # nom sans extension, comme la vérité terrain
    return Cached(pose, video, source_fps, capture_fps, (width, height))


def _clean(
    pose: PoseSequence,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]:
    """Chaîne T04 → T06b : inversions, points manquants (monde), masque image, splines courtes."""
    fixed, _ = fix_left_right_swaps(pose)
    t = fixed.timestamps
    world = mark_missing(fixed.world_positions, fixed.visibilities, t)
    image = fixed.image_positions.copy()
    image[~np.all(np.isfinite(world), axis=-1)] = np.nan
    image, interpolated = interpolate_short_gaps(image, t)
    return image, t, interpolated


def _git_rev() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        dirty = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", "apps/api/src"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "inconnu"
    return out.stdout.strip() + (" (+ modifications non committées)" if dirty.stdout else "")


def _print_thresholds() -> None:
    print(f"Seuils de config.py (commit {_git_rev()}) :")
    for name in sorted(n for n in dir(config) if n.isupper()):
        value = getattr(config, name)
        if isinstance(value, int | float):
            print(f"  {name} = {value}")


@dataclass(frozen=True)
class Match:
    manual_frame: int  # numéro d'image de la vidéo d'origine (vérité terrain)
    detected_frame: int | None  # numéro d'image de la séquence rejouée (décimée ou non)
    error_s: float | None  # détecté − manuel, en secondes


def _match(
    manual: Sequence[int],
    detected: Sequence[int],
    source_fps: float,
    capture_fps: float,
    window_s: float,
) -> list[Match]:
    """Appariement glouton par écart croissant : chaque instant détecté sert au plus une fois."""
    candidates = sorted(
        (abs(d / capture_fps - m / source_fps), mi, di)
        for mi, m in enumerate(manual)
        for di, d in enumerate(detected)
        if abs(d / capture_fps - m / source_fps) <= window_s + _EPS_S
    )
    used_manual: set[int] = set()
    used_detected: set[int] = set()
    paired: dict[int, int] = {}
    for _, mi, di in candidates:
        if mi not in used_manual and di not in used_detected:
            paired[mi] = di
            used_manual.add(mi)
            used_detected.add(di)
    matches: list[Match] = []
    for mi, m in enumerate(manual):
        if mi in paired:
            d = detected[paired[mi]]
            matches.append(Match(m, d, d / capture_fps - m / source_fps))
        else:
            matches.append(Match(m, None, None))
    return matches


def _manual_events(reference: Path, cached: Cached) -> dict[str, list[int]]:
    if not reference.is_file():
        raise SystemExit(f"erreur : référence introuvable : {reference}")
    doc = json.loads(reference.read_text())
    ref_fps = doc.get("capture_fps")
    if ref_fps is None or not math.isclose(float(ref_fps), cached.source_fps):
        print(
            f"ATTENTION : cadence de la référence ({ref_fps}) ≠ cadence du cache "
            f"({cached.source_fps:g}) : la comparaison n'a pas de sens (R8)."
        )
    if doc.get("video") != cached.video:
        print(f"ATTENTION : référence « {doc.get('video')} » ≠ vidéo du cache « {cached.video} ».")
    feet = doc.get("right_foot", [])
    return {
        "pose": [s["touchdown"] for s in feet if s.get("touchdown") is not None],
        "lever": [s["takeoff"] for s in feet if s.get("takeoff") is not None],
        "point bas": list(doc.get("hand_low_points", [])),
    }


def _print_comparison(
    manual: dict[str, list[int]],
    detected: dict[str, list[int]],
    cached: Cached,
    window_s: float,
) -> None:
    print(
        f"\nÉcart au repérage manuel (détecté − manuel ; fenêtre ± {window_s * 1000:.0f} ms ; "
        f"cible ± {TARGET_S * 1000:.1f} ms) :"
    )
    for kind, frames in manual.items():
        if not frames:
            print(f"  {kind:9s} : aucun instant manuel")
            continue
        matches = _match(frames, detected[kind], cached.source_fps, cached.capture_fps, window_s)
        for m in matches:
            if m.detected_frame is None or m.error_s is None:
                print(f"  {kind:9s} {m.manual_frame:6d} → manqué")
            else:
                img = m.error_s * cached.capture_fps
                print(
                    f"  {kind:9s} {m.manual_frame:6d} → {m.detected_frame:6d}  "
                    f"{m.error_s * 1000:+6.1f} ms ({img:+.1f} img à {cached.capture_fps:g} i/s)"
                )
        errors = [abs(m.error_s) for m in matches if m.error_s is not None]
        matched = {m.detected_frame for m in matches if m.detected_frame is not None}
        extra = [d for d in detected[kind] if d not in matched]
        if errors:
            within = sum(1 for e in errors if e <= TARGET_S + _EPS_S)
            print(
                f"  {kind:9s} résumé : {len(errors)}/{len(frames)} retrouvés, |écart| médian "
                f"{float(np.median(errors)) * 1000:.1f} ms, max {max(errors) * 1000:.1f} ms, "
                f"{within}/{len(errors)} dans la cible ; détectés non appariés : {extra}"
            )


def _fmt(x: float | None, digits: int = 3) -> str:
    return "—" if x is None else f"{x:.{digits}f}"


def run_rejeu(npz: Path, reference: Path | None, decimate: int, match_window_s: float) -> int:
    if reference is not None and not reference.is_file():
        raise SystemExit(f"erreur : référence introuvable : {reference}")
    cached = _load(npz, decimate)
    _print_thresholds()
    n = cached.pose.timestamps.shape[0]
    print(
        f"\n{npz.name} : {n} images, {cached.capture_fps:g} i/s"
        + (f" (décimée × {decimate})" if decimate > 1 else "")
        + f", {cached.image_size[0]}×{cached.image_size[1]}"
    )
    image, t, interpolated = _clean(cached.pose)
    supports = detect_single_support_phases(image, t, interpolated, cached.image_size)
    lows = detect_hand_low_points(image, t, interpolated, cached.image_size)
    turns = detect_turns(supports, lows, image, t, interpolated)

    print("appuis (lever..pose) :", [(p.liftoff_frame, p.touchdown_frame) for p in supports.phases])
    print("points bas           :", [(lp.frame, lp.wrist_source) for lp in lows.low_points])
    print("\ntour | PB début→fin | lever..pose | T_k    t_simple t_double Δ_k    phi   | R3 T/S/Δ")
    for k in turns.turns:
        sp = k.support_phase
        start = k.start_low_point.frame if k.start_low_point else None
        end = k.end_low_point.frame if k.end_low_point else None
        lift = sp.liftoff_frame if sp else None
        down = sp.touchdown_frame if sp else None
        flags = "/".join(
            "T" if f else "F"
            for f in (k.duration_low_confidence, k.support_low_confidence, k.delta_low_confidence)
        )
        print(
            f"{k.turn_index:4d} | {start!s:>5}→{end!s:<5} | {lift!s:>5}..{down!s:<5} | "
            f"{_fmt(k.duration_s)} {_fmt(k.single_support_s)}    {_fmt(k.double_support_s)}    "
            f"{_fmt(k.delta_s)} {_fmt(k.phi_ratio)} | {flags}"
        )
    print("zones illisibles :", [(u.start_frame, u.end_frame) for u in turns.unreadable_intervals])

    if reference is not None:
        detected = {
            "pose": [p.touchdown_frame for p in supports.phases if p.touchdown_frame is not None],
            "lever": [p.liftoff_frame for p in supports.phases if p.liftoff_frame is not None],
            "point bas": [lp.frame for lp in lows.low_points],
        }
        _print_comparison(_manual_events(reference, cached), detected, cached, match_window_s)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="command", required=True)
    ext = sub.add_parser(
        "extract", help="poses MediaPipe d'une vidéo, mises en cache dans data/t09"
    )
    ext.add_argument("video", type=Path)
    ext.add_argument("--capture-fps", type=float, required=True, help="cadence de capture (R8)")
    ext.add_argument("--force", action="store_true")
    rej = sub.add_parser("rejeu", help="chaîne T04 → T07c sur un cache, comparée au manuel")
    rej.add_argument("npz", type=Path)
    rej.add_argument("--reference", type=Path, default=None, help="JSON de fixtures/reference/")
    rej.add_argument("--decimate", type=int, default=1, help="garde 1 image sur K (test R8)")
    rej.add_argument("--match-window-s", type=float, default=0.10)
    args = parser.parse_args(argv)
    if args.command == "extract":
        if not (math.isfinite(args.capture_fps) and args.capture_fps > 0):
            parser.error("--capture-fps doit être fini et > 0")
        return run_extract(args.video, args.capture_fps, args.force)
    if args.decimate < 1:
        parser.error("--decimate doit être >= 1")
    if not (math.isfinite(args.match_window_s) and args.match_window_s > 0):
        parser.error("--match-window-s doit être fini et > 0")
    return run_rejeu(args.npz, args.reference, args.decimate, args.match_window_s)


if __name__ == "__main__":
    sys.exit(main())
