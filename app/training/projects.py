"""Gestion des projets : création, listage, chemins et sous-dossiers.

Un « projet » est un dossier autonome sous ``data/projects/<nom>`` qui contient
toutes les données d'une boucle d'entraînement (vidéo, frames, labels, dataset).
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from app.core.config import PROJECTS_DIR, PROJECT_SUBDIRS, IMAGE_EXTENSIONS


def sanitize_name(name: str) -> str:
    """Normalise un nom de projet en identifiant sûr (pas de traversée de dossier)."""
    name = name.strip().lower()
    name = re.sub(r"[^a-z0-9_-]+", "_", name)
    name = name.strip("._")
    return name or "projet"


def project_dir(name: str) -> Path:
    """Retourne le chemin du projet (sans le créer)."""
    return PROJECTS_DIR / sanitize_name(name)


def create_project(name: str) -> Path:
    """Crée un projet et tous ses sous-dossiers. Lève une erreur s'il existe déjà."""
    directory = project_dir(name)
    if directory.exists():
        raise FileExistsError(f"Le projet '{sanitize_name(name)}' existe déjà.")
    for sub in PROJECT_SUBDIRS.values():
        (directory / sub).mkdir(parents=True, exist_ok=True)
    return directory


def delete_project(name: str) -> None:
    """Supprime entièrement un projet (et toutes ses données)."""
    directory = project_dir(name)
    if directory.exists():
        shutil.rmtree(directory)


def list_projects() -> list[str]:
    """Liste les projets existants, triés par nom."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.name for p in PROJECTS_DIR.iterdir() if p.is_dir())


def project_info(name: str) -> dict:
    """Résumé de l'état d'un projet (nombre de frames, de labels, présence vidéo)."""
    directory = project_dir(name)
    if not directory.exists():
        raise FileNotFoundError(f"Projet '{name}' introuvable.")

    raw_dir = directory / PROJECT_SUBDIRS["raw"]
    frames_dir = directory / PROJECT_SUBDIRS["frames"]
    labels_dir = directory / PROJECT_SUBDIRS["labels"]

    frame_count = sum(1 for f in frames_dir.glob("*") if f.suffix.lower() in IMAGE_EXTENSIONS) \
        if frames_dir.exists() else 0
    label_count = sum(1 for f in labels_dir.glob("*.txt")) if labels_dir.exists() else 0
    has_video = any(f.suffix.lower() in (".mp4", ".avi", ".mov", ".mkv", ".webm") for f in raw_dir.iterdir()) \
        if raw_dir.exists() else False

    return {
        "name": directory.name,
        "dir": str(directory),
        "has_video": has_video,
        "frame_count": frame_count,
        "label_count": label_count,
    }
