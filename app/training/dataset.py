"""Construction du dataset d'entraînement et export pour Google Colab.

Produit la structure attendue par Ultralytics/YOLO :

    dataset/
      images/train/*.jpg
      images/val/*.jpg
      labels/train/*.txt
      labels/val/*.txt
      dataset.yaml
"""

from __future__ import annotations

import random
import shutil
import zipfile
from pathlib import Path

from app.core.config import CLASS_NAMES
from app.training.labels_io import find_image

# Script injecté dans l'archive Colab pour adapter le chemin ``path`` du YAML
# à l'emplacement réel d'extraction (sans dépendance externe).
PREPARE_COLAB_SCRIPT = '''"""Adapte ``dataset.yaml`` à l'emplacement d'extraction (exécuter dans Colab)."""
import re
from pathlib import Path

here = Path(__file__).resolve().parent
yaml_path = here / "dataset.yaml"
text = yaml_path.read_text(encoding="utf-8")
text = re.sub(r"^path:\\s*.*$", f"path: '{here}'", text, flags=re.MULTILINE)
yaml_path.write_text(text, encoding="utf-8")
print("dataset.yaml -> path:", here)
'''


def write_dataset_yaml(yaml_path: str | Path, dataset_dir: str | Path, class_names: list[str]) -> None:
    """Écrit le fichier ``dataset.yaml`` (chemin absolu du dataset)."""
    lines = [
        f"path: '{Path(dataset_dir).resolve()}'",
        "train: images/train",
        "val: images/val",
        "",
        "names:",
    ]
    for idx, name in enumerate(class_names):
        lines.append(f"  {idx}: {name}")
    Path(yaml_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_dataset(
    images_dir: str | Path,
    labels_dir: str | Path,
    output_dir: str | Path,
    class_names: list[str] | None = None,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> dict:
    """Assemble le dataset train/val à partir des paires image/label.

    Seules les images ayant un label correspondant sont retenues.
    """
    class_names = class_names or CLASS_NAMES
    images_dir = Path(images_dir)
    labels_dir = Path(labels_dir)
    output_dir = Path(output_dir)

    pairs: list[tuple[Path, Path]] = []
    for label_file in sorted(labels_dir.glob("*.txt")):
        image = find_image(images_dir, label_file.stem)
        if image is not None:
            pairs.append((image, label_file))

    if not pairs:
        raise RuntimeError("Aucune paire image/label trouvée. Importez d'abord les annotations.")
    if len(pairs) < 2:
        raise RuntimeError("Il faut au moins 2 images annotées pour construire un split train/val.")

    rng = random.Random(seed)
    rng.shuffle(pairs)
    n_val = max(1, int(round(len(pairs) * val_ratio)))
    val_pairs, train_pairs = pairs[:n_val], pairs[n_val:]

    for subset, items in (("train", train_pairs), ("val", val_pairs)):
        out_images = output_dir / "images" / subset
        out_labels = output_dir / "labels" / subset
        out_images.mkdir(parents=True, exist_ok=True)
        out_labels.mkdir(parents=True, exist_ok=True)
        for image, label in items:
            shutil.copy2(image, out_images / image.name)
            shutil.copy2(label, out_labels / label.name)

    yaml_path = output_dir / "dataset.yaml"
    write_dataset_yaml(yaml_path, output_dir, class_names)

    return {
        "train_count": len(train_pairs),
        "val_count": len(val_pairs),
        "yaml_path": str(yaml_path),
        "classes": class_names,
    }


def export_for_colab(dataset_dir: str | Path, dest_zip: str | Path) -> Path:
    """Archive le dataset dans un zip (racine ``dataset/``) prêt à être envoyé sur Colab."""
    dataset_dir = Path(dataset_dir)
    dest_zip = Path(dest_zip)
    dest_zip.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(dataset_dir.rglob("*")):
            if path.is_file():
                arcname = Path("dataset") / path.relative_to(dataset_dir)
                zf.write(path, arcname)
        zf.writestr("dataset/prepare_colab.py", PREPARE_COLAB_SCRIPT)

    return dest_zip
