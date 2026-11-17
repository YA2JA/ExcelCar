"""Script d'entraînement YOLO11n à exécuter dans Google Colab.

Étapes dans Colab :
  1. Uploadez ``dataset.zip`` (exporté depuis l'interface) et ce ``train.py``.
  2. ``!unzip -o dataset.zip``
  3. ``!python prepare_colab.py``   (inclus dans le zip : adapte le chemin dataset.yaml)
  4. ``!pip install ultralytics``
  5. ``!python train.py --epochs 100``

Téléchargez ensuite ``runs/train/weights/best.pt`` (et ``best.onnx``) et
réimportez-les dans l'interface (étape « Modèle entraîné »).
"""

from __future__ import annotations

import argparse
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Entraînement YOLO11n sur le dataset AGV")
    parser.add_argument("--data", default="dataset/dataset.yaml", help="Chemin du dataset.yaml")
    parser.add_argument("--model", default="yolo11n.pt", help="Poids de départ")
    parser.add_argument("--epochs", type=int, default=100, help="Nombre d'époques")
    parser.add_argument("--imgsz", type=int, default=640, help="Taille d'image")
    parser.add_argument("--batch", type=int, default=16, help="Taille de batch (réduire à 8 si OOM)")
    parser.add_argument("--patience", type=int, default=30, help="Early stopping")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    from ultralytics import YOLO  # import tardif (Colab l'installe juste avant)

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        patience=args.patience,
        project="runs",
        name="train",
    )

    # Export ONNX (utile pour la phase de mise en prod sur CPU).
    best = Path("runs/train/weights/best.pt")
    if best.exists():
        exported = YOLO(str(best)).export(format="onnx")
        print("ONNX exporté :", exported)


if __name__ == "__main__":
    main()
