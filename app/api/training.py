"""Routes de la phase d'entraînement (collecte, annotation, dataset, auto-annotation)."""

from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.core import schemas
from app.core.config import (
    CLASS_NAMES,
    DEFAULT_DEDUP_THRESHOLD,
    DEFAULT_FPS,
    IMAGE_EXTENSIONS,
    PROJECT_SUBDIRS,
)
from app.training import autolabel, dataset, frames, labels_io, projects
from app.training.recorder import list_cameras, recorder

router = APIRouter()

RAW_VIDEO_NAME = "video.mp4"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _get_project(name: str) -> Path:
    directory = projects.project_dir(name)
    if not directory.exists():
        raise HTTPException(status_code=404, detail=f"Projet '{name}' introuvable.")
    return directory


def _subdir(project: Path, key: str) -> Path:
    return project / PROJECT_SUBDIRS[key]


# ---------------------------------------------------------------------------
# Caméras
# ---------------------------------------------------------------------------
@router.get("/cameras", response_model=list[schemas.CameraInfo])
def get_cameras() -> list[dict]:
    return list_cameras()


@router.get("/cameras/snapshot")
def get_camera_snapshot(camera_index: int = 0) -> Response:
    data = recorder.get_snapshot(camera_index)
    if not data:
        raise HTTPException(status_code=503, detail="Impossible de capturer une image de la caméra.")
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@router.get("/cameras/stream")
def get_camera_stream(camera_index: int = 0) -> StreamingResponse:
    import time

    def iter_frames():
        while True:
            data = recorder.get_snapshot(camera_index)
            if data:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + data + b"\r\n"
                )
            time.sleep(0.06)

    return StreamingResponse(
        iter_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


# ---------------------------------------------------------------------------
# Projets
# ---------------------------------------------------------------------------
@router.post("/projects", response_model=schemas.ProjectInfo, status_code=201)
def create_project(payload: schemas.ProjectCreate) -> dict:
    try:
        projects.create_project(payload.name)
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return projects.project_info(payload.name)


@router.get("/projects", response_model=list[str])
def list_projects() -> list[str]:
    return projects.list_projects()


@router.get("/projects/{name}", response_model=schemas.ProjectInfo)
def get_project(name: str) -> dict:
    try:
        return projects.project_info(name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/projects/{name}", status_code=204)
def delete_project(name: str) -> None:
    try:
        projects.delete_project(name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Enregistrement vidéo
# ---------------------------------------------------------------------------
@router.post("/projects/{name}/record/start", response_model=schemas.RecordStatus)
def start_recording(name: str, payload: schemas.RecordStart) -> dict:
    project = _get_project(name)
    output = _subdir(project, "raw") / RAW_VIDEO_NAME
    try:
        recorder.start(
            output,
            camera_index=payload.camera_index,
            fps=payload.fps or DEFAULT_FPS,
            width=payload.width,
            height=payload.height,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return recorder.status()


@router.post("/projects/{name}/record/stop", response_model=schemas.RecordStatus)
def stop_recording(name: str) -> dict:
    _get_project(name)
    recorder.stop()
    return recorder.status()


@router.get("/projects/{name}/record/status", response_model=schemas.RecordStatus)
def record_status(name: str) -> dict:
    _get_project(name)
    return recorder.status()


# ---------------------------------------------------------------------------
# Extraction de frames
# ---------------------------------------------------------------------------
@router.post("/projects/{name}/frames", response_model=schemas.FrameExtractResult)
def extract_frames(name: str, payload: schemas.FrameExtractRequest) -> dict:
    project = _get_project(name)
    video = _subdir(project, "raw") / RAW_VIDEO_NAME
    if not video.exists():
        raise HTTPException(status_code=400, detail="Aucune vidéo enregistrée. Lancez un enregistrement d'abord.")

    out_dir = _subdir(project, "frames")
    try:
        return frames.extract_frames(
            video,
            out_dir,
            interval=payload.interval,
            dedup_threshold=payload.dedup_threshold,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Import des annotations Make-Sense
# ---------------------------------------------------------------------------
@router.post("/projects/{name}/labels/import", response_model=schemas.LabelImportResult)
async def import_labels(name: str, file: UploadFile = File(...)) -> dict:
    project = _get_project(name)

    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Envoyez un fichier .zip exporté depuis Make-Sense.")

    upload_dir = _subdir(project, "labels") / "_upload"
    if upload_dir.exists():
        shutil.rmtree(upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    _extract_yolo_zip(file, upload_dir)

    result = labels_io.import_make_sense(
        labels_dir=upload_dir,
        images_dir=_subdir(project, "frames"),
        dest_images=_subdir(project, "frames"),
        dest_labels=_subdir(project, "labels"),
    )
    shutil.rmtree(upload_dir, ignore_errors=True)
    return result


def _extract_yolo_zip(upload: UploadFile, dest: Path) -> None:
    """Extrait uniquement les fichiers .txt (et classes.txt) d'un zip, à plat."""
    data = upload.file.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            filename = Path(info.filename).name
            if filename == "classes.txt" or filename.endswith(".txt"):
                (dest / filename).write_bytes(zf.read(info))


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------
@router.post("/projects/{name}/dataset/build", response_model=schemas.DatasetBuildResult)
def build_dataset(name: str) -> dict:
    project = _get_project(name)
    output_dir = _subdir(project, "dataset")
    if output_dir.exists():
        shutil.rmtree(output_dir)

    try:
        return dataset.build_dataset(
            images_dir=_subdir(project, "frames"),
            labels_dir=_subdir(project, "labels"),
            output_dir=output_dir,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/projects/{name}/dataset/export")
def export_dataset(name: str) -> FileResponse:
    project = _get_project(name)
    dataset_dir = _subdir(project, "dataset")
    yaml_path = dataset_dir / "dataset.yaml"
    if not yaml_path.exists():
        raise HTTPException(status_code=400, detail="Construisez d'abord le dataset (POST /dataset/build).")

    zip_path = project / "dataset_colab.zip"
    dataset.export_for_colab(dataset_dir, zip_path)
    return FileResponse(zip_path, filename=f"{project.name}_dataset.zip", media_type="application/zip")


# ---------------------------------------------------------------------------
# Modèles (import depuis Colab)
# ---------------------------------------------------------------------------
@router.post("/projects/{name}/model/import")
async def import_model(name: str, file: UploadFile = File(...)) -> dict:
    project = _get_project(name)
    if not (file.filename or "").lower().endswith((".pt", ".onnx")):
        raise HTTPException(status_code=400, detail="Envoyez un fichier .pt ou .onnx.")

    runs_dir = _subdir(project, "runs")
    dest = runs_dir / Path(file.filename).name
    dest.write_bytes(file.file.read())
    return {"model": dest.name, "path": str(dest)}


@router.get("/projects/{name}/models", response_model=list[str])
def list_models(name: str) -> list[str]:
    project = _get_project(name)
    runs_dir = _subdir(project, "runs")
    if not runs_dir.exists():
        return []
    return sorted(p.name for p in runs_dir.iterdir() if p.suffix in (".pt", ".onnx"))


def _pick_model(runs_dir: Path, requested: str | None) -> Path:
    """Résout le modèle à utiliser (demandé, sinon le dernier .pt/.onnx)."""
    if requested:
        candidate = runs_dir / requested
        if not candidate.exists():
            raise HTTPException(status_code=404, detail=f"Modèle '{requested}' introuvable dans runs/.")
        return candidate
    models = sorted(runs_dir.glob("*.pt"), key=lambda p: p.stat().st_mtime)
    if not models:
        models = sorted(runs_dir.glob("*.onnx"), key=lambda p: p.stat().st_mtime)
    if not models:
        raise HTTPException(status_code=400, detail="Aucun modèle importé. Importez un .pt/.onnx d'abord.")
    return models[-1]


# ---------------------------------------------------------------------------
# Auto-annotation
# ---------------------------------------------------------------------------
@router.post("/projects/{name}/autolabel", response_model=schemas.AutolabelResult)
def run_autolabel(name: str, payload: schemas.AutolabelRequest) -> dict:
    project = _get_project(name)

    video_name = payload.video or RAW_VIDEO_NAME
    video = _subdir(project, "raw") / video_name
    if not video.exists():
        raise HTTPException(status_code=404, detail=f"Vidéo '{video_name}' introuvable dans raw/.")

    model_path = _pick_model(_subdir(project, "runs"), payload.model)

    out_dir = _subdir(project, "autolabel")
    if out_dir.exists():
        shutil.rmtree(out_dir)

    try:
        return autolabel.autolabel_video(
            model_path=model_path,
            video_path=video,
            output_dir=out_dir,
            interval=payload.interval,
            conf=payload.conf,
            dedup_threshold=DEFAULT_DEDUP_THRESHOLD,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Visualisation des images (frames & auto-annotations)
# ---------------------------------------------------------------------------
def _resolve_image_dirs(project: Path, source: str) -> tuple[Path, Path]:
    if source == "frames":
        return _subdir(project, "frames"), _subdir(project, "labels")
    elif source == "autolabel":
        autolabel_dir = _subdir(project, "autolabel")
        return autolabel_dir / "images", autolabel_dir / "labels"
    raise HTTPException(status_code=400, detail="Source invalide. Utilisez 'frames' ou 'autolabel'.")


@router.get("/projects/{name}/frames", response_model=schemas.FramesListResponse)
def list_frames(name: str, source: str = "frames") -> dict:
    project = _get_project(name)
    images_dir, labels_dir = _resolve_image_dirs(project, source)

    if not images_dir.exists():
        return {"project": name, "source": source, "count": 0, "frames": []}

    items: list[dict] = []
    for p in sorted(images_dir.iterdir(), key=lambda x: x.name):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTENSIONS:
            continue

        boxes: list[dict] = []
        has_label = False
        label_path = labels_dir / f"{p.stem}.txt"
        if label_path.exists():
            raw_boxes = labels_io.read_yolo_label(label_path)
            if raw_boxes:
                has_label = True
                for cid, x, y, w, h in raw_boxes:
                    cname = CLASS_NAMES[cid] if 0 <= cid < len(CLASS_NAMES) else f"classe_{cid}"
                    boxes.append({
                        "class_id": cid,
                        "class_name": cname,
                        "x": x,
                        "y": y,
                        "w": w,
                        "h": h,
                    })

        items.append({
            "name": p.name,
            "url": f"/api/training/projects/{name}/frames/{p.name}?source={source}",
            "size": p.stat().st_size,
            "has_label": has_label,
            "boxes": boxes,
        })

    return {
        "project": name,
        "source": source,
        "count": len(items),
        "frames": items,
    }


@router.get("/projects/{name}/frames/{filename}")
def get_frame(name: str, filename: str, source: str = "frames"):
    project = _get_project(name)
    images_dir, _ = _resolve_image_dirs(project, source)

    clean_name = Path(filename).name
    if clean_name != filename or not any(clean_name.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Nom de fichier invalide.")

    image_path = images_dir / clean_name
    if not image_path.exists() or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Image introuvable.")

    ext = clean_name.lower().rsplit(".", 1)[-1]
    media_type = "image/png" if ext == "png" else "image/jpeg"
    return FileResponse(image_path, media_type=media_type)


@router.delete("/projects/{name}/frames")
def delete_all_frames(name: str, source: str = "frames") -> dict:
    project = _get_project(name)
    images_dir, labels_dir = _resolve_image_dirs(project, source)

    deleted_count = 0
    if images_dir.exists():
        for p in list(images_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
                p.unlink()
                deleted_count += 1
                if labels_dir.exists():
                    label_file = labels_dir / f"{p.stem}.txt"
                    if label_file.exists():
                        label_file.unlink()

    return {"deleted": deleted_count, "source": source}


@router.delete("/projects/{name}/frames/{filename}", status_code=204)
def delete_frame(name: str, filename: str, source: str = "frames") -> None:
    project = _get_project(name)
    images_dir, labels_dir = _resolve_image_dirs(project, source)

    clean_name = Path(filename).name
    if clean_name != filename:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide.")

    image_path = images_dir / clean_name
    if not image_path.exists() or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Image introuvable.")

    image_path.unlink()
    label_path = labels_dir / f"{image_path.stem}.txt"
    if label_path.exists():
        label_path.unlink()


@router.get("/projects/{name}/frames.zip")
def download_frames_zip(name: str, source: str = "frames") -> StreamingResponse:
    project = _get_project(name)
    images_dir, _ = _resolve_image_dirs(project, source)

    if not images_dir.exists():
        raise HTTPException(status_code=404, detail="Dossier d'images introuvable.")

    images = [p for p in sorted(images_dir.iterdir()) if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS]
    if not images:
        raise HTTPException(status_code=400, detail="Aucune image à exporter.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for img in images:
            zf.write(img, arcname=img.name)
    buf.seek(0)

    filename = f"{name}_{source}.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Vidéo brute du projet
# ---------------------------------------------------------------------------
@router.get("/projects/{name}/video")
def get_project_video(name: str):
    project = _get_project(name)
    video = _subdir(project, "raw") / RAW_VIDEO_NAME
    if not video.exists() or not video.is_file():
        raise HTTPException(status_code=404, detail="Aucune vidéo enregistrée pour ce projet.")
    return FileResponse(video, media_type="video/mp4")

