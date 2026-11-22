"""Point d'entrée FastAPI.

Démarrage : ``uvicorn app.main:app --reload`` puis ouverture de http://127.0.0.1:8000
"""

from __future__ import annotations

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

from app.api import training
from app.core.config import STATIC_DIR, ensure_dirs

ensure_dirs()

app = FastAPI(
    title="MES AGV Loop — Pipeline YOLO",
    description="Interface d'enregistrement, d'annotation (via Make-Sense) et d'auto-étiquetage pour la détection de deux AGV sur une ligne en boucle.",
    version="0.1.0",
)


@app.middleware("http")
async def no_cache_static(request: Request, call_next):
    response: Response = await call_next(request)
    path = request.url.path
    if path == "/" or path.endswith((".js", ".css", ".html")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# Phase entraînement
app.include_router(training.router, prefix="/api/training", tags=["entraînement"])


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# L'interface web est servie en dernier (racine "/").
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
