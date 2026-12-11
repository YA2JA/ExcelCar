"""Client TCP pour cobot UR3e : envoi URScript (30002) + Dashboard Server (29999)."""

from __future__ import annotations

import socket
import time

from .config import get_cobot_ip


class URClient:
    """Pilote le cobot via l'interface URScript (30002) et le Dashboard (29999).

    L'adresse IP est lue dans ``cobot_ip`` (environnement) sauf surcharge.
    """

    def __init__(
        self,
        ip: str | None = None,
        script_port: int = 30002,
        dashboard_port: int = 29999,
        timeout: float = 5.0,
    ) -> None:
        self.ip = get_cobot_ip(ip)
        if not self.ip:
            raise RuntimeError(
                "Adresse IP du cobot introuvable : définissez la variable "
                "d'environnement 'cobot_ip' (export cobot_ip=192.168.0.104) "
                "ou passez --ip <adresse>."
            )
        self.script_port = script_port
        self.dashboard_port = dashboard_port
        self.timeout = timeout

    def send_script(self, script: str) -> None:
        """Envoie un programme URScript sur l'interface secondaire (30002)."""
        payload = script.rstrip() + "\n"
        with socket.create_connection((self.ip, self.script_port), timeout=self.timeout) as s:
            s.sendall(payload.encode("utf-8"))

    def dashboard(self, cmd: str) -> str:
        """Envoie une commande au Dashboard Server (29999) et retourne la réponse."""
        with socket.create_connection((self.ip, self.dashboard_port), timeout=self.timeout) as s:
            s.recv(4096)  # bannière de bienvenue
            s.sendall(f"{cmd}\n".encode("ascii"))
            return s.recv(4096).decode("ascii", errors="replace").strip()

    def _value(self, cmd: str) -> str:
        """Valeur d'une commande Dashboard, sans le préfixe « Nom: » (ex. ``Robotmode: RUNNING`` -> ``RUNNING``)."""
        resp = self.dashboard(cmd)
        if ":" in resp:
            return resp.split(":", 1)[1].strip()
        return resp.strip()

    def robot_mode(self) -> str:
        return self._value("robotmode")

    def safety_status(self) -> str:
        return self._value("safetystatus")

    def remote_control(self) -> bool:
        """True si le robot est en mode « Remote Control » (requis pour exécuter du URScript via 30002)."""
        try:
            return "true" in self.dashboard("is in remote control").lower()
        except OSError:
            return False

    def is_running(self) -> bool:
        try:
            return "true" in self.dashboard("running").lower()
        except OSError:
            return False

    def wait_idle(self, timeout: float = 60.0) -> None:
        """Attend que le programme en cours se termine (via Dashboard)."""
        start = time.monotonic()
        saw_running = False
        while time.monotonic() - start < min(2.0, timeout):
            if self.is_running():
                saw_running = True
                break
            time.sleep(0.05)
        if not saw_running:
            # Mouvement très rapide déjà terminé, ou mode non-distant.
            return
        deadline = start + timeout
        while time.monotonic() < deadline:
            if not self.is_running():
                return
            time.sleep(0.1)
        raise TimeoutError("Le programme UR n'a pas fini dans le délai imparti.")

    def check_ready(self) -> None:
        """Vérifie que le robot est prêt à exécuter un mouvement."""
        mode = self.robot_mode()
        safety = self.safety_status()
        if "RUNNING" not in mode.upper():
            raise RuntimeError(
                f"Robot non prêt (robotmode={mode}). "
                "Mettez le robot en marche (freins desserrés, mode RUNNING, contrôle à distance actif)."
            )
        if "NORMAL" not in safety.upper():
            raise RuntimeError(f"État de sécurité anormal (safetystatus={safety}).")
        if not self.remote_control():
            raise RuntimeError(
                "Le robot n'est pas en mode Remote Control (is in remote control: false) : "
                "les scripts URScript (30002) ne s'exécuteront pas. "
                "Sur le pendant : Settings → System → Remote Control → Enable, puis appuyez sur « Remote Control »."
            )

    def run(self, script: str, wait: bool = True, timeout: float = 60.0) -> None:
        """Envoie le script puis attend (optionnel) la fin d'exécution."""
        self.send_script(script)
        if wait:
            self.wait_idle(timeout)

    def local_ip(self) -> str:
        """Adresse IP locale du PC sur l'interface qui joint le robot."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((self.ip, self.script_port))
            return s.getsockname()[0]


def check_port(ip: str, port: int, timeout: float = 2.0) -> str:
    """Teste l'ouverture d'un port TCP : retourne « ouvert », « refusé » ou « timeout ». """
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return "ouvert"
    except socket.timeout:
        return "timeout (filtré ?)"
    except ConnectionRefusedError:
        return "refusé (fermé)"
    except OSError as exc:
        return f"erreur ({exc})"
