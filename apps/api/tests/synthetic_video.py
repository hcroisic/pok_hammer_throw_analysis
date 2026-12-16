"""Vidéo synthétique pour les tests du front (T12) : jamais de vraie vidéo dans le dépôt.

À partir de points au format de `landmarks.json` (`points` : `[x, y]` normalisés ou `null`), écrit
une WebM VP8 de 480 × 270 que le Chromium de Playwright sait lire :
- fond uni et bonhomme gris épais aux positions des points (« l'athlète ») ;
- numéro de l'image en chiffres, et en code-barres de `BARCODE_BITS` cases en haut à gauche
  (blanc = 1, noir = 0, bit de poids fort à gauche). Les tests Playwright le relisent sur une
  capture du lecteur : la géométrie ci-dessous est recopiée dans `apps/front/e2e/syntheticVideo.ts`
  (`BARCODE`).

Appelée par `apps/front/e2e/globalSetup.ts` :
`uv run --project apps/api python -I apps/api/tests/synthetic_video.py points.json sortie.webm
--fps 29.947`. Le fichier produit va dans `apps/front/e2e/.cache/`, ignoré par git.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

WIDTH, HEIGHT = 480, 270
BARCODE_BITS = 11  # jusqu'à 2048 images
CELL = 16  # px
BARCODE_X, BARCODE_Y = 8, 8  # coin haut gauche de la 1re case
BACKGROUND = (60, 84, 52)  # BGR, vert sombre (herbe, filet)
BODY = (196, 202, 206)  # BGR, gris clair
# Membres dessinés (indices MediaPipe) : tronc, bras, jambes et pieds.
EDGES: tuple[tuple[int, int], ...] = (
    (11, 12), (11, 23), (12, 24), (23, 24),
    (11, 13), (13, 15), (12, 14), (14, 16),
    (23, 25), (25, 27), (24, 26), (26, 28),
    (27, 29), (29, 31), (27, 31), (28, 30), (30, 32), (28, 32),
)  # fmt: skip
NOSE = 0

Image = NDArray[np.uint8]


def _pixel(point: Sequence[float]) -> tuple[int, int]:
    return round(point[0] * WIDTH), round(point[1] * HEIGHT)


def _draw_barcode(image: Image, number: int) -> None:
    cv2.rectangle(
        image,
        (BARCODE_X - 3, BARCODE_Y - 3),
        (BARCODE_X + BARCODE_BITS * CELL + 2, BARCODE_Y + CELL + 2),
        (128, 128, 128),
        thickness=-1,
    )
    for k in range(BARCODE_BITS):
        bit = (number >> (BARCODE_BITS - 1 - k)) & 1
        x = BARCODE_X + k * CELL
        cv2.rectangle(
            image,
            (x, BARCODE_Y),
            (x + CELL - 1, BARCODE_Y + CELL - 1),
            (255, 255, 255) if bit else (0, 0, 0),
            thickness=-1,
        )


def read_frame_number(image: NDArray[Any]) -> int:
    """Relit le code-barres d'une image décodée (BGR) : moyenne du centre de chaque case."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    number = 0
    for k in range(BARCODE_BITS):
        cx = BARCODE_X + k * CELL + CELL // 2
        cy = BARCODE_Y + CELL // 2
        patch = gray[cy - 3 : cy + 3, cx - 3 : cx + 3]
        number = (number << 1) | int(patch.mean() > 128)
    return number


def _frame(points: Sequence[Sequence[float] | None], number: int) -> Image:
    image = np.empty((HEIGHT, WIDTH, 3), dtype=np.uint8)
    image[:] = BACKGROUND
    for a, b in EDGES:
        pa, pb = points[a], points[b]
        if pa is not None and pb is not None:
            cv2.line(image, _pixel(pa), _pixel(pb), BODY, thickness=9, lineType=cv2.LINE_AA)
    nose = points[NOSE]
    if nose is not None:
        cv2.circle(image, _pixel(nose), 13, BODY, thickness=-1, lineType=cv2.LINE_AA)
    _draw_barcode(image, number)
    cv2.putText(
        image,
        f"image {number}",
        (WIDTH - 150, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    return image


def write_synthetic_video(landmarks: dict[str, Any], dest: Path, fps: float) -> Path:
    """Écrit une image par entrée de `landmarks["points"]`, à `fps` images/s (cadence du
    fichier, `fileFps`)."""
    frames = landmarks["points"]
    if len(frames) > 2**BARCODE_BITS:
        raise ValueError(f"{len(frames)} images : trop pour un code-barres de {BARCODE_BITS} cases")
    writer = cv2.VideoWriter(str(dest), cv2.VideoWriter.fourcc(*"VP80"), fps, (WIDTH, HEIGHT))
    if not writer.isOpened():
        raise RuntimeError("OpenCV ne sait pas écrire de WebM VP8 ici")
    try:
        for number, points in enumerate(frames):
            writer.write(_frame(points, number))
    finally:
        writer.release()
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("landmarks", type=Path, help="points au format de landmarks.json")
    parser.add_argument("dest", type=Path, help="fichier .webm à écrire")
    parser.add_argument("--fps", type=float, required=True, help="cadence du fichier (fileFps)")
    args = parser.parse_args()
    landmarks = json.loads(args.landmarks.read_text(encoding="utf-8"))
    write_synthetic_video(landmarks, args.dest, args.fps)


if __name__ == "__main__":
    main()
