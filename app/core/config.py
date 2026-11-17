"""Configuration centrale du projet.

Tous les chemins et constantes partagées sont définis ici afin que les deux
phases (entraînement / mise en prod) s'appuient sur une source de vérité unique.
"""

from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Chemins de base
# ---------------------------------------------------------------------------
# app/core/config.py  ->  parents[0] = app/core, parents[1] = app, parents[2] = racine projet
BASE_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = BASE_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
STATIC_DIR = BASE_DIR / "app" / "static"
CONFIG_DIR = BASE_DIR / "config"

# Sous-dossiers créés dans chaque projet.
PROJECT_SUBDIRS = {
    "raw": "raw",           # vidéos enregistrées
    "frames": "frames",     # frames échantillonnées à annoter (Make-Sense)
    "labels": "labels",     # annotations YOLO importées (Make-Sense)
    "dataset": "dataset",   # dataset prêt pour l'entraînement (Colab)
    "autolabel": "autolabel",  # prédictions du modèle à relire (Make-Sense)
    "runs": "runs",         # poids de modèles (.pt / .onnx)
}

# ---------------------------------------------------------------------------
# Classes d'objets (les deux AGV, distingués par leur marqueur)
# ---------------------------------------------------------------------------
# L'ordre est figé : c'est celui attendu par YOLO et par Make-Sense.
CLASS_NAMES = ["agv_croix", "agv_carre"]
CLASS_ID = {name: idx for idx, name in enumerate(CLASS_NAMES)}

# ---------------------------------------------------------------------------
# Valeurs par défaut
# ---------------------------------------------------------------------------
DEFAULT_WEBCAM_INDEX = 0
DEFAULT_FPS = 24
DEFAULT_FRAME_INTERVAL = 12     # on garde 1 frame sur N (pour l'échantillonnage)
DEFAULT_DEDUP_THRESHOLD = 0.02  # écart moyen normalisé sous lequel on considère deux frames identiques
DEFAULT_CONFIDENCE = 0.35       # seuil de confiance pour l'auto-annotation

# Extensions d'images reconnues lors de l'import des annotations Make-Sense.
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


def ensure_dirs() -> None:
    """Crée les répertoires de travail de base s'ils n'existent pas."""
    for directory in (DATA_DIR, PROJECTS_DIR, CONFIG_DIR):
        directory.mkdir(parents=True, exist_ok=True)
