"""Point d'entrée de la ligne de commande : `uv run python -m hammer --help`.

Sous-commandes : `info` (métadonnées d'une vidéo, T01) ; `annotate` (repérage manuel image par
image, tâche 8) ; `analyze` (analyse complète et fichiers de sortie dans `data/<id>/`, T07g).
"""

import argparse
import math
import sys
from collections.abc import Sequence
from pathlib import Path

from hammer import __version__
from hammer.video import VideoError, read_video_info


def positive_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"nombre attendu, reçu {text!r}") from exc
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError(f"doit être un nombre fini > 0, reçu {text!r}")
    return value


def non_negative_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"entier attendu, reçu {text!r}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError(f"doit être >= 0, reçu {text!r}")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hammer", description=__doc__)
    parser.add_argument("--version", action="version", version=f"hammer {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMANDE")

    info = subparsers.add_parser("info", help="nombre d'images, cadence et durée d'une vidéo")
    info.add_argument("video", type=Path, help="chemin de la vidéo")
    info.add_argument(
        "--capture-fps",
        type=positive_float,
        default=None,
        metavar="N",
        help="cadence de capture réelle en images/s (ralenti) ; prime sur celle du fichier (R8)",
    )

    annotate = subparsers.add_parser(
        "annotate",
        help="lecteur image par image pour repérer poses, levers et points bas (T08, T09)",
    )
    annotate.add_argument("video", type=Path, help="chemin de la vidéo")
    annotate.add_argument(
        "--capture-fps",
        type=positive_float,
        required=True,
        metavar="N",
        help="cadence de capture réelle en images/s, pour afficher les temps (R8)",
    )
    annotate.add_argument(
        "--start", type=non_negative_int, default=0, metavar="I", help="image de départ"
    )

    analyze = subparsers.add_parser(
        "analyze",
        help="analyse complète : synthèse par tour, séries et courbes dans data/<id>/ (T07g)",
    )
    analyze.add_argument("video", type=Path, help="chemin de la vidéo")
    analyze.add_argument(
        "--capture-fps",
        type=positive_float,
        required=True,
        metavar="N",
        help="cadence de capture réelle en images/s (R8) ; sous 120 : instants « imprécis » (R9)",
    )
    analyze.add_argument(
        "--handedness",
        choices=["right", "left"],
        default="right",
        help="main forte du lanceur (gaucher : pas encore pris en charge)",
    )
    analyze.add_argument(
        "--data-dir", type=Path, default=None, metavar="DIR", help="dossier racine des résultats"
    )
    analyze.add_argument(
        "--no-cache",
        action="store_true",
        help="relancer MediaPipe même si data/t09/<vidéo>_pose.npz existe",
    )
    analyze.add_argument("--no-plots", action="store_true", help="ne pas tracer curves.png")
    return parser


def run_info(video: Path, capture_fps: float | None) -> int:
    try:
        info = read_video_info(video, capture_fps)
    except VideoError as exc:
        print(f"erreur : {exc}", file=sys.stderr)
        return 1

    print(f"images            : {info.frames}")
    print(f"cadence fichier   : {info.file_fps:g} i/s")
    print(f"durée fichier     : {info.file_duration_s:.3f} s")
    if info.capture_fps is not None and info.real_duration_s is not None:
        print(f"cadence capture   : {info.capture_fps:g} i/s")
        print(f"durée réelle      : {info.real_duration_s:.3f} s")
        if info.capture_fps != info.file_fps:
            print("(R8 : les temps utilisent la cadence de capture, pas celle du fichier)")
    return 0


def _fmt(value: object, unit: str = "") -> str:
    return "—" if value is None else f"{value}{unit}"


def run_analyze(
    video: Path,
    capture_fps: float,
    handedness: str,
    data_dir: Path | None,
    no_cache: bool,
    no_plots: bool,
) -> int:
    from hammer.analysis import DEFAULT_CACHE_DIR, DEFAULT_DATA_DIR, AnalysisError, run_analysis

    try:
        run = run_analysis(
            video,
            capture_fps,
            handedness="right" if handedness == "right" else "left",
            data_dir=data_dir if data_dir is not None else DEFAULT_DATA_DIR,
            cache_dir=None if no_cache else DEFAULT_CACHE_DIR,
            plots=not no_plots,
        )
    except (VideoError, AnalysisError, OSError) as exc:  # OSError : écriture, modèle absent
        print(f"erreur : {exc}", file=sys.stderr)
        return 1

    summary = run.summary
    quality = summary["quality"]
    print(f"analyse {run.analysis_id} → {run.out_dir}")
    print(
        f"pose : {'cache' if run.from_cache else 'MediaPipe'} ; "
        f"traitement : {run.elapsed_s:.1f} s ; confiance : {quality['confidence']}"
        + (" ; instants imprécis (< 120 i/s, R9)" if quality["imprecise"] else "")
    )
    precision = quality["timingPrecisionMs"]
    print(
        f"{'tour':>4} {'T (s)':>7} {'Δ (ms)':>8} {'appui (s)':>9} {'v_max (m/s)':>11}"
        f" {'perte R (cm)':>12}  confiance"
    )
    for turn in summary["turns"]:
        print(
            f"{turn['index']:>4} {_fmt(turn['durationS']):>7} {_fmt(turn['rightFootLeadMs']):>8}"
            f" {_fmt(turn['singleSupportS']):>9} {_fmt(turn['handsSpeedMaxMps']):>11}"
            f" {_fmt(turn['radiusLossMaxCm']):>12}  "
            + ("faible" if turn["lowConfidence"] else "bonne")
        )
    print(f"(Δ à ± {precision} ms, ± 1 image, R9 ; — = non mesurable)")
    if quality["anchoring"]["mismatchedTurns"]:
        print(
            f"attention : pied levé contraire à la latéralité sur les tours "
            f"{quality['anchoring']['mismatchedTurns']} (T07h, H1)"
        )
    if not no_plots and not run.curves_written:
        print("courbes non tracées : installer l'extra `plots` (uv sync --extra plots)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "info":
        return run_info(args.video, args.capture_fps)
    if args.command == "annotate":
        from hammer.annotate import run_annotate  # import tardif : ouvre une fenêtre Qt

        return run_annotate(args.video, args.capture_fps, args.start)
    if args.command == "analyze":
        return run_analyze(
            args.video,
            args.capture_fps,
            args.handedness,
            args.data_dir,
            args.no_cache,
            args.no_plots,
        )
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
