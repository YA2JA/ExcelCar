"""Auto-annotation : faire tourner un modèle YOLO sur une vidéo.

Produit un ensemble ``autolabel/images`` + ``autolabel/labels`` (format YOLO)
que l'on peut rouvrir dans Make-Sense pour relecture/correction.

Ultralytics est importé à la volée : le reste de l'application (enregistrement,
extraction, import) fonctionne même s'il n'est pas installé.
"""

from __future__ import annotations

from pathlib import Path

import cv2

from app.core.config import DEFAULT_DEDUP_THRESHOLD
from app.training.frames import SamplingStats, iter_sampled_frames
from app.training.labels_io import YoloBox, write_yolo_label


def autolabel_video(
    model_path: str | Path,
    video_path: str | Path,
    output_dir: str | Path,
    interval: int = 12,
    conf: float = 0.35,
    dedup_threshold: float = DEFAULT_DEDUP_THRESHOLD,
) -> dict:
    """Applique le modèle sur la vidéo et exporte les prédictions à relire.

    Seules les frames contenant au moins une détection sont exportées.
    """
    try:
        from ultralytics import YOLO  # import tardif : dépendance lourde
    except ImportError as exc:
        raise RuntimeError(
            "Ultralytics n'est pas installé. Installez-le avec : uv sync --extra autolabel"
        ) from exc

    model = YOLO(str(model_path))
    output_dir = Path(output_dir)
    out_images = output_dir / "images"
    out_labels = output_dir / "labels"
    out_images.mkdir(parents=True, exist_ok=True)
    out_labels.mkdir(parents=True, exist_ok=True)

    stats = SamplingStats()
    annotated = 0

    for index, frame in iter_sampled_frames(video_path, interval, dedup_threshold, stats):
        results = model.predict(frame, conf=conf, verbose=False)
        boxes: list[YoloBox] = []
        for result in results:
            if result.boxes is None or len(result.boxes) == 0:
                continue
            xyxy = result.boxes.xyxyn.cpu().numpy()          # (N, 4) normalisé 0..1
            classes = result.boxes.cls.cpu().numpy().astype(int)
            for cls, (x1, y1, x2, y2) in zip(classes, xyxy):
                xc = (x1 + x2) / 2
                yc = (y1 + y2) / 2
                w = x2 - x1
                h = y2 - y1
                boxes.append((int(cls), float(xc), float(yc), float(w), float(h)))

        if boxes:
            stem = f"frame_{index:06d}"
            cv2.imwrite(str(out_images / f"{stem}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
            write_yolo_label(out_labels / f"{stem}.txt", boxes)
            annotated += 1

    return {
        "sampled_frames": stats.kept,
        "annotated_frames": annotated,
        "output_dir": str(output_dir),
    }
