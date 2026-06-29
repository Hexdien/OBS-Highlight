"""Notificação visual discreta ("overlay").

Backends:

* **notify**: usa ``notify-send`` (libnotify). É a opção mais compatível com
  Wayland (GNOME/KDE/sway com daemon de notificação). A notificação é de baixa
  urgência, transitória e expira sozinha — não rouba foco nem interfere na
  gameplay em janelas borderless.
* **tk**: desenha uma pequena janela própria, sempre no topo, sem borda e sem
  foco. Funciona bem em X11/XWayland. Em Wayland nativo pode não aparecer sobre
  jogos em tela cheia *exclusiva* (limitação do protocolo — veja o README).
* **none**: desativa o overlay (apenas log).

> Nota Wayland: nenhuma janela comum desenha sobre um jogo em *fullscreen
> exclusivo*. Para overlay garantido dentro do jogo, a recomendação é adicionar
> uma fonte de Texto/Browser no próprio OBS (documentado no README). Em jogos
> "fullscreen borderless" (caso do GTA mais comum), o backend ``notify`` funciona.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
from typing import Protocol

from .config import OverlayConfig

logger = logging.getLogger(__name__)

__all__ = ["Overlay", "create_overlay"]


class Overlay(Protocol):
    """Interface de um backend de overlay."""

    name: str

    def notify(self, message: str) -> None: ...

    def close(self) -> None: ...


def create_overlay(cfg: OverlayConfig) -> Overlay:
    """Fábrica que escolhe o backend de overlay conforme a configuração."""
    backend = cfg.backend
    if backend == "none":
        return _NullOverlay()

    order = [backend] if backend != "auto" else ["notify", "tk", "none"]
    for name in order:
        try:
            if name == "notify":
                return _NotifyOverlay(cfg)
            if name == "tk":
                return _TkOverlay(cfg)
            if name == "none":
                return _NullOverlay()
        except OverlayUnavailable as exc:
            logger.debug("Overlay '%s' indisponível: %s", name, exc)

    logger.warning("Nenhum backend de overlay disponível; usando 'none'")
    return _NullOverlay()


class OverlayUnavailable(Exception):
    """Backend de overlay não pôde ser inicializado."""


class _NullOverlay:
    name = "none"

    def notify(self, message: str) -> None:
        logger.debug("Overlay desativado; mensagem: %s", message)

    def close(self) -> None:
        pass


class _NotifyOverlay:
    """Overlay via notify-send (libnotify)."""

    name = "notify"

    def __init__(self, cfg: OverlayConfig) -> None:
        self._binary = shutil.which("notify-send")
        if not self._binary:
            raise OverlayUnavailable("'notify-send' não encontrado no PATH")
        self._duration_ms = cfg.duration_ms

    def notify(self, message: str) -> None:
        cmd = [
            self._binary,
            "--app-name=Highlight Daemon",
            "--urgency=low",
            "--expire-time",
            str(self._duration_ms),
            "--hint=int:transient:1",
            message,
        ]
        try:
            subprocess.Popen(  # noqa: S603 - argumentos controlados
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Falha ao exibir notificação")

    def close(self) -> None:
        pass


class _TkOverlay:
    """Overlay via tkinter, em uma thread própria com seu próprio mainloop."""

    name = "tk"

    def __init__(self, cfg: OverlayConfig) -> None:
        try:
            import tkinter  # noqa: F401
        except ImportError as exc:
            raise OverlayUnavailable("tkinter não disponível") from exc

        self._cfg = cfg
        self._tk = __import__("tkinter")
        self._root = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="overlay-tk", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=3.0):
            raise OverlayUnavailable("não foi possível inicializar a janela Tk")

    def _run(self) -> None:
        try:
            root = self._tk.Tk()
            root.withdraw()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            try:
                root.attributes("-alpha", 0.85)
            except Exception:  # noqa: BLE001 - alpha pode não ser suportado
                pass
            self._root = root
            self._ready.set()
            root.mainloop()
        except Exception:  # noqa: BLE001
            logger.exception("Falha no mainloop do overlay Tk")
            self._ready.set()

    def notify(self, message: str) -> None:
        root = self._root
        if root is None:
            return
        root.after(0, lambda: self._show(message))

    def _show(self, message: str) -> None:
        root = self._root
        assert root is not None
        for widget in root.winfo_children():
            widget.destroy()

        label = self._tk.Label(
            root,
            text=message,
            font=("sans-serif", 16),
            fg="white",
            bg="black",
            padx=18,
            pady=10,
        )
        label.pack()
        root.update_idletasks()

        width = root.winfo_reqwidth()
        height = root.winfo_reqheight()
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        margin = 40
        positions = {
            "top-left": (margin, margin),
            "top-right": (screen_w - width - margin, margin),
            "bottom-left": (margin, screen_h - height - margin),
            "bottom-right": (screen_w - width - margin, screen_h - height - margin),
        }
        x, y = positions.get(self._cfg.position, positions["top-right"])
        root.geometry(f"{width}x{height}+{x}+{y}")
        root.deiconify()
        root.after(self._cfg.duration_ms, root.withdraw)

    def close(self) -> None:
        root = self._root
        if root is not None:
            try:
                root.after(0, root.destroy)
            except Exception:  # noqa: BLE001
                pass
