"""Sous-programme « compteur » : barre chaque chiffre d'un nombre sur la feuille.

Un nombre est décomposé en chiffres. Chaque chiffre est barré :
- dans la colonne correspondant à sa position (alignement droit par défaut) ;
- sur la ligne correspondant à sa *valeur* (cf. ``grid.digit_row``).

Ainsi « 123 » barre « 1 » (colonne 1, ligne 1), « 2 » (colonne 2, ligne 2) et
« 3 » (colonne 3, ligne 3) — d'où la diagonale descendante. « 333 » barrerait
les trois « 3 » sur la même ligne. La disposition est entièrement paramétrable.
"""

from __future__ import annotations

import copy
import math

from . import geometry as geo
from .config import load_config

# Feuille verticale de démonstration (repère de base) : utilisée uniquement
# pour l'aperçu en dry-run quand les coins ne sont pas encore enseignés.
DEMO_CORNERS = {
    "top_left": [350.0, -100.0, 400.0],
    "top_right": [350.0, 100.0, 400.0],
    "bottom_left": [350.0, -100.0, 200.0],
}


def corners_taught(corners: dict) -> bool:
    return any(c != [0.0, 0.0, 0.0] for c in corners.values())


def with_demo_corners(cfg: dict) -> dict:
    """Copie de la config avec des coins de démonstration (pour l'aperçu)."""
    cfg2 = copy.deepcopy(cfg)
    cfg2["sheet"]["corners"] = copy.deepcopy(DEMO_CORNERS)
    return cfg2


def _waypoint_pose(wp, rv: list[float]) -> list[float]:
    """Convertit un point de passage en pose [x, y, z, rx, ry, rz] (m/rad).

    - [x, y, z] (mm)          -> orientation par défaut (feutre perpendiculaire) ;
    - [x, y, z, rx, ry, rz]   -> orientation explicite (mm + radians).
    """
    if len(wp) >= 6:
        return [geo.to_m(wp[0]), geo.to_m(wp[1]), geo.to_m(wp[2]), wp[3], wp[4], wp[5]]
    if len(wp) == 3:
        return [geo.to_m(wp[0]), geo.to_m(wp[1]), geo.to_m(wp[2])] + list(rv)
    raise ValueError(f"Point de passage invalide (attendu 3 ou 6 valeurs) : {wp!r}")


def fmt_pose(pose: list[float]) -> str:
    return "p[" + ", ".join(f"{v:.6f}" for v in pose) + "]"


def plan_number(cfg: dict, number: str):
    """Calcule le repère et la liste des cellules (avec poses) à barrer."""
    frame = geo.build_frame(cfg["sheet"]["corners"])
    grid = cfg["grid"]
    out = geo.outward(frame, cfg["sheet"]["normal_sign"])

    digits = list(number.strip())
    if not digits:
        raise ValueError("Nombre vide.")
    bad = [d for d in digits if str(d) not in grid["digit_row"]]
    if bad:
        raise ValueError(f"Chiffre(s) non prévu(s) dans la grille (digit_row) : {bad}")

    max_cols = int(grid["max_columns"])
    if len(digits) > max_cols:
        raise ValueError(f"Trop de chiffres ({len(digits)}) pour {max_cols} colonnes.")

    if grid["alignment"] == "right":
        start_col = max_cols - len(digits)
    elif grid["alignment"] == "left":
        start_col = 0
    else:
        raise ValueError(f"alignment inconnu : {grid['alignment']!r} (attendu 'right' ou 'left')")

    stroke_len = geo.to_m(cfg["stroke"]["length_mm"])
    angle = math.radians(cfg["stroke"]["angle_deg"])
    sdir = geo.unit(
        geo.add(geo.scale(frame.x, math.cos(angle)), geo.scale(frame.y, math.sin(angle)))
    )

    approach = geo.to_m(cfg["tool"]["approach_mm"])
    press = geo.to_m(cfg["tool"]["press_mm"])

    cells = []
    for i, d in enumerate(digits):
        col = start_col + i
        row = int(grid["digit_row"][str(d)])
        center = geo.cell_center(
            frame, col, row, grid["origin_mm"], grid["col_spacing_mm"], grid["row_spacing_mm"]
        )
        contact = geo.sub(center, geo.scale(out, press))
        start = geo.add(contact, geo.scale(sdir, -stroke_len / 2.0))
        end = geo.add(contact, geo.scale(sdir, stroke_len / 2.0))
        approach_pt = geo.add(center, geo.scale(out, approach))
        cells.append(
            {
                "digit": d,
                "col": col,
                "row": row,
                "center": center,
                "start": start,
                "end": end,
                "approach": approach_pt,
            }
        )

    # Orientation outil : "perpendicular" (calculée, toujours perpendiculaire) ou "taught".
    mode = str(cfg["sheet"].get("orientation_mode", "perpendicular")).lower()
    taught = cfg["sheet"].get("tool_rotation")
    if mode == "taught" and taught:
        rv = [float(v) for v in taught[:3]]
    else:
        rv = geo.rotation_vector_tool_z_to(geo.scale(out, -1.0))
    return frame, rv, cells


def build_script(cfg: dict, number: str) -> str:
    """Construit le programme URScript qui barre ``number``."""
    _, rv, cells = plan_number(cfg, number)
    tool = cfg["tool"]
    travel = tool["travel_speed"]
    draw = tool["draw_speed"]
    accel = tool["accel"]

    # NB : on n'appelle PAS set_tcp ici. On garde le TCP du pendant (le même que
    # pendant l'apprentissage) : la pointe du feutre revient ainsi exactement aux
    # points enseignés, quelle que soit la valeur exacte de l'offset du feutre.
    lines = ["def barre_nombre():"]
    # Déplacements d'approche : le PREMIER en movej (long, sûr), les suivants en
    # movel (linéaire, parallèle à la feuille -> pas de rapprochement pendant le trajet).
    for wp in cfg["robot"].get("waypoints_before", []):
        lines.append(f"  movej({fmt_pose(_waypoint_pose(wp, rv))}, a=0.5, v=0.5)")
    for i, c in enumerate(cells):
        if i == 0:
            lines.append(f"  movej({fmt_pose(c['approach'] + rv)}, a=0.5, v=0.5)")
        else:
            lines.append(f"  movel({fmt_pose(c['approach'] + rv)}, a={accel}, v={travel})")
        lines.append(f"  movel({fmt_pose(c['start'] + rv)}, a={accel}, v={draw})")
        lines.append(f"  movel({fmt_pose(c['end'] + rv)}, a={accel}, v={draw})")
        lines.append(f"  movel({fmt_pose(c['approach'] + rv)}, a={accel}, v={travel})")
    for wp in cfg["robot"].get("waypoints_after", []):
        lines.append(f"  movej({fmt_pose(_waypoint_pose(wp, rv))}, a=0.5, v=0.5)")
    lines.append("end")
    lines.append("barre_nombre()")
    return "\n".join(lines) + "\n"


def build_and_run(cfg: dict, number: str, ur, wait: bool = True, timeout: float = 60.0) -> None:
    """Envoie le programme du compteur au robot."""
    script = build_script(cfg, number)
    ur.run(script, wait=wait, timeout=timeout)


if __name__ == "__main__":  # pragma: no cover - usage rapide
    import sys

    cfg, _ = load_config()
    n = sys.argv[1] if len(sys.argv) > 1 else "123"
    print(build_script(cfg, n))
