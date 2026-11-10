"""Point d'entrée de la ligne de commande : `uv run python -m hammer --help`.

Sous-commandes : `info` (métadonnées d'une vidéo, T01) ; `analyze` arrive avec les tickets suivants.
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "info":
        return run_info(args.video, args.capture_fps)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
