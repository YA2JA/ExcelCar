"""Lecture de la pose via l'interface Realtime (port 30003).

Le robot envoie en continu (125 Hz) des paquets binaires d'état. Chaque paquet :
- 4 octets : longueur totale (big-endian) ;
- corps : suite de champs en double précision. ``tool_vector_actual`` (la pose
  du TCP : ``[x, y, z, rx, ry, rz]`` en m/rad) est à l'**offset 440** du corps
  (disposition standard des contrôleurs UR, cf. ur_rtde).

La connexion est OUVERTE PAR LE PC : aucun port entrant à configurer côté PC.
"""

from __future__ import annotations

import math
import socket
import struct

TOOL_VECTOR_OFFSET = 440  # offset (octets) de tool_vector_actual dans le corps du paquet
PACKAGE_LEN_MIN = 100
PACKAGE_LEN_MAX = 4096


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Connexion Realtime fermée pendant la lecture.")
        buf += chunk
    return buf


def read_package(ip: str, port: int = 30003, timeout: float = 5.0) -> bytes:
    """Lit un paquet Realtime complet et retourne son corps (sans les 4 octets de longueur)."""
    with socket.create_connection((ip, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        hdr = _recv_exact(sock, 4)
        length = struct.unpack(">I", hdr)[0]
        if not (PACKAGE_LEN_MIN <= length <= PACKAGE_LEN_MAX):
            raise RuntimeError(f"Longueur de paquet Realtime inattendue : {length}")
        return _recv_exact(sock, length - 4)


def read_pose(ip: str, port: int = 30003, timeout: float = 5.0) -> list[float]:
    """Lit la pose TCP actuelle et retourne [x, y, z, rx, ry, rz] (m/rad)."""
    body = read_package(ip, port, timeout)
    pose = struct.unpack(">6d", body[TOOL_VECTOR_OFFSET:TOOL_VECTOR_OFFSET + 48])
    if not all(math.isfinite(v) for v in pose):
        raise RuntimeError(f"Pose Realtime invalide (valeurs non finies) : {pose}")
    return list(pose)
