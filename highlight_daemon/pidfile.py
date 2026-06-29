"""Gerenciamento simples de arquivo de PID.

Usado pelos comandos ``start``/``stop``/``status`` da CLI para localizar e
controlar uma instância em execução.
"""

from __future__ import annotations

import os
import signal
from dataclasses import dataclass
from pathlib import Path

__all__ = ["PidFile", "PidStatus"]


@dataclass(slots=True)
class PidStatus:
    running: bool
    pid: int | None


class PidFile:
    """Encapsula a leitura/escrita de um arquivo de PID e checagem do processo."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()

    def read(self) -> int | None:
        try:
            text = self.path.read_text(encoding="utf-8").strip()
        except (FileNotFoundError, OSError):
            return None
        try:
            return int(text)
        except ValueError:
            return None

    @staticmethod
    def _is_alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # existe, mas de outro usuário
        return True

    def status(self) -> PidStatus:
        pid = self.read()
        if pid is None:
            return PidStatus(running=False, pid=None)
        if self._is_alive(pid):
            return PidStatus(running=True, pid=pid)
        return PidStatus(running=False, pid=pid)

    def acquire(self) -> None:
        """Escreve o PID atual, falhando se já houver instância viva.

        Raises:
            RuntimeError: se outra instância já estiver em execução.
        """
        status = self.status()
        if status.running:
            raise RuntimeError(f"Já existe uma instância em execução (PID {status.pid}).")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(str(os.getpid()), encoding="utf-8")

    def release(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def terminate(self, timeout: float = 5.0) -> bool:
        """Envia SIGTERM ao processo do PID e aguarda. Retorna True se parou."""
        import time

        pid = self.read()
        if pid is None or not self._is_alive(pid):
            self.release()
            return False
        os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self._is_alive(pid):
                self.release()
                return True
            time.sleep(0.1)
        return False
