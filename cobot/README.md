# Cobot UR3e — sous-programmes URScript pilotés depuis le PC

Petit projet Python (géré avec **uv**) pour piloter un cobot **UR3e** depuis un PC :
on génère des *sous-programmes* URScript que l'on envoie **à la demande** sur
l'interface URScript (port **30002**), et l'on attend la fin d'exécution via le
Dashboard Server (port **29999**).

Le premier sous-programme livré est le **compteur** : il barre chaque chiffre
d'un nombre sur une feuille verticale. Deux programmes de **paramétrage** sont
inclus (apprentissage des coins + réglage de la grille/outil/trait).

---

## 1. Installation (uv)

```bash
cd /chemin/vers/cobot
uv sync                 # crée .venv + uv.lock et installe le paquet (éditable)
```

Toute la suite se lance avec `uv run` :

```bash
uv run cobot --help
```

> Le projet n'a **aucune dépendance** (bibliothèque standard uniquement).

---

## 2. Adresse IP du cobot — variable d'environnement `cobot_ip`

Tous les scripts lisent l'IP dans la variable d'environnement **`cobot_ip`**
(`COBOT_IP` en secours). Rien n'est codé en dur.

```bash
export cobot_ip=192.168.0.104
```

En cas d'oubli, un message clair s'affiche. On peut aussi la passer à la volée :

```bash
uv run cobot check --ip 192.168.0.104
```

---

## 3. Utilisation

### 3.1 Vérifier la connexion / l'état du robot

```bash
uv run cobot check
```

Affiche `robotmode`, `safetystatus`, `programState`, `running`.

### 3.2 Paramétrer (fichier de config éditable sur le PC)

Toute la géométrie vit dans **`config/sheet.json`** (modifiable avec un éditeur
de texte sur le PC, pas besoin de toucher au pendant).

Voir la configuration actuelle :

```bash
uv run cobot show
```

Régler la grille / l'outil / le trait de façon interactive :

```bash
uv run cobot configure
```

### 3.3 Apprendre les coins de la feuille

Trois méthodes au choix :

```bash
# (Recommandé) Freedrive piloté par le BOUTON du pendant : fiable sur e-Series
uv run cobot teach --method pendant --what corners

# Freedrive lancé en URScript (freedrive_mode()) : comportement variable selon PolyScope
uv run cobot teach --method freedrive --what corners

# Saisie manuelle des coordonnées (x,y,z en mm)
uv run cobot teach --method manual --what corners
```

> **Important (e-Series)** : le freedrive se pilote avec le bouton Freedrive du
> pendant/poignet (bouton « 3 positions », pression légère maintenue). Avec la
> méthode `pendant`, c'est **vous** qui maintenez le bouton pour déplacer le
> bras ; le PC lit ensuite la pose via **Realtime (port 30003)**. C'est la
> méthode la plus fiable (elle fonctionne même sans « Remote Control »).

La pose est lue via **Realtime (30003)** (connexion ouverte par le PC → aucun
port entrant à configurer côté PC, pas de souci de pare-feu). Pour vérifier
avant d'enseigner :

```bash
uv run cobot pose          # affiche la pose actuelle (x,y,z,rx,ry,rz)
```

> **TCP** : la pose lue est celle du TCP configuré sur le pendant. Configurez
> donc le TCP du pendant sur la **pointe du feutre** (même offset que
> `tool.tcp_offset`, soit 100 mm par défaut) pour que les coins enseignés
> correspondent bien à la pointe du feutre.

Les 3 coins sont enseignés dans l'ordre, **vus depuis le robot** :
1. `top_left` (haut-gauche)
2. `top_right` (haut-droit)
3. `bottom_left` (bas-gauche)

### 3.4 Barrer un nombre (le compteur)

```bash
# Toujours commencer par un dry-run pour vérifier les poses sans bouger le robot
uv run cobot counter 123 --dry-run

# Puis exécution réelle
uv run cobot counter 123
```

`123` est décomposé en `[1, 2, 3]` → 3 colonnes ; le cobot barre « 1 » en
colonne 1 (ligne 1), « 2 » en colonne 2 (ligne 2), « 3 » en colonne 3 (ligne 3).
La **ligne** dépend de la **valeur** du chiffre (`grid.digit_row`) : « 333 »
barrerait les trois « 3 » sur la même ligne. Disposition entièrement paramétrable.

---

## 4. Points de passage (à l'arrivée et après la fin)

On peut ajouter des points de passage que le cobot parcourt **avant** de tracer
(`waypoints_before`) et **après** avoir fini (`waypoints_after`).

- **Depuis le fichier `config/sheet.json`** : éditer `robot.waypoints_before`
  et `robot.waypoints_after`.
  Chaque point est soit `[x, y, z]` (mm, orientation = feutre perpendiculaire à
  la feuille), soit `[x, y, z, rx, ry, rz]` (mm + radians, orientation explicite).

