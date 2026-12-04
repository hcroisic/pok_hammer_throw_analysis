import statistics
import time
from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

# Ancrage sur la racine du dépôt (apps/api/scripts/spike_pose.py -> parents[3])
REPO_ROOT = Path(__file__).resolve().parents[3]
VIDEO_IN = REPO_ROOT / "data/videos/tokyo2020-qualif.mp4"
VIDEO_OUT = REPO_ROOT / "data/videos/tokyo2020-qualif_squelette.mp4"
MODEL_PATH = REPO_ROOT / "data/models/pose_landmarker_heavy.task"
CAPTURE_FPS = 25.0
VISIBILITY_THRESHOLD = 0.5

LANDMARK_NAMES = {
    15: "poignet_G",
    16: "poignet_D",
    27: "cheville_G",
    28: "cheville_D",
    29: "talon_G",
    30: "talon_D",
    31: "pointe_G",
    32: "pointe_D",
}

# Couleurs BGR : gauche athlète = cyan/bleu, droite athlète = rouge-orange, tronc = blanc
COLOR_LEFT = (255, 190, 0)
COLOR_RIGHT = (0, 70, 255)
COLOR_CENTER = (230, 230, 230)

LEFT_JOINTS = {11, 13, 15, 23, 25, 27, 29, 31}
RIGHT_JOINTS = {12, 14, 16, 24, 26, 28, 30, 32}

SKELETON_SEGMENTS: list[tuple[int, int, tuple[int, int, int]]] = [
    # Tronc
    (11, 12, COLOR_CENTER),
    (23, 24, COLOR_CENTER),
    (11, 23, COLOR_LEFT),
    (12, 24, COLOR_RIGHT),
    # Bras gauche (athlète)
    (11, 13, COLOR_LEFT),
    (13, 15, COLOR_LEFT),
    # Bras droit (athlète)
    (12, 14, COLOR_RIGHT),
    (14, 16, COLOR_RIGHT),
    # Jambe + pied gauches (athlète)
    (23, 25, COLOR_LEFT),
    (25, 27, COLOR_LEFT),
    (27, 29, COLOR_LEFT),
    (29, 31, COLOR_LEFT),
    (27, 31, COLOR_LEFT),
    # Jambe + pied droits (athlète)
    (24, 26, COLOR_RIGHT),
    (26, 28, COLOR_RIGHT),
    (28, 30, COLOR_RIGHT),
    (30, 32, COLOR_RIGHT),
    (28, 32, COLOR_RIGHT),
]

LABELED_JOINTS = {
    15: ("pG", COLOR_LEFT),
    16: ("pD", COLOR_RIGHT),
    27: ("cG", COLOR_LEFT),
    28: ("cD", COLOR_RIGHT),
}


