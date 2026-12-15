"""Annotateur image par image pour le repérage manuel des appuis (tâche 8) et des points bas
des mains (validation T09).

Hors pipeline : outil de la CLI (`hammer annotate`). La vidéo est décodée une seule fois, dans
l'ordre, pour que chaque numéro d'image soit celui que voit le pipeline (`estimate_pose` lit
aussi séquentiellement) ; le saut direct `CAP_PROP_POS_FRAMES` est imprécis sur certains codecs.
Les images sont gardées en mémoire encodées en JPEG (~50 Ko chacune) plutôt qu'en pixels bruts.

Rien n'est écrit sur disque : les événements sont imprimés dans le terminal, au format du README
de `tests/fixtures/reference/`, et l'étudiant les y recopie lui-même (vérité terrain). Les points
bas des mains (touche `b`) vont dans le champ `hand_low_points` (liste triée de numéros d'image) ;
ils n'entrent pas dans l'alternance pose / lever du pied droit.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import numpy as np

from hammer.pipeline.config import MAX_CAPTURE_FPS
from hammer.video import VideoError

EventKind = Literal["touchdown", "takeoff", "low_point"]

WINDOW_NAME = "hammer annotate"
NAV_STEPS: dict[int, int] = {ord("d"): 1, ord("a"): -1, ord("w"): 10, ord("s"): -10}
KEY_PRINT = ord("p")
KEY_TOUCHDOWN = ord("t")
KEY_TAKEOFF = ord("l")
KEY_LOW_POINT = ord("b")  # point bas des mains
KEY_UNDO = ord("u")
QUIT_KEYS = frozenset({27, ord("x")})  # Échap, x
HELP_TEXT = (
    "d/a : +1/-1   w/s : +10/-10   t : pose   l : lever   b : point bas   u : annuler"
    "   p : numero   x : quitter"
)


@dataclass(frozen=True)
class Event:
    kind: EventKind
    frame: int


def load_frames(path: Path, jpeg_quality: int = 90) -> list[bytes]:
    """Décode toute la vidéo dans l'ordre et renvoie chaque image encodée en JPEG."""
    if not path.is_file():
        raise VideoError(f"fichier introuvable : {path}")
    capture = cv2.VideoCapture(str(path))
    frames: list[bytes] = []
    try:
        if not capture.isOpened():
            raise VideoError(f"vidéo illisible : {path}")
        while True:
            ok, image = capture.read()
            if not ok:
                break
            encoded, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
            if not encoded:
                raise VideoError(f"image {len(frames)} impossible à encoder : {path}")
            frames.append(buffer.tobytes())
    finally:
        capture.release()
    if not frames:
        raise VideoError(f"aucune image lisible : {path}")
    return frames


def navigate(index: int, key: int, n_frames: int) -> int:
    """Nouvel indice après une touche de navigation, borné à [0, n_frames - 1]."""
    return min(max(index + NAV_STEPS.get(key, 0), 0), n_frames - 1)


def pair_events(events: Sequence[Event]) -> list[dict[str, int | None]]:
    """Apparie chaque pose au lever qui la suit, dans l'ordre des images.

    Un lever sans pose avant (la vidéo commence pied posé) ou une pose sans lever après (la vidéo
    finit pied posé) gardent l'autre champ à `None` (`null` en JSON). Les points bas des mains
    sont ignorés.
    """
    pairs: list[dict[str, int | None]] = []
    for event in sorted(_foot_events(events), key=lambda e: e.frame):
        if event.kind == "touchdown":
            pairs.append({"touchdown": event.frame, "takeoff": None})
        elif pairs and pairs[-1]["takeoff"] is None:
            pairs[-1]["takeoff"] = event.frame
        else:
            pairs.append({"touchdown": None, "takeoff": event.frame})
    return pairs


def _foot_events(events: Sequence[Event]) -> list[Event]:
    return [e for e in events if e.kind != "low_point"]


_LABELS: dict[EventKind, tuple[str, str]] = {
    "touchdown": ("pose", "poses"),
    "takeoff": ("lever", "levers"),
    "low_point": ("point bas", "points bas"),
}
_NOTED: dict[EventKind, str] = {"touchdown": "notée", "takeoff": "noté", "low_point": "noté"}


def find_anomalies(events: Sequence[Event]) -> list[str]:
    """Signale les doublons et ce qui casserait l'alternance pose / lever de la vérité terrain."""
    ordered = sorted(events, key=lambda e: e.frame)
    warnings: list[str] = []
    seen: set[tuple[EventKind, int]] = set()
    for event in ordered:
        if (event.kind, event.frame) in seen:
            label = f"{_LABELS[event.kind][0]} {_NOTED[event.kind]}"
            warnings.append(f"doublon : {label} deux fois à l'image {event.frame}")
        seen.add((event.kind, event.frame))
    for frame in sorted({f for kind, f in seen if kind == "touchdown"}):
        if ("takeoff", frame) in seen:
            warnings.append(f"pose et lever notés sur la même image {frame}")
    feet = _foot_events(ordered)
    for previous, current in zip(feet, feet[1:], strict=False):
        if previous.kind == current.kind and previous.frame != current.frame:
            plural = _LABELS[current.kind][1]
            warnings.append(
                f"deux {plural} de suite (images {previous.frame} et {current.frame}) :"
                " un événement manque entre les deux"
            )
    return warnings


