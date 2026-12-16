"""Réception d'une vidéo envoyée (T10) : règle R7 et sécurité du cadrage §8.

- Le fichier est copié par blocs sous un nom généré (`video.mp4` ou `video.mov`), jamais sous le
  nom envoyé : pas de chemin piégé.
- 413 au-delà de la taille maximale ; 415 si ce n'est pas un conteneur MP4 ou MOV, ou si OpenCV
  ne décode pas la première image (lecture d'essai) ; 413 au-delà de 30 s réelles (R7, mesurées
  avec la cadence déclarée, R8).
"""

from pathlib import Path

import cv2
from fastapi import UploadFile
from fastapi.concurrency import run_in_threadpool

from hammer.video import VideoError, VideoInfo, read_video_info

CHUNK_BYTES = 1024 * 1024
STORED_NAMES = {".mp4": "video.mp4", ".mov": "video.mov"}
# Premières boîtes possibles d'un fichier ISO BMFF (MP4) ou QuickTime (MOV), octets 4 à 8.
_CONTAINER_BOXES = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot"}
UNSUPPORTED = "Format non supporté (MP4 ou MOV)"


class UploadRejected(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def stored_name(filename: str | None) -> str:
    """Nom de stockage d'après l'extension envoyée ; le reste du nom est ignoré."""
    suffix = Path(filename or "").suffix.lower()
    if suffix not in STORED_NAMES:
        raise UploadRejected(415, UNSUPPORTED)
    return STORED_NAMES[suffix]


async def save_upload(upload: UploadFile, dest: Path, max_bytes: int) -> None:
    """Copie le flux dans `dest` ; 413 dès que `max_bytes` est dépassé, 415 si l'en-tête n'est
    pas celui d'un conteneur MP4 ou MOV. L'appelant supprime le dossier en cas de refus."""
    written = 0
    with dest.open("wb") as out:
        while chunk := await upload.read(CHUNK_BYTES):
            if written == 0 and chunk[4:8] not in _CONTAINER_BOXES:
                raise UploadRejected(415, UNSUPPORTED)
            written += len(chunk)
            if written > max_bytes:
                limit_mb = max_bytes / (1024 * 1024)
                raise UploadRejected(413, f"Fichier trop lourd (au plus {limit_mb:g} Mo)")
            await run_in_threadpool(out.write, chunk)  # pas d'écriture bloquante dans la boucle
    if written == 0:
        raise UploadRejected(415, UNSUPPORTED)


def _decodes_first_frame(path: Path) -> bool:
    capture = cv2.VideoCapture(str(path))
    try:
        ok, _frame = capture.read()
        return bool(ok)
    finally:
        capture.release()


def check_video(path: Path, capture_fps: float, max_real_duration_s: float) -> VideoInfo:
    """Lecture d'essai (415) puis durée réelle (413)."""
    try:
        info = read_video_info(path, capture_fps)
    except VideoError as exc:
        raise UploadRejected(415, UNSUPPORTED) from exc
    if not _decodes_first_frame(path):
        raise UploadRejected(415, UNSUPPORTED)
    real = info.real_duration_s
    if real is not None and real > max_real_duration_s:
        raise UploadRejected(
            413,
            f"Vidéo trop longue : {real:.1f} s réelles à {capture_fps:g} i/s"
            f" (au plus {max_real_duration_s:g} s)",
        )
    return info
