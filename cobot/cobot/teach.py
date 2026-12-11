"""Apprentissage des coins de la feuille et des points de passage.

La pose est lue via RTDE (port 30004), connexion initiée par le PC — donc sans
port entrant à ouvrir côté PC. Trois méthodes :
- ``pendant``   : vous passez le robot en freedrive avec le BOUTON du pendant
  (méthode la plus fiable), puis Python lit la pose ;
- ``freedrive`` : Python envoie ``freedrive_mode()`` au robot (URScript) ;
- ``manual``    : saisie directe des coordonnées au clavier (mm, rotations en rad).
"""

from __future__ import annotations

from . import geometry as geo
from . import realtime
from .config import save_config

CORNER_ORDER = ["top_left", "top_right", "bottom_left"]
CORNER_LABELS = {
    "top_left": "haut-gauche",
    "top_right": "haut-droit",
    "bottom_left": "bas-gauche",
}
WAYPOINT_KIND = {"before": "waypoints_before", "after": "waypoints_after"}


def _freedrive_script() -> str:
    # NB : pas de set_tcp ici : on conserve le TCP du pendant (cohérent avec la
    # méthode "pendant" et avec le tracé, qui n'appelle plus set_tcp non plus).
    return (
        'popup("Teach : deplacez le bras, puis bouton Freedrive pour valider", title="Teach", blocking=False)\n'
        "freedrive_mode()\n"
        "sleep(0.3)\n"
    )


def _ensure_ready(ur, need_running: bool) -> None:
    """Affiche l'état du robot et vérifie qu'il est contrôlable."""
    mode = ur.robot_mode()
    safety = ur.safety_status()
    print(f"État du robot : robotmode={mode}, safetystatus={safety}")
    if "NORMAL" not in safety.upper():
        raise RuntimeError(
            f"Sécurité non NORMALE ({safety}) : vérifiez qu'aucun arrêt (e-stop, protective stop) n'est actif."
        )
    if need_running and "RUNNING" not in mode.upper():
        raise RuntimeError(
            f"robotmode={mode} : le robot doit être en mode RUNNING pour cette méthode. "
            "Mettez-le en marche (freins desserrés) ou utilisez --method pendant."
        )
    if need_running and not ur.remote_control():
        raise RuntimeError(
            "Le robot n'est pas en mode Remote Control : indispensable pour la méthode freedrive "
            "(URScript sur 30002). Activez-le sur le pendant, ou utilisez --method pendant."
        )
    if not need_running and "RUNNING" not in mode.upper() and "IDLE" not in mode.upper():
        raise RuntimeError(f"robotmode={mode} : robot non prêt (attendu RUNNING ou IDLE).")


def _read_pose(ur, cfg: dict, debug: bool) -> list[float]:
    port = int(cfg["robot"].get("realtime_port", 30003))
    if debug:
        print(f"Lecture de la pose via Realtime ({ur.ip}:{port}) ...")
    return realtime.read_pose(ur.ip, port=port)


def _record_pose(ur, cfg: dict, label: str, with_freedrive: bool, debug: bool) -> list[float]:
    print(f"\n=== {label} ===")
    if with_freedrive:
        script = _freedrive_script()
        if debug:
            print(f"--- URScript envoyé ---\n{script}")
        input("Appuie sur Entrée pour envoyer freedrive_mode() au robot...")
        print(f"Envoi à {ur.ip} ...")
        ur.send_script(script)
        print("Déplace le bras à la main, puis appuie sur le bouton Freedrive pour valider.")
        input("Appuie sur Entrée une fois le bras verrouillé pour lire la pose...")
    else:
        input(
            "1) Appuie sur le bouton Freedrive du pendant, déplace le bras à la position voulue,\n"
            "2) relâche le bouton (freins re-serrés),\n"
            "3) appuie sur Entrée pour lire la pose..."
        )
    pose = _read_pose(ur, cfg, debug)
    if debug:
        print(f"Pose lue (m/rad) : {pose}")
    return pose


def _corner_mm(pose_m: list[float]) -> list[float]:
    return [round(v * 1000.0, 3) for v in pose_m[:3]]


def teach_corners_freedrive(ur, cfg: dict, path, with_freedrive: bool = False, debug: bool = False) -> dict:
    _ensure_ready(ur, need_running=with_freedrive)
    recorded: dict = {}
    for name in CORNER_ORDER:
        pose = _record_pose(ur, cfg, f"Coin {CORNER_LABELS[name]} ({name})", with_freedrive, debug)
        recorded[name] = _corner_mm(pose)
        if name == CORNER_ORDER[0]:
            cfg["sheet"]["tool_rotation"] = [round(v, 6) for v in pose[3:6]]
        print(f"Coin {CORNER_LABELS[name]} enregistré (mm) : {recorded[name]}")
    print(f"Rotation outil enregistrée (rad) : {cfg['sheet']['tool_rotation']}")
    cfg["sheet"]["corners"].update(recorded)
    save_config(path, cfg)
    print(f"\nCoins enregistrés dans {path}")
    return cfg


def teach_waypoint_freedrive(
    ur, cfg: dict, path, kind: str, with_freedrive: bool = False, debug: bool = False
) -> dict:
    _ensure_ready(ur, need_running=with_freedrive)
    key = WAYPOINT_KIND[kind]
    pose = _record_pose(ur, cfg, f"Point de passage ({kind})", with_freedrive, debug)
    wp = [round(v * 1000.0, 3) if i < 3 else round(v, 6) for i, v in enumerate(pose)]
    cfg["robot"].setdefault(key, []).append(wp)
    save_config(path, cfg)
    print(f"Point de passage ({kind}) ajouté (mm/rad) : {wp}")
    print(f"Total {key} : {len(cfg['robot'][key])}")
    return cfg


def _parse_corner(raw: str, name: str) -> list[float]:
    parts = [float(x.strip()) for x in raw.split(",")]
    if len(parts) < 3:
        raise ValueError(f"Coin {name} : attendu x,y,z en mm.")
    return parts[:3]


def teach_corners_manual(cfg: dict, path) -> dict:
    print("Saisie manuelle des coins (x,y,z en mm, dans le repère de base du robot).")
    recorded: dict = {}
    for name in CORNER_ORDER:
        raw = input(f"Coin {CORNER_LABELS[name]} ({name}) — x,y,z (mm) : ")
        recorded[name] = _parse_corner(raw, name)
    cfg["sheet"]["corners"].update(recorded)
    save_config(path, cfg)
    print(f"\nCoins enregistrés dans {path}")
    return cfg


def teach_waypoint_manual(cfg: dict, path, kind: str) -> dict:
    key = WAYPOINT_KIND[kind]
    print(
        "Point de passage (repère de base) : x,y,z en mm, puis rx,ry,rz en radians (optionnels).\n"
        "Exemple : 350, -200, 500          (orientation feutre perpendiculaire)\n"
        "        350, -200, 500, 0, 0, 0  (orientation explicite)"
    )
    raw = input("Point de passage — x,y,z[,rx,ry,rz] : ")
    parts = [float(x.strip()) for x in raw.split(",")]
    if len(parts) == 3:
        wp = parts
    elif len(parts) >= 6:
        wp = parts[:6]
    else:
        raise ValueError("Attendu 3 ou 6 valeurs.")
    cfg["robot"].setdefault(key, []).append(wp)
    save_config(path, cfg)
    print(f"Point de passage ({kind}) ajouté : {wp}")
    print(f"Total {key} : {len(cfg['robot'][key])}")
    return cfg