def draw_pose_overlay(
    frame_bgr: Any,
    landmarks: list[Any],
    frame_idx: int,
    fps: float,
) -> None:
    h, w = frame_bgr.shape[:2]

    def to_px(idx: int) -> tuple[int, int]:
        lm = landmarks[idx]
        return int(round(lm.x * w)), int(round(lm.y * h))

    # 1. Segments du squelette
    for idx_a, idx_b, color in SKELETON_SEGMENTS:
        pt_a = to_px(idx_a)
        pt_b = to_px(idx_b)
        both_visible = (
            landmarks[idx_a].visibility >= VISIBILITY_THRESHOLD
            and landmarks[idx_b].visibility >= VISIBILITY_THRESHOLD
        )
        thickness = 3 if both_visible else 1
        cv2.line(frame_bgr, pt_a, pt_b, color, thickness, lineType=cv2.LINE_AA)

    # 2. Articulations : disque plein si visibility >= 0.5, cercle creux sinon
    for idx in LEFT_JOINTS | RIGHT_JOINTS:
        pt = to_px(idx)
        color = COLOR_LEFT if idx in LEFT_JOINTS else COLOR_RIGHT
        is_vis = landmarks[idx].visibility >= VISIBILITY_THRESHOLD
        radius = 6 if idx in LABELED_JOINTS else 4
        cv2.circle(
            frame_bgr,
            pt,
            radius,
            color,
            -1 if is_vis else 2,
            lineType=cv2.LINE_AA,
        )

    # 3. Étiquettes G/D sur poignets et chevilles
    for idx, (tag, color) in LABELED_JOINTS.items():
        x, y = to_px(idx)
        cv2.putText(
            frame_bgr,
            tag,
            (x + 7, y - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            2,
            lineType=cv2.LINE_AA,
        )

    # 4. Bandeau repère temporel + légende couleur
    hud = (
        f"img #{frame_idx:03d} | t={frame_idx / fps:.2f}s | "
        "BLEU=Gauche athlete  ROUGE=Droite athlete"
    )
    cv2.rectangle(frame_bgr, (8, 8), (690, 36), (20, 20, 20), -1)
    cv2.putText(
        frame_bgr,
        hud,
        (14, 27),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (245, 245, 245),
        1,
        lineType=cv2.LINE_AA,
    )


def main() -> None:
    if not VIDEO_IN.exists():
        raise FileNotFoundError(f"Vidéo introuvable : {VIDEO_IN}")
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"Modèle introuvable : {MODEL_PATH}")

    cap = cv2.VideoCapture(str(VIDEO_IN))
    if not cap.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir {VIDEO_IN}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    container_fps = cap.get(cv2.CAP_PROP_FPS)
    print(
        f"Cadence conteneur : {container_fps:.2f} i/s | "
        f"CAPTURE_FPS (réf. R8) : {CAPTURE_FPS:.2f} i/s"
    )
    if abs(container_fps - CAPTURE_FPS) > 0.1:
        print(
            f"⚠️  Écart de cadence détecté ({container_fps:.2f} vs "
            f"{CAPTURE_FPS:.2f} i/s) — ralenti probable."
        )

    writer = cv2.VideoWriter(
        str(VIDEO_OUT),
        cv2.VideoWriter_fourcc(*"mp4v"),
        CAPTURE_FPS,
        (width, height),
    )
    if not writer.isOpened():
        cap.release()
        raise RuntimeError(f"Impossible d'ouvrir VideoWriter pour {VIDEO_OUT}")

    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
    )

    frame_idx = 0
    detected_frames = 0
    both_wrists_vis = 0
    any_wrist_vis = 0
    inference_times_ms: list[float] = []
    visible_counts = {idx: 0 for idx in LANDMARK_NAMES}

    with vision.PoseLandmarker.create_from_options(options) as landmarker:
        while True:
            ok, frame_bgr = cap.read()
            if not ok:
                break

            timestamp_ms = round(frame_idx * 1000.0 / CAPTURE_FPS)

            t0 = time.perf_counter()
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
            result = landmarker.detect_for_video(mp_image, timestamp_ms)
            dt_ms = (time.perf_counter() - t0) * 1000.0

            inference_times_ms.append(dt_ms)

            if result.pose_landmarks:
                detected_frames += 1
                landmarks = result.pose_landmarks[0]
                for idx in LANDMARK_NAMES:
                    if landmarks[idx].visibility >= VISIBILITY_THRESHOLD:
                        visible_counts[idx] += 1

                w_left_ok = landmarks[15].visibility >= VISIBILITY_THRESHOLD
                w_right_ok = landmarks[16].visibility >= VISIBILITY_THRESHOLD
                both_wrists_vis += int(w_left_ok and w_right_ok)
                any_wrist_vis += int(w_left_ok or w_right_ok)

                draw_pose_overlay(frame_bgr, landmarks, frame_idx, CAPTURE_FPS)
            else:
                hud = f"img #{frame_idx:03d} | t={frame_idx / CAPTURE_FPS:.2f}s | AUCUNE POSE"
                cv2.rectangle(frame_bgr, (8, 8), (430, 36), (20, 20, 20), -1)
                cv2.putText(
                    frame_bgr,
                    hud,
                    (14, 27),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.52,
                    (0, 200, 255),
                    1,
                    lineType=cv2.LINE_AA,
                )

            writer.write(frame_bgr)
            frame_idx += 1

    cap.release()
    writer.release()

    if frame_idx == 0:
        raise RuntimeError("Aucune image lue dans la vidéo.")

    steady_times = (
        inference_times_ms[1:] if len(inference_times_ms) > 1 else inference_times_ms
    )
    p95_ms = (
        statistics.quantiles(steady_times, n=20)[18]
        if len(steady_times) >= 2
        else steady_times[0]
    )
    indexed_steady = [(i, t) for i, t in enumerate(inference_times_ms) if i >= 1]
    slowest_frames = sorted(indexed_steady, key=lambda item: item[1], reverse=True)[:5]

    print(f"\nImages traitées        : {frame_idx}")
    print(
        f"Poses détectées        : {detected_frames}/{frame_idx} "
        f"({100.0 * detected_frames / frame_idx:.1f} %)"
    )
    print(f"Temps image 0 (cold)   : {inference_times_ms[0]:.1f} ms")
    print(
        f"Temps médian (i >= 1)  : {statistics.median(steady_times):.1f} ms "
        "(inclut BGR->RGB)"
    )
    print(f"Temps moyen  (i >= 1)  : {statistics.mean(steady_times):.1f} ms")
    print(f"Temps p95    (i >= 1)  : {p95_ms:.1f} ms")
    print(
        "Top 5 images lentes    : "
        + ", ".join(
            f"#{i} ({i / CAPTURE_FPS:.2f}s : {t:.1f} ms)" for i, t in slowest_frames
        )
    )

    print(f"\nVisibilité >= {VISIBILITY_THRESHOLD} (sur toutes les images) :")
    for idx, name in LANDMARK_NAMES.items():
        count = visible_counts[idx]
        print(f"  [{idx:2d}] {name:<11} : {count}/{frame_idx} ({100.0 * count / frame_idx:.1f} %)")
    print(
        f"  [15&16] poignets_G_ET_D : {both_wrists_vis}/{frame_idx} "
        f"({100.0 * both_wrists_vis / frame_idx:.1f} %)"
    )
    print(
        f"  [15|16] poignets_G_OU_D : {any_wrist_vis}/{frame_idx} "
        f"({100.0 * any_wrist_vis / frame_idx:.1f} %)"
    )
    print(f"\nVidéo annotée écrite   : {VIDEO_OUT}")


if __name__ == "__main__":
    main()