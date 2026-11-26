from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def compute_smart_crop_x(
    *,
    source_w: int,
    source_h: int,
    target_aspect: float = 9 / 16,
    center_x: float | None = None,
) -> int:
    """Compute clamped horizontal crop offset X for converting landscape video to 9:16."""
    if source_w <= 0 or source_h <= 0:
        return 0
    crop_w = min(source_w, max(2, int(round(source_h * target_aspect))))
    if center_x is None:
        center_x = source_w / 2.0
    x = int(round(center_x - crop_w / 2.0))
    return max(0, min(source_w - crop_w, x))


def track_subject_x_positions(
    video_path: Path | str,
    *,
    start_time: float,
    end_time: float,
    sample_fps: float = 2.0,
) -> list[float]:
    """Estimate smooth horizontal focal centers (face or motion saliency) across a clip window."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return []

    face_cascade = None
    cascade_cls = getattr(cv2, "CascadeClassifier", None)
    cv_data = getattr(cv2, "data", None)
    if cascade_cls is not None and cv_data is not None and hasattr(cv_data, "haarcascades"):
        cascade_path = str(Path(cv_data.haarcascades) / "haarcascade_frontalface_default.xml")
        if Path(cascade_path).exists():
            candidate = cascade_cls(cascade_path)
            if not candidate.empty():
                face_cascade = candidate

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        width = float(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1280.0)
        start_frame = max(0, int(start_time * fps))
        end_frame = max(start_frame + 1, int(end_time * fps))
        step = max(1, int(round(fps / max(0.5, sample_fps))))

        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        centers: list[float] = []
        prev_gray: np.ndarray | None = None
        last_center = width / 2.0

        for frame_idx in range(start_frame, end_frame):
            ret, frame = cap.read()
            if not ret:
                break
            if (frame_idx - start_frame) % step != 0:
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            detected_x: float | None = None

            if face_cascade is not None:
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=4, minSize=(40, 40))
                if len(faces) > 0:
                    # Pick largest face
                    x, _y, w, _h = max(faces, key=lambda f: f[2] * f[3])
                    detected_x = float(x + w / 2.0)

            if detected_x is None and prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                col_energy = np.mean(diff, axis=0)
                if float(np.max(col_energy)) > 4.0:
                    detected_x = float(np.argmax(col_energy))

            if detected_x is None:
                # Spatial gradient saliency (focus on active/detailed horizontal region)
                gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
                col_sal = np.mean(np.abs(gx), axis=0)
                if float(np.max(col_sal)) > 5.0:
                    detected_x = float(np.argmax(col_sal))

            prev_gray = gray
            if detected_x is None:
                detected_x = last_center

            # Exponential moving average for smooth camera panning
            smoothed = 0.7 * last_center + 0.3 * detected_x
            last_center = smoothed
            centers.append(round(smoothed, 2))

        return centers if centers else [width / 2.0]
    finally:
        cap.release()
