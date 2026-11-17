# MES AGV Loop — Pipeline YOLO

Détection de **deux AGV** circulant sur une **ligne de production en boucle**, distingués
par leur marqueur (une **croix** pour l'un, un **carré** de scotch pour l'autre).

Le projet est découpé en deux phases :

1. **Phase entraînement** (implémentée ici) — enregistrer une vidéo webcam, échantillonner
   des frames, les annoter dans **Make-Sense**, construire un dataset, l'entraîner sur
   **Google Colab** (YOLO11n), puis **auto-annoter** de nouvelles frames pour itérer sans
   tout annoter à la main.
2. **Phase mise en prod** (à venir) — serveur d'inférence CPU (ONNX) + tracking + API REST.

> Aucune interface d'annotation n'est développée ici : **Make-Sense** est l'outil externe
> (https://www.makesense.ai), qui importe/exporte nativement le format YOLO.

---

## Prérequis

- **`uv`** (https://docs.astral.sh/uv/) — gestionnaire de paquets + de versions Python.
  Il installe automatiquement **Python 3.12** (cf. `.python-version`) pour le projet,
  donc peu importe la version installée sur la machine (y compris Python 3.14).
- Une **webcam** (USB) pour l'enregistrement.

## Installation

```bash
uv sync                       # crée .venv avec Python 3.12 + dépendances de base
uv sync --extra autolabel     # en plus : ultralytics (auto-annotation locale, installe torch)
```

> Le projet se décompose en deux niveaux : les dépendances de base (FastAPI, OpenCV,
> NumPy) suffisent pour enregistrer, extraire, importer et construire le dataset.
> L'extra `autolabel` n'est nécessaire que pour faire tourner un modèle en local
> (étape 6) — l'entraînement, lui, se fait sur Colab.

## Lancer l'interface

```bash
uv run uvicorn app.main:app --reload
```

Puis ouvrez **http://127.0.0.1:8000**.

---

## Workflow de la phase entraînement (boucle d'auto-étiquetage)

L'interface guide les 6 étapes. Chaque projet est un dossier autonome sous
`data/projects/<nom>/` :

```
raw/        vidéo enregistrée (video.mp4)
frames/     frames échantillonnées à annoter
labels/     annotations YOLO importées depuis Make-Sense
dataset/    dataset prêt pour l'entraînement (images/train, images/val, dataset.yaml)
autolabel/  prédictions du modèle à relire dans Make-Sense
runs/       poids de modèles importés (.pt / .onnx)
```

### 1. Enregistrer
Choisissez la caméra en haut de page (intégrée, USB…) — le sélecteur détecte les caméras
disponibles et leur nom. Créez un projet puis cliquez sur **▶ Démarrer** / **■ Arrêter**.
La vidéo est écrite dans `raw/video.mp4`.

### 2. Extraire les frames
**1 frame sur N** (par défaut 12) est conservée, et les quasi-doublons sont ignorés
(différence de luminance). Résultat : quelques dizaines/centaines de frames variées, pas
les 2 880 d'une vidéo de 2 min à 24 fps.

### 3. Annoter dans Make-Sense
1. Ouvrez **https://www.makesense.ai** → « Get started » → importez les images de `frames/`.
2. Créez deux labels **dans cet ordre** : `agv_croix` puis `agv_carre` (l'ordre des classes
   doit rester fixe — voir `app/core/config.py`).
3. Annotez (boîte englobant **l'AGV entier**, pas seulement le marqueur).
4. « Export annotations » → format **YOLO** → téléchargez le `.zip`.
5. Dans l'interface, **Importer les annotations** (sélectionnez ce zip).

### 4. Dataset
**Construire** génère le split `train`/`val` (80/20) et `dataset.yaml`.
**Exporter pour Colab** télécharge `dataset_colab.zip` (contient aussi `prepare_colab.py`).

### 5. Entraîner sur Colab
1. Créez un notebook Colab (runtime GPU recommandé, un T4 gratuit suffit).
2. Uploadez `dataset_colab.zip` et `colab/train.py`.
3. Cellules :

```python
!unzip -o dataset_colab.zip
!python prepare_colab.py        # adapte le chemin dans dataset.yaml
!pip install ultralytics
!python train.py --epochs 100
```

4. Téléchargez `runs/train/weights/best.pt` (et `best.onnx` pour la prod), puis
   **Importez** le `.pt` dans l'interface (étape « Modèle entraîné »).

### 6. Auto-annotation (itération)
**Lancer** fait tourner le modèle importé sur la vidéo, échantillonne les frames et
exporte les prédictions (`autolabel/images` + `autolabel/labels`) au format YOLO.
Rouvrez ces frames dans Make-Sense, **corrigez** les prédictions, ré-exportez, ré-importez
et ré-entraînez. Boucle jusqu'à une qualité satisfaisante.

> Seules les frames **avec au moins une détection** sont exportées, pour limiter la
> relecture. Pensez à ajouter manuellement quelques images **négatives** (sans AGV) si
> le modèle fait des faux positifs.

---

## Structure du code

```
app/
  main.py              # FastAPI (point d'entrée)
  api/training.py      # routes HTTP de la phase entraînement
  core/config.py       # chemins, classes, valeurs par défaut
  core/schemas.py      # modèles Pydantic (contrat API)
  training/
    projects.py        # création/listage des projets (dossiers)
    recorder.py        # enregistrement webcam (OpenCV)
    frames.py          # extraction + échantillonnage + dédoublonnage
    labels_io.py       # import/export Make-Sense (format YOLO)
    dataset.py         # dataset.yaml + split train/val + export Colab
    autolabel.py       # auto-annotation d'une vidéo via le modèle
  static/              # interface web (HTML/CSS/JS vanilla)
colab/train.py         # script d'entraînement pour Google Colab
data/projects/         # données (créé automatiquement)
```

## Classes (ordre figé)

| ID | Nom |
|----|-----|
| 0  | `agv_croix` |
| 1  | `agv_carre` |

Cet ordre est utilisé partout (Make-Sense, dataset, modèle) — ne le changez pas.
