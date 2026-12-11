"""Paramétrage interactif de la grille, de l'outil et du trait (fichier sur PC)."""

from __future__ import annotations

from .config import load_config, save_config


def _ask_float(prompt: str, current: float) -> float:
    raw = input(f"{prompt} [{current}] : ").strip()
    if not raw:
        return current
    return float(raw)


def configure(path=None) -> dict:
    cfg, path = load_config(path)
    print("Laisse la valeur vide et appuie sur Entrée pour la garder.\n")

    grid = cfg["grid"]
    print("--- Grille (chiffres / colonnes / lignes) ---")
    grid["max_columns"] = int(_ask_float("Nombre max de colonnes", grid["max_columns"]))
    grid["col_spacing_mm"] = _ask_float("Écart entre colonnes (mm)", grid["col_spacing_mm"])
    grid["row_spacing_mm"] = _ask_float("Écart entre lignes (mm)", grid["row_spacing_mm"])
    grid["origin_mm"][0] = _ask_float("Marge gauche, coin -> 1re colonne (mm)", grid["origin_mm"][0])
    grid["origin_mm"][1] = _ask_float("Marge haute, coin -> 1re ligne (mm)", grid["origin_mm"][1])
    align = input(f"Alignement right|left [{grid['alignment']}] : ").strip() or grid["alignment"]
    if align not in ("right", "left"):
        raise ValueError(f"Alignement invalide : {align!r}")
    grid["alignment"] = align

    tool = cfg["tool"]
    print("\n--- Outil / feutre ---")
    tool["tcp_offset"][0] = _ask_float("Offset outil x (mm)", tool["tcp_offset"][0])
    tool["tcp_offset"][1] = _ask_float("Offset outil y (mm)", tool["tcp_offset"][1])
    tool["tcp_offset"][2] = _ask_float("Offset outil z (mm)", tool["tcp_offset"][2])
    tool["approach_mm"] = _ask_float("Dégagement au-dessus de la feuille (mm)", tool["approach_mm"])
    tool["press_mm"] = _ask_float("Enfoncement dans la feuille (mm)", tool["press_mm"])
    tool["travel_speed"] = _ask_float("Vitesse de déplacement (m/s)", tool["travel_speed"])
    tool["draw_speed"] = _ask_float("Vitesse de tracé (m/s)", tool["draw_speed"])
    tool["accel"] = _ask_float("Accélération (m/s²)", tool["accel"])

    stroke = cfg["stroke"]
    print("\n--- Trait qui barre le chiffre ---")
    stroke["length_mm"] = _ask_float("Longueur du trait (mm)", stroke["length_mm"])
    stroke["angle_deg"] = _ask_float("Angle du trait (deg : 0 horiz., 90 vert., 45 diag.)", stroke["angle_deg"])

    save_config(path, cfg)
    print(f"\nConfiguration enregistrée dans {path}")
    return cfg
