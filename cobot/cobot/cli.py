"""Point d'entrée en ligne de commande (``cobot`` ou ``python -m cobot``)."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, configure, counter, geometry, realtime, teach
from .client import URClient, check_port
from .config import get_cobot_ip, load_config


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ip", help="Adresse IP du cobot (sinon variable d'environnement $cobot_ip)")
    parser.add_argument("--config", help="Fichier de config (défaut : config/sheet.json)")


def _make_client(args, cfg: dict) -> URClient:
    return URClient(
        ip=args.ip,
        script_port=cfg["robot"]["script_port"],
        dashboard_port=cfg["robot"]["dashboard_port"],
    )


def cmd_counter(args) -> int:
    cfg, _ = load_config(args.config)
    if args.dry_run:
        _dry_run_report(cfg, args.number)
        return 0
    ur = _make_client(args, cfg)
    ur.check_ready()
    print(f"Envoi du barrage du nombre {args.number!r} à {ur.ip} ...")
    counter.build_and_run(cfg, args.number, ur, timeout=args.timeout)
    print("Terminé.")
    return 0


def cmd_teach(args) -> int:
    cfg, path = load_config(args.config)
    with_freedrive = args.method == "freedrive"
    if args.what == "corners":
        if args.method == "manual":
            teach.teach_corners_manual(cfg, path)
        else:
            teach.teach_corners_freedrive(
                _make_client(args, cfg), cfg, path, with_freedrive=with_freedrive, debug=args.debug
            )
    else:  # point de passage before / after
        if args.method == "manual":
            teach.teach_waypoint_manual(cfg, path, args.what)
        else:
            teach.teach_waypoint_freedrive(
                _make_client(args, cfg), cfg, path, args.what,
                with_freedrive=with_freedrive, debug=args.debug,
            )
    return 0


def cmd_configure(args) -> int:
    configure.configure(args.config)
    return 0


def cmd_show(args) -> int:
    cfg, path = load_config(args.config)
    print(f"Config : {path}")
    ip = get_cobot_ip(args.ip)
    print(f"Adresse IP cobot : {ip or '(non définie — export cobot_ip=... ou passez --ip)'}")
    print("\n--- Contenu de la configuration ---")
    print(json.dumps(cfg, indent=2, ensure_ascii=False))

    corners = cfg["sheet"]["corners"]
    if any(c != [0.0, 0.0, 0.0] for c in corners.values()):
        try:
            frame = geometry.build_frame(corners)
            out = geometry.outward(frame, cfg["sheet"]["normal_sign"])
            width, height = geometry.sheet_dimensions_mm(corners)
            print("\n--- Repère feuille (base robot, en mètres) ---")
            print(f"origine (haut-gauche)     : {[round(v, 4) for v in frame.origin]}")
            print(f"axe x (sens des colonnes) : {[round(v, 4) for v in frame.x]}")
            print(f"axe y (sens des lignes)   : {[round(v, 4) for v in frame.y]}")
            print(f"normale (feuille->robot)  : {[round(v, 4) for v in out]}  (normal_sign={cfg['sheet']['normal_sign']!r})")

            grid = cfg["grid"]
            n_rows = len(grid["digit_row"])
            grid_w = (int(grid["max_columns"]) - 1) * float(grid["col_spacing_mm"])
            grid_h = (n_rows - 1) * float(grid["row_spacing_mm"])
            print(f"\nFeuille (mm) : largeur={width:.0f}  hauteur={height:.0f}")
            print(f"Grille  (mm) : largeur={grid_w:.0f} ({grid['max_columns']} colonnes)"
                  f"  hauteur={grid_h:.0f} ({n_rows} lignes)")
            if grid_w > width or grid_h > height:
                print("⚠️  La grille DÉPASSE la feuille : corrigez col_spacing_mm/row_spacing_mm"
                      " ou re-enseignez les coins.")
        except ValueError as exc:
            print(f"\nRepère feuille : impossible ({exc})")
    else:
        print("\n(coins non enseignés : lancez 'cobot teach' avant de tracer)")
    return 0


def cmd_check(args) -> int:
    cfg, _ = load_config(args.config)
    ur = _make_client(args, cfg)
    print(f"Connexion à {ur.ip} ...")
    print("robotmode     :", ur.dashboard("robotmode"))
    print("safetystatus  :", ur.dashboard("safetystatus"))
    print("programState  :", ur.dashboard("programState"))
    print("running       :", ur.dashboard("running"))
    print("remote control:", ur.dashboard("is in remote control"))
    print("\nPorts TCP :")
    for port, name in [(29999, "Dashboard"), (30002, "URScript"), (30003, "Realtime"), (30004, "RTDE")]:
        print(f"  {port:5d} ({name:9s}) : {check_port(ur.ip, port)}")
    return 0


def cmd_pose(args) -> int:
    cfg, _ = load_config(args.config)
    ur = _make_client(args, cfg)
    port = int(cfg["robot"].get("realtime_port", 30003))
    pose = realtime.read_pose(ur.ip, port=port)
    x, y, z, rx, ry, rz = pose
    print(f"Pose TCP (m/rad) : x={x:.4f} y={y:.4f} z={z:.4f} rx={rx:.4f} ry={ry:.4f} rz={rz:.4f}")
    print(f"Position (mm)    : x={x * 1000:.1f} y={y * 1000:.1f} z={z * 1000:.1f}")
    return 0


def _dry_run_report(cfg: dict, number: str) -> None:
    if not counter.corners_taught(cfg["sheet"]["corners"]):
        print("⚠️  Coins non enseignés : aperçu avec des coins DE DÉMONSTRATION.")
        cfg = counter.with_demo_corners(cfg)
    frame, rv, cells = counter.plan_number(cfg, number)
    out = geometry.outward(frame, cfg["sheet"]["normal_sign"])
    print("=== Mode dry-run (aucune connexion au robot) ===")
    print(f"Nombre : {number!r} -> {len(cells)} chiffre(s)")
    print(f"Normale (feuille->robot) : {[round(v, 4) for v in out]}")
    print(f"Orientation outil (rv)   : {[round(v, 4) for v in rv]}")
    print("Points de passage avant  :", cfg["robot"].get("waypoints_before"))
    print("Points de passage après  :", cfg["robot"].get("waypoints_after"))
    for c in cells:
        print(
            f"  chiffre {c['digit']!r} -> col {c['col']}, ligne {c['row']}"
            f" | centre {[round(v, 4) for v in c['center']]}"
        )
    print("\n--- URScript généré (port 30002) ---")
    print(counter.build_script(cfg, number), end="")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="cobot",
        description="Pilote un cobot UR3e depuis le PC (sous-programmes URScript à la demande).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("counter", help="Barre chaque chiffre d'un nombre sur la feuille")
    c.add_argument("number", help="Nombre à barrer (ex. : 123)")
    c.add_argument("--dry-run", action="store_true", help="Affiche le plan et le URScript sans se connecter")
    c.add_argument("--timeout", type=float, default=60.0, help="Délai max d'attente (s)")
    _add_common(c)
    c.set_defaults(func=cmd_counter)

    t = sub.add_parser("teach", help="Apprend les coins de la feuille ou un point de passage")
    t.add_argument("--method", choices=["pendant", "freedrive", "manual"], default="pendant",
                   help="pendant (freedrive via le bouton du pendant, fiable) | freedrive (URScript) | manual")
    t.add_argument("--what", choices=["corners", "before", "after"], default="corners",
                   help="corners = 3 coins ; before/after = un point de passage")
    t.add_argument("--debug", action="store_true", help="Affiche le URScript envoyé")
    _add_common(t)
    t.set_defaults(func=cmd_teach)

    g = sub.add_parser("configure", help="Paramètre grille / outil / trait (interactif)")
    _add_common(g)
    g.set_defaults(func=cmd_configure)

    s = sub.add_parser("show", help="Affiche la config et le repère feuille")
    _add_common(s)
    s.set_defaults(func=cmd_show)

    k = sub.add_parser("check", help="Vérifie la connexion et l'état du robot")
    _add_common(k)
    k.set_defaults(func=cmd_check)

    p = sub.add_parser("pose", help="Lit et affiche la pose actuelle (via Realtime 30003)")
    _add_common(p)
    p.set_defaults(func=cmd_pose)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (RuntimeError, ValueError, TimeoutError, OSError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