- **Par apprentissage** :

```bash
uv run cobot teach --what before --method pendant   # un point de passage avant (freedrive pendant)
uv run cobot teach --what after  --method manual    # un point de passage après, au clavier
```

Les points sont parcourus dans l'ordre de la liste.

---

## 5. Fichier de configuration — référence

Toutes les **longueurs** sont en **mm** ; les **rotations** (`rx, ry, rz`) en
**radians** (vecteur axe-angle, comme en URScript).

| Chemin | Type | Défaut | Description |
|---|---|---|---|
| `robot.script_port` | int | 30002 | Port URScript (client secondaire) |
| `robot.dashboard_port` | int | 29999 | Port Dashboard Server |
| `robot.realtime_port` | int | 30003 | Port Realtime (lecture de la pose, connexion initiée par le PC) |
| `robot.waypoints_before` | list | `[]` | Points de passage avant le tracé |
| `robot.waypoints_after` | list | `[]` | Points de passage après le tracé |
| `sheet.corners.*` | [x,y,z] mm | `0,0,0` | 3 coins de la feuille (top_left, top_right, bottom_left) |
| `sheet.normal_sign` | `auto` / +1 / -1 | `auto` | Côté d'approche : `auto` oriente vers le robot |
| `sheet.tool_rotation` | [rx,ry,rz] rad | `null` | Rotation outil capturée au teaching (sinon perpendiculaire à la feuille) |
| `grid.max_columns` | int | 3 | Nombre de colonnes de chiffres sur la feuille |
| `grid.alignment` | str | `right` | `right` (unités à droite) ou `left` |
| `grid.col_spacing_mm` | float | 25 | Écart horizontal entre colonnes |
| `grid.row_spacing_mm` | float | 18 | Écart vertical entre lignes |
| `grid.origin_mm` | [x,y] mm | `0,0` | Décalage coin haut-gauche → centre de la cellule (0,0) |
| `grid.digit_row` | dict | 1→0 … 9→8 | Correspondance chiffre → ligne (0 = haut) |
| `tool.tcp_offset` | [x,y,z,rx,ry,rz] | `0,0,100,0,0,0` | Offset pointe du feutre / bride (mm + rad) |
| `tool.approach_mm` | float | 15 | Dégagement au-dessus de la feuille |
| `tool.press_mm` | float | 0 | Enfoncement dans la feuille (0 = contact) |
| `tool.travel_speed` | float | 0.05 | Vitesse déplacement (m/s) |
| `tool.draw_speed` | float | 0.02 | Vitesse tracé (m/s) |
| `tool.accel` | float | 0.4 | Accélération (m/s²) |
| `stroke.length_mm` | float | 12 | Longueur du trait qui barre le chiffre |
| `stroke.angle_deg` | float | 45 | Angle du trait dans le plan feuille (0 = horiz., 90 = vert.) |

---

## 6. Prérequis côté robot (PolyScope)

- Robot allumé, **freins desserrés**, mode **RUNNING**.
- **Apprentissage des coins** : la lecture de pose se fait via **Realtime
  (30003)**, disponible dès que le réseau est configuré — aucun réglage
  particulier, et pas besoin du mode « Remote Control ».
- **Tracé du compteur** (envoi URScript sur 30002) : le robot doit être en mode
  **« Remote Control »** (vérifier avec `uv run cobot check` → « remote control:
  true »). Pour l'activer : sur le pendant, *Settings → System → Remote Control
  → Enable*, puis appuyer sur **« Remote Control »** à l'écran principal.
- **TCP** : le TCP du pendant doit correspondre à la pointe du feutre (même
  offset que `tool.tcp_offset`).
- Pour l'apprentissage freedrive : le bouton **Freedrive** du pendant/poignet
  (bouton 3 positions) doit être disponible. Avec `--method pendant`, maintenez
  ce bouton pour déplacer le bras, puis relâchez-le avant de valider la lecture.

---

## 7. Structure du projet

```
cobot/
├── pyproject.toml            # projet uv (aucune dépendance)
├── README.md
├── config/sheet.json         # configuration (coins, grille, outil, trait, waypoints)
├── examples/send_counter.py  # exemple minimal
└── cobot/                    # paquet Python
    ├── cli.py                # interface en ligne de commande
    ├── config.py             # chargement/sauvegarde config + $cobot_ip
    ├── client.py             # client URScript (30002) + Dashboard (29999)
    ├── realtime.py           # lecture de la pose via Realtime (30003)
    ├── geometry.py           # repère feuille, cellules, orientations
    ├── counter.py            # sous-programme « compteur »
    ├── teach.py              # apprentissage (freedrive + manuel)
    └── configure.py          # paramétrage interactif
```

Ajouter un futur sous-programme : créer un module dans `cobot/`, générer un
script URScript et l'envoyer via `URClient.run()` (voir `counter.py`).