def events_to_json(video_name: str, capture_fps: float, events: Sequence[Event]) -> str:
    """JSON de la vérité terrain (`tests/fixtures/reference/`) ; `source` reste à remplir.

    Le champ `hand_low_points` (T09) est à décrire dans le README de ce dossier.
    """
    document = {
        "video": video_name,
        "source": "",
        "capture_fps": capture_fps,
        "right_foot": pair_events(events),
        "hand_low_points": sorted({e.frame for e in events if e.kind == "low_point"}),
    }
    return json.dumps(document, ensure_ascii=False, indent=2)


_SCREEN_LABELS: dict[EventKind, str] = {
    "touchdown": "POSE",
    "takeoff": "LEVER",
    "low_point": "POINT BAS",
}


def _time_ms(index: int, capture_fps: float) -> float:
    return index * 1000.0 / capture_fps  # R8 : numéro d'image / cadence de capture


def _render(
    jpeg: bytes, index: int, n_frames: int, capture_fps: float, events: Sequence[Event]
) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise VideoError(f"image {index} impossible à décoder")
    height = image.shape[0]
    scale = max(height / 400.0, 0.6)
    thickness = max(int(round(2 * scale)), 1)

    def put(text: str, y: int, color: tuple[int, int, int], size: float) -> None:
        org = (10, y)
        cv2.putText(image, text, org, cv2.FONT_HERSHEY_SIMPLEX, size, (0, 0, 0), thickness + 3)
        cv2.putText(image, text, org, cv2.FONT_HERSHEY_SIMPLEX, size, color, thickness)

    title = f"image {index} / {n_frames - 1}   t = {_time_ms(index, capture_fps):.1f} ms"
    put(title, int(40 * scale), (255, 255, 255), 1.0 * scale)
    here = [e.kind for e in events if e.frame == index]
    if here:
        labels = " + ".join(_SCREEN_LABELS[kind] for kind in here)
        put(labels, int(80 * scale), (0, 200, 255), 1.0 * scale)
    put(HELP_TEXT, height - 10, (200, 200, 200), 0.4 * scale)
    return image


_EVENT_KEYS: dict[int, EventKind] = {
    KEY_TOUCHDOWN: "touchdown",
    KEY_TAKEOFF: "takeoff",
    KEY_LOW_POINT: "low_point",
}


def run_annotate(video: Path, capture_fps: float, start: int = 0) -> int:
    """Ouvre la fenêtre d'annotation ; imprime le JSON des événements à la fermeture."""
    if capture_fps > MAX_CAPTURE_FPS:
        print(
            f"erreur : cadence de capture {capture_fps:g} i/s > {MAX_CAPTURE_FPS:g}"
            " (faute de frappe ?)"
        )
        return 1
    try:
        print(f"lecture de {video} …", flush=True)
        frames = load_frames(video)
    except VideoError as exc:
        print(f"erreur : {exc}")
        return 1
    n_frames = len(frames)
    print(f"{n_frames} images. {HELP_TEXT}", flush=True)

    # Le Qt de opencv-contrib-python n'embarque pas de polices : il affiche des avertissements
    # « QFontDatabase » sans conséquence (le texte de l'image est dessiné par cv2.putText).
    index = min(max(start, 0), n_frames - 1)
    events: list[Event] = []
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
    try:
        while True:
            cv2.imshow(WINDOW_NAME, _render(frames[index], index, n_frames, capture_fps, events))
            key = cv2.waitKey(50)
            if key == -1:
                try:
                    visible = cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE)
                except cv2.error:
                    break  # fenêtre déjà détruite (selon la version de Qt)
                if visible < 1:
                    break  # fenêtre fermée à la souris
                continue
            key &= 0xFF
            if ord("A") <= key <= ord("Z"):
                key = key + 32  # Verr. Maj : D -> d, T -> t…
            if key in QUIT_KEYS:
                break
            if key in NAV_STEPS:
                index = navigate(index, key, n_frames)
            elif key == KEY_PRINT:
                print(f"image {index} ({_time_ms(index, capture_fps):.1f} ms)", flush=True)
            elif key in _EVENT_KEYS:
                kind = _EVENT_KEYS[key]
                events.append(Event(kind, index))
                label = _LABELS[kind][0]
                print(
                    f"{label} : image {index} ({_time_ms(index, capture_fps):.1f} ms)", flush=True
                )
            elif key == KEY_UNDO and events:
                removed = events.pop()
                print(f"annulé : {_LABELS[removed.kind][0]} image {removed.frame}", flush=True)
    finally:
        # Imprimé même après Ctrl+C ou une erreur : les annotations ne sont jamais perdues.
        cv2.destroyAllWindows()
        print(
            "\nÀ recopier dans apps/api/tests/fixtures/reference/<video>.json"
            " (champ source à remplir) :"
        )
        print(events_to_json(video.stem, capture_fps, events))
        for warning in find_anomalies(events):
            print(f"ATTENTION : {warning}")
    return 0
