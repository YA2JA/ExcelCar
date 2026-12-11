"""Géométrie : repère de la feuille, positions des cellules, orientations outil."""

from __future__ import annotations

import math

MM = 1000.0  # facteur mm -> m


def to_m(mm: float) -> float:
    return mm / MM


def unit(v: list[float]) -> list[float]:
    n = math.sqrt(sum(c * c for c in v))
    if n < 1e-12:
        raise ValueError("Vecteur nul : coins de feuille probablement confondus.")
    return [c / n for c in v]


def sub(a, b): return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def add(a, b): return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def scale(a, s): return [a[0] * s, a[1] * s, a[2] * s]


def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


class SheetFrame:
    """Repère orthonormé de la feuille, exprimé dans la base du robot."""

    def __init__(self, origin, x, y, normal):
        self.origin = origin  # [x, y, z] m : coin haut-gauche
        self.x = x            # unitaire vers la droite (sens des colonnes)
        self.y = y            # unitaire vers le bas (sens des lignes)
        self.normal = normal  # unitaire = cross(x, y)


def build_frame(corners_mm: dict) -> SheetFrame:
    """Construit le repère de la feuille depuis 3 coins (mm)."""
    zero = [0.0, 0.0, 0.0]
    if all(corners_mm[k] == zero for k in ("top_left", "top_right", "bottom_left")):
        raise ValueError("Coins de feuille non enseignés (tous à zéro) — lancez 'cobot teach' d'abord.")
    tl = [to_m(c) for c in corners_mm["top_left"]]
    tr = [to_m(c) for c in corners_mm["top_right"]]
    bl = [to_m(c) for c in corners_mm["bottom_left"]]
    x = unit(sub(tr, tl))
    y = unit(sub(bl, tl))
    n = unit(cross(x, y))
    return SheetFrame(tl, x, y, n)


def outward(frame: SheetFrame, normal_sign) -> list[float]:
    """Direction unitaire feuille -> robot (côté d'approche).

    ``normal_sign`` : ``"auto"`` (oriente vers la base du robot, à l'origine),
    ``+1`` ou ``-1``.
    """
    if str(normal_sign).lower() == "auto":
        toward_robot = scale(frame.origin, -1.0)  # la base du robot est à l'origine
        s = 1.0 if dot(frame.normal, toward_robot) > 0 else -1.0
        return scale(frame.normal, s)
    return scale(frame.normal, float(normal_sign))


def _dist(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def sheet_dimensions_mm(corners_mm: dict) -> tuple[float, float]:
    """Largeur (top_left→top_right) et hauteur (top_left→bottom_left) de la feuille, en mm."""
    tl = corners_mm["top_left"]
    tr = corners_mm["top_right"]
    bl = corners_mm["bottom_left"]
    return _dist(tr, tl), _dist(bl, tl)


def cell_center(
    frame: SheetFrame,
    col: int,
    row: int,
    origin_mm: list[float],
    col_spacing_mm: float,
    row_spacing_mm: float,
) -> list[float]:
    """Centre de la cellule (col, row) dans la base du robot, en mètres."""
    ox = to_m(origin_mm[0]) + col * to_m(col_spacing_mm)
    oy = to_m(origin_mm[1]) + row * to_m(row_spacing_mm)
    p = add(frame.origin, scale(frame.x, ox))
    return add(p, scale(frame.y, oy))


def rotation_vector_tool_z_to(direction: list[float]) -> list[float]:
    """Vecteur de rotation (axe-angle) qui aligne l'axe Z outil sur ``direction``."""
    z = [0.0, 0.0, 1.0]
    d = unit(direction)
    c = dot(z, d)
    if c > 1.0 - 1e-9:
        return [0.0, 0.0, 0.0]
    if c < -1.0 + 1e-9:
        return [math.pi, 0.0, 0.0]
    axis = unit(cross(z, d))
    angle = math.acos(max(-1.0, min(1.0, c)))
    return scale(axis, angle)
