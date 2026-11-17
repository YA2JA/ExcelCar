"""Extraction et échantillonnage de frames depuis une vidéo.

L'idée est de ne PAS traiter toutes les frames d'une vidéo (ex. 2 min à 24 fps =
2880 frames, très redondantes) mais de n'en garder qu'un sous-ensemble utile :

1. ``interval`` : on ne considère qu'une frame sur N ;
2. ``dedup``    : on saute une frame si elle est trop proche de la précédente
                  (détection de quasi-doublons par différence de luminance).

Le générateur :func:`iter_sampled_frames` est réutilisé à la fois pour
l'extraction manuelle et pour l'auto-annotation.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class SamplingStats:
    """Compteurs remplis pendant l'échantillonnage."""

    total_frames: int = 0
    sampled: int = 0    # frames candidates (une sur ``interval``)
    kept: int = 0       # frames réellement conservées
    skipped: int = 0    # frames échantillonnées mais rejetées (doublons)


def _luma_preview(frame: np.ndarray, size: int = 64) -> np.ndarray:
    """Réduit une frame en vignette de luminance pour comparer deux frames à bas coût."""
    small = cv2.resize(frame, (size, size), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    return gray.astype(np.float32) / 255.0


def iter_sampled_frames(
    video_path: str | Path,
    interval: int = 12,
    dedup_threshold: float = 0.02,
    stats: SamplingStats | None = None,
) -> Iterator[tuple[int, np.ndarray]]:
    """Itère sur les frames échantillonnées ``(index, frame_bgr)`` de la vidéo.

    Si ``stats`` est fourni, il est rempli avec les compteurs d'échantillonnage.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f"Impossible de lire la vidéo : {video_path}")

    interval = max(1, int(interval))
    last_preview: np.ndarray | None = None
    index = 0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if stats is not None:
                stats.total_frames = index + 1

            if index % interval == 0:
                if stats is not None:
                    stats.sampled += 1
                preview = _luma_preview(frame)
                if last_preview is not None:
                    diff = float(np.mean(np.abs(preview - last_preview)))
                    if diff < dedup_threshold:
                        if stats is not None:
                            stats.skipped += 1
                        index += 1
                        continue
                last_preview = preview
                if stats is not None:
                    stats.kept += 1
                yield index, frame

            index += 1
    finally:
        cap.release()


def extract_frames(
    video_path: str | Path,
    output_dir: str | Path,
    interval: int = 12,
    dedup_threshold: float = 0.02,
) -> dict:
    """Extrait les frames échantillonnées vers ``output_dir`` au format JPEG.

    Retourne un résumé ``{total_frames, extracted, skipped_duplicates}``.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    stats = SamplingStats()
    for index, frame in iter_sampled_frames(video_path, interval, dedup_threshold, stats):
        out_path = output_dir / f"frame_{index:06d}.jpg"
        cv2.imwrite(str(out_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])

    return {
        "total_frames": stats.total_frames,
        "extracted": stats.kept,
        "skipped_duplicates": stats.skipped,
    }
