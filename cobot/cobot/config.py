"""Chargement / sauvegarde de la configuration (fichier JSON éditable sur le PC).

Toutes les *longueurs* sont en **millimètres** dans le fichier de config
(plus lisibles pour un humain). Les *rotations* (rx, ry, rz) sont en
**radians**, comme en URScript (vecteur de rotation axe-angle).

L'adresse IP du cobot est lue dans la variable d'environnement ``cobot_ip``
(``COBOT_IP`` en secours). Elle peut être surchargée par ``--ip``.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
REPO_ROOT = _PKG_DIR.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "sheet.json"

DEFAULT_CONFIG: dict = {
    "robot": {
        "script_port": 30002,      # interface URScript (client secondaire)
        "dashboard_port": 29999,   # Dashboard Server (état / attente de fin)
        "realtime_port": 30003,    # Realtime (lecture de la pose, connexion initiée par le PC)
        # Points de passage optionnels (poses dans le repère de base du robot).
        #   - [x, y, z] en mm  -> orientation = feutre perpendiculaire à la feuille
        #   - [x, y, z, rx, ry, rz] (mm + radians) -> orientation explicite
        # "waypoints_before" : parcourus à l'arrivée, AVANT de tracer.
        # "waypoints_after"  : parcourus APRÈS la fin du tracé (repli / sortie).
        "waypoints_before": [],
        "waypoints_after": [],
    },
    "sheet": {
        # 3 coins de la feuille, vus depuis le robot, dans l'ordre :
        #   top_left (haut-gauche), top_right (haut-droit), bottom_left (bas-gauche).
        # Coordonnées [x, y, z] en mm dans le repère de base du robot.
        "corners": {
            "top_left": [0.0, 0.0, 0.0],
            "top_right": [0.0, 0.0, 0.0],
            "bottom_left": [0.0, 0.0, 0.0],
        },
        # Côté d'où le cobot s'approche de la feuille :
        #   "auto" (défaut) oriente la normale vers la base du robot ;
        #   +1 ou -1 pour forcer le sens.
        "normal_sign": "auto",
        # Rotation de l'outil [rx, ry, rz] en radians, capturée pendant l'apprentissage
        # des coins. Utilisée uniquement si orientation_mode = "taught".
        "tool_rotation": None,
        # Orientation du feutre :
        #   "taught"        (défaut) : utilise la rotation capturée au PREMIER point enseigné (tool_rotation) ;
        #   "perpendicular" : calculée pour être exactement perpendiculaire à la feuille.
        "orientation_mode": "taught",
    },
    "grid": {
        "max_columns": 3,          # nombre de colonnes de chiffres sur la feuille
        "alignment": "left",       # "left" : premier chiffre à gauche | "right" : unités à droite
        "col_spacing_mm": 25.0,    # écart horizontal entre deux colonnes
        "row_spacing_mm": 18.0,    # écart vertical entre deux lignes
        "origin_mm": [0.0, 0.0],   # décalage [x, y] du coin haut-gauche vers le centre de la cellule (0,0)
        # Correspondance chiffre -> ligne (index 0 = ligne du haut).
        "digit_row": {
            "1": 0, "2": 1, "3": 2, "4": 3, "5": 4,
            "6": 5, "7": 6, "8": 7, "9": 8,
        },
    },
    "tool": {
        # DÉPRÉCIÉ : le tracé n'appelle plus set_tcp (il utilise le TCP du pendant,
        # identique à celui de l'apprentissage). Conservé à titre informatif.
        "tcp_offset": [0.0, 0.0, 100.0, 0.0, 0.0, 0.0],
        "approach_mm": 15.0,       # dégagement au-dessus de la feuille (avant/après le trait)
        "press_mm": 0.0,           # enfoncement dans la feuille (0 = simple contact)
        "travel_speed": 0.05,      # m/s (déplacements libres et points de passage)
        "draw_speed": 0.02,        # m/s (tracé)
        "accel": 0.4,              # m/s²
    },
    "stroke": {
        "length_mm": 12.0,         # longueur du trait qui barre le chiffre
        "angle_deg": 45.0,         # angle dans le plan feuille : 0 = horizontal, 90 = vertical, 45 = diagonale
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    """Fusionne ``override`` sur ``base`` (les dict sont fusionnés, le reste est remplacé)."""
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def default_config() -> dict:
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path: str | Path | None = None) -> tuple[dict, Path]:
    """Charge la config (fichier fusionné sur les valeurs par défaut)."""
    path = Path(path) if path else DEFAULT_CONFIG_PATH
    if path.exists():
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        cfg = _deep_merge(DEFAULT_CONFIG, data)
    else:
        cfg = default_config()
        path.parent.mkdir(parents=True, exist_ok=True)
        save_config(path, cfg)
        print(f"[config] Fichier créé : {path}")
    return cfg, path


def save_config(path: str | Path, cfg: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def get_cobot_ip(override: str | None = None) -> str | None:
    """Retourne l'IP du cobot (``--ip`` > ``cobot_ip`` > ``COBOT_IP``), ou None."""
    if override:
        return override
    return os.environ.get("cobot_ip") or os.environ.get("COBOT_IP") or None
