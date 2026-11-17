"""Import / export des annotations au format YOLO (compatible Make-Sense).

Make-Sense exporte les annotations au format YOLO : un fichier ``.txt`` par
image, chaque ligne ``class_id x_center y_center width height`` (coordonnées
normalisées 0..1), plus un ``classes.txt`` (un nom de classe par ligne).

On se contente de lire/écrire ce format : aucune interface d'annotation n'est
développée ici (Make-Sense est l'outil externe).
"""

from __future__ import annotations

from pathlib import Path

from app.core.config import CLASS_NAMES, IMAGE_EXTENSIONS

# Une box YOLO normalisée : (class_id, x_center, y_center, width, height)
YoloBox = tuple[int, float, float, float, float]


def read_classes(classes_path: str | Path) -> list[str]:
    """Lit un fichier ``classes.txt`` (un nom par ligne)."""
    path = Path(classes_path)
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_yolo_label(label_path: str | Path) -> list[YoloBox]:
    """Lit un fichier de labels YOLO en liste de boxes normalisées."""
    boxes: list[YoloBox] = []
    for line in Path(label_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            continue
        try:
            class_id = int(float(parts[0]))
            x, y, w, h = (float(p) for p in parts[1:])
        except ValueError:
            continue
        boxes.append((class_id, x, y, w, h))
    return boxes


def write_yolo_label(label_path: str | Path, boxes: list[YoloBox]) -> None:
    """Écrit un fichier de labels YOLO."""
    lines = []
    for class_id, x, y, w, h in boxes:
        lines.append(f"{class_id} {x:.6f} {y:.6f} {w:.6f} {h:.6f}")
    Path(label_path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def find_image(images_dir: str | Path, stem: str) -> Path | None:
    """Retrouve l'image correspondant à un nom de base (sans extension)."""
    images_dir = Path(images_dir)
    for ext in IMAGE_EXTENSIONS:
        candidate = images_dir / f"{stem}{ext}"
        if candidate.exists():
            return candidate
    return None


def import_make_sense(
    labels_dir: str | Path,
    images_dir: str | Path,
    dest_images: str | Path,
    dest_labels: str | Path,
) -> dict:
    """Importe les annotations Make-Sense dans la structure ``images``/``labels``.

    - ``labels_dir`` : dossier contenant les ``.txt`` exportés (et ``classes.txt``).
    - ``images_dir`` : dossier contenant les images correspondantes (ex. frames/).

    Retourne ``{imported, classes_found, missing_images}``.
    """
    labels_dir = Path(labels_dir)
    images_dir = Path(images_dir)
    dest_images = Path(dest_images)
    dest_labels = Path(dest_labels)
    dest_images.mkdir(parents=True, exist_ok=True)
    dest_labels.mkdir(parents=True, exist_ok=True)

    classes_found = read_classes(labels_dir / "classes.txt")
    imported = 0
    missing: list[str] = []

    for label_file in sorted(labels_dir.glob("*.txt")):
        if label_file.name == "classes.txt":
            continue
        boxes = read_yolo_label(label_file)
        if not boxes:
            continue  # pas d'annotation dans ce fichier -> on l'ignore

        stem = label_file.stem
        image = find_image(images_dir, stem)
        if image is None:
            missing.append(stem)
            continue

        dest_label = dest_labels / f"{stem}.txt"
        dest_label.write_bytes(label_file.read_bytes())
        dest_image = dest_images / image.name
        if not dest_image.exists():
            dest_image.write_bytes(image.read_bytes())
        imported += 1

    return {
        "imported": imported,
        "classes_found": classes_found or CLASS_NAMES,
        "missing_images": missing,
    }
