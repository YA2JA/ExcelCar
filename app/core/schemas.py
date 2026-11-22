"""Modèles Pydantic : contrat des API (phase entraînement)."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Caméras
# ---------------------------------------------------------------------------
class CameraInfo(BaseModel):
    index: int
    name: str


# ---------------------------------------------------------------------------
# Projets
# ---------------------------------------------------------------------------
class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80, description="Nom du projet")


class ProjectInfo(BaseModel):
    name: str
    dir: str
    has_video: bool
    frame_count: int
    label_count: int


# ---------------------------------------------------------------------------
# Enregistrement vidéo
# ---------------------------------------------------------------------------
class RecordStart(BaseModel):
    camera_index: int = 0
    fps: int = 24
    width: int | None = None
    height: int | None = None


class RecordStatus(BaseModel):
    recording: bool
    video_path: str | None = None
    started_at: float | None = None


# ---------------------------------------------------------------------------
# Extraction de frames
# ---------------------------------------------------------------------------
class FrameExtractRequest(BaseModel):
    interval: int = 12
    dedup_threshold: float = 0.02


class FrameExtractResult(BaseModel):
    total_frames: int
    extracted: int
    skipped_duplicates: int


# ---------------------------------------------------------------------------
# Import des annotations Make-Sense
# ---------------------------------------------------------------------------
class LabelImportResult(BaseModel):
    imported: int
    classes_found: list[str]
    missing_images: list[str]


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------
class DatasetBuildResult(BaseModel):
    train_count: int
    val_count: int
    yaml_path: str
    classes: list[str]


# ---------------------------------------------------------------------------
# Auto-annotation
# ---------------------------------------------------------------------------
class AutolabelRequest(BaseModel):
    video: str | None = None            # nom du fichier dans raw/ (défaut : video.mp4)
    model: str | None = None            # nom du fichier dans runs/ (défaut : dernier .pt)
    interval: int = 12
    conf: float = 0.35


class AutolabelResult(BaseModel):
    sampled_frames: int
    annotated_frames: int
    output_dir: str


# ---------------------------------------------------------------------------
# Visualisation des images / frames
# ---------------------------------------------------------------------------
class BoundingBox(BaseModel):
    class_id: int
    class_name: str
    x: float
    y: float
    w: float
    h: float


class FrameItem(BaseModel):
    name: str
    url: str
    size: int
    has_label: bool
    boxes: list[BoundingBox] = []


class FramesListResponse(BaseModel):
    project: str
    source: str
    count: int
    frames: list[FrameItem]

