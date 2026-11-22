"""Enregistrement vidéo depuis une webcam (OpenCV).

Un singleton ``recorder`` est partagé par l'API : on ne peut enregistrer qu'un
seul flux à la fois. L'enregistrement tourne dans un thread dédié.
"""

from __future__ import annotations

import os
import platform
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import cv2


class Recorder:
    """Enregistre le flux d'une webcam dans un fichier vidéo (codec mp4v)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recording = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._video_path: str | None = None
        self._started_at: float | None = None
        self._latest_jpeg: bytes | None = None

    def get_snapshot(self, camera_index: int = 0) -> bytes | None:
        """Retourne une frame JPEG (depuis l'enregistrement en cours ou par capture directe)."""
        with self._lock:
            if self._recording:
                return self._latest_jpeg

        with _silence_native_stderr():
            backend = cv2.CAP_V4L2 if platform.system() == "Linux" else None
            cap = cv2.VideoCapture(camera_index, backend) if backend is not None else cv2.VideoCapture(camera_index)
            if not cap.isOpened():
                cap.release()
                return None
            ok, frame = cap.read()
            cap.release()
            if not ok or frame is None:
                return None
            ret, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            return buf.tobytes() if ret else None

    def start(
        self,
        output_path: str | Path,
        camera_index: int = 0,
        fps: int = 24,
        width: int | None = None,
        height: int | None = None,
    ) -> None:
        """Démarre l'enregistrement. Lève RuntimeError si déjà en cours ou caméra indisponible."""
        with self._lock:
            if self._recording:
                raise RuntimeError("Un enregistrement est déjà en cours.")

            backend = cv2.CAP_V4L2 if platform.system() == "Linux" else None
            cap = None
            for _ in range(5):
                cap = (
                    cv2.VideoCapture(camera_index, backend)
                    if backend is not None
                    else cv2.VideoCapture(camera_index)
                )
                if cap.isOpened():
                    break
                cap.release()
                time.sleep(0.2)

            if cap is None or not cap.isOpened():
                if cap is not None:
                    cap.release()
                raise RuntimeError(f"Impossible d'ouvrir la caméra (index {camera_index}).")

            if width and height:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

            # FPS effectif : celui de la caméra si disponible, sinon celui demandé.
            cam_fps = cap.get(cv2.CAP_PROP_FPS)
            effective_fps = cam_fps if cam_fps and cam_fps > 0 else fps

            self._recording = True
            self._video_path = str(output_path)
            self._started_at = time.time()
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._record_loop, args=(cap, effective_fps), daemon=True, name="webcam-recorder"
            )
            self._thread.start()

    def _record_loop(self, cap: cv2.VideoCapture, fps: int) -> None:
        """Boucle d'enregistrement exécutée dans un thread."""
        # Première frame pour déterminer la taille réelle du flux.
        ok, frame = cap.read()
        if not ok:
            self._finish(cap)
            return

        height, width = frame.shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(self._video_path, fourcc, fps, (width, height))
        if not writer.isOpened():
            self._finish(cap)
            return

        count = 0
        try:
            while not self._stop_event.is_set():
                count += 1
                if count % 2 == 0:
                    ret, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    if ret:
                        self._latest_jpeg = buf.tobytes()
                writer.write(frame)
                ok, frame = cap.read()
                if not ok:
                    break
        finally:
            self._latest_jpeg = None
            writer.release()
            cap.release()
            with self._lock:
                self._recording = False

    def _finish(self, cap: cv2.VideoCapture) -> None:
        cap.release()
        with self._lock:
            self._recording = False

    def stop(self) -> bool:
        """Arrête l'enregistrement. Retourne False si rien n'était en cours."""
        with self._lock:
            if not self._recording:
                return False
            self._stop_event.set()
            thread = self._thread

        if thread is not None:
            thread.join(timeout=15)
        return True

    def status(self) -> dict:
        """État courant de l'enregistreur."""
        with self._lock:
            return {
                "recording": self._recording,
                "video_path": self._video_path,
                "started_at": self._started_at,
            }


# Instance unique partagée par l'application.
recorder = Recorder()


def list_cameras(max_index: int = 8) -> list[dict]:
    """Énumère les caméras réellement utilisables (index + nom lisible)."""
    if platform.system() == "Linux":
        candidates = _sysfs_candidates()
        capture_cams = [cam for cam in candidates if _is_v4l2_capture(cam["index"])]
        return capture_cams if capture_cams else candidates
    candidates = _index_candidates(max_index)
    return [cam for cam in candidates if _can_read_frame(cam["index"])]


def _is_v4l2_capture(index: int) -> bool:
    """Vérifie si le nœud V4L2 est un périphérique de capture vidéo (sans blocage)."""
    import fcntl
    import struct

    dev_path = f"/dev/video{index}"
    if not os.path.exists(dev_path):
        return False
    try:
        fd = os.open(dev_path, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        # Périphérique occupé (ex. cadrage JS en cours) : c'est bien une caméra valide
        return True
    try:
        buf = bytearray(104)
        fcntl.ioctl(fd, 0x80685600, buf)  # VIDIOC_QUERYCAP
        driver, card, bus_info, version, capabilities, device_caps = struct.unpack("16s32s32sIII", buf[:92])
        caps = device_caps if device_caps != 0 else capabilities
        return bool(caps & (0x00000001 | 0x00001000))
    except Exception:
        return False
    finally:
        os.close(fd)


def _sysfs_candidates() -> list[dict]:
    """Caméras V4L2 via sysfs (Linux) : vrais noms, sans sondage d'index vides."""
    base = Path("/sys/class/video4linux")
    if not base.exists():
        return []
    cameras: list[dict] = []
    for name_file in sorted(base.glob("video*/name")):
        try:
            index = int(name_file.parent.name.removeprefix("video"))
            name = name_file.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            continue
        if not name or "metadata" in name.lower():
            continue
        cameras.append({"index": index, "name": name})
    return cameras


def _index_candidates(max_index: int) -> list[dict]:
    """Caméras par sondage d'index (Windows / macOS) : noms génériques."""
    return [{"index": i, "name": f"Caméra {i}"} for i in range(max_index + 1)]


def _can_read_frame(index: int) -> bool:
    """Retourne True si la caméra fournit réellement une image."""
    with _silence_native_stderr():
        if platform.system() == "Linux":
            cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
        else:
            cap = cv2.VideoCapture(index)
        if not cap.isOpened():
            cap.release()
            return False
        ok, _ = cap.read()
        cap.release()
        return ok


@contextmanager
def _silence_native_stderr():
    """Redirige le flux d'erreur natif (fd 2) vers ``/dev/null`` le temps de la détection.

    OpenCV (et ses plugins) écrit directement sur le fd 2, hors de portée de
    ``sys.stderr``. La redirection est brève mais affecte tout le processus.
    """
    devnull = os.open(os.devnull, os.O_WRONLY)
    saved = os.dup(2)
    os.dup2(devnull, 2)
    try:
        yield
    finally:
        os.dup2(saved, 2)
        os.close(saved)
        os.close(devnull)
