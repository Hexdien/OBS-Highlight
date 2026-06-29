"""Captura de hotkeys globais.

Dois backends são suportados:

* **evdev** (recomendado no Linux): lê diretamente de ``/dev/input/event*``.
  Funciona em Wayland *e* X11, inclusive com jogos em tela cheia, e não rouba o
  foco das teclas (não usa *grab*). Requer permissão de leitura nos dispositivos
  de entrada — normalmente pertencer ao grupo ``input`` (veja o README).
* **pynput** (alternativa X11): instalável via ``pip install ".[x11]"``. Não
  captura teclas de forma confiável em sessões Wayland nativas.

O backend ``auto`` tenta evdev primeiro e cai para pynput.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["HotkeyListener", "HotkeyError"]

HotkeyCallback = Callable[[str], None]


class HotkeyError(Exception):
    """Nenhum backend de hotkey pôde ser inicializado."""


class HotkeyListener:
    """Escuta hotkeys globais e chama ``callback(key)`` em cada pressionamento.

    ``key`` é o nome configurado (ex.: ``"F9"``). Apenas as teclas presentes em
    ``bindings`` disparam o callback.
    """

    def __init__(
        self,
        bindings: dict[str, str],
        callback: HotkeyCallback,
        *,
        backend: str = "auto",
    ) -> None:
        self._keys = list(bindings.keys())
        self._callback = callback
        self._requested_backend = backend
        self._impl: _BackendBase | None = None

    @property
    def backend_name(self) -> str:
        return self._impl.name if self._impl else "none"

    def start(self) -> None:
        """Seleciona um backend e começa a escutar."""
        self._impl = self._select_backend()
        self._impl.start()
        logger.info(
            "Captura de hotkeys ativa via backend '%s' para: %s",
            self._impl.name,
            ", ".join(self._keys),
        )

    def stop(self) -> None:
        if self._impl:
            self._impl.stop()
            self._impl = None

    def _select_backend(self) -> _BackendBase:
        order: list[str]
        if self._requested_backend == "auto":
            order = ["evdev", "pynput"]
        else:
            order = [self._requested_backend]

        errors: list[str] = []
        for name in order:
            try:
                if name == "evdev":
                    return _EvdevBackend(self._keys, self._callback)
                if name == "pynput":
                    return _PynputBackend(self._keys, self._callback)
                raise HotkeyError(f"backend desconhecido: {name}")
            except HotkeyError as exc:
                errors.append(f"{name}: {exc}")
                logger.debug("Backend de hotkey '%s' indisponível: %s", name, exc)

        raise HotkeyError(
            "Nenhum backend de hotkey disponível. Detalhes: " + "; ".join(errors)
        )


class _BackendBase:
    name = "base"

    def __init__(self, keys: list[str], callback: HotkeyCallback) -> None:
        self._keys = keys
        self._callback = callback

    def start(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def stop(self) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def _fire(self, key: str) -> None:
        logger.info("Hotkey pressionada: %s", key)
        try:
            self._callback(key)
        except Exception:  # noqa: BLE001
            logger.exception("Erro no callback da hotkey %s", key)


class _EvdevBackend(_BackendBase):
    """Backend baseado em evdev (Wayland + X11)."""

    name = "evdev"

    def __init__(self, keys: list[str], callback: HotkeyCallback) -> None:
        super().__init__(keys, callback)
        try:
            import evdev  # noqa: F401
        except ImportError as exc:
            raise HotkeyError("pacote 'evdev' não instalado") from exc

        self._evdev = __import__("evdev")
        # Mapeia o nome configurado ("F9") -> código evdev (KEY_F9).
        self._code_to_key: dict[int, str] = {}
        ecodes = self._evdev.ecodes
        for key in keys:
            ecode_name = f"KEY_{key.upper()}"
            code = getattr(ecodes, ecode_name, None)
            if code is None:
                raise HotkeyError(f"tecla não suportada por evdev: {key} ({ecode_name})")
            self._code_to_key[code] = key

        self._devices = self._find_keyboards()
        if not self._devices:
            raise HotkeyError(
                "nenhum dispositivo de teclado acessível em /dev/input "
                "(adicione seu usuário ao grupo 'input')"
            )

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _find_keyboards(self) -> list[Any]:
        ecodes = self._evdev.ecodes
        keyboards: list[Any] = []
        try:
            paths = self._evdev.list_devices()
        except Exception as exc:  # noqa: BLE001
            raise HotkeyError(f"não foi possível listar dispositivos: {exc}") from exc

        for path in paths:
            try:
                dev = self._evdev.InputDevice(path)
            except (PermissionError, OSError):
                continue
            caps = dev.capabilities()
            keys = caps.get(ecodes.EV_KEY, [])
            # Um teclado "de verdade" possui as teclas que nos interessam.
            if any(code in keys for code in self._code_to_key):
                keyboards.append(dev)
            else:
                dev.close()
        return keyboards

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="hotkeys-evdev", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        import selectors

        selector = selectors.DefaultSelector()
        for dev in self._devices:
            selector.register(dev, selectors.EVENT_READ)

        ecodes = self._evdev.ecodes
        try:
            while not self._stop.is_set():
                for selector_key, _mask in selector.select(timeout=0.5):
                    device = selector_key.fileobj
                    try:
                        for event in device.read():
                            if event.type != ecodes.EV_KEY:
                                continue
                            # value == 1 -> key down (ignora repeat/up)
                            if event.value != 1:
                                continue
                            key = self._code_to_key.get(event.code)
                            if key is not None:
                                self._fire(key)
                    except OSError:
                        # Dispositivo removido (ex.: teclado desconectado).
                        logger.warning("Dispositivo de entrada removido: %s", device.path)
                        selector.unregister(device)
        finally:
            selector.close()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        for dev in self._devices:
            try:
                dev.close()
            except Exception:  # noqa: BLE001
                pass


class _PynputBackend(_BackendBase):
    """Backend baseado em pynput (X11)."""

    name = "pynput"

    def __init__(self, keys: list[str], callback: HotkeyCallback) -> None:
        super().__init__(keys, callback)
        try:
            from pynput import keyboard
        except ImportError as exc:
            raise HotkeyError("pacote 'pynput' não instalado (pip install '.[x11]')") from exc

        self._keyboard = keyboard
        self._name_to_key: dict[Any, str] = {}
        for key in keys:
            resolved = self._resolve(keyboard, key)
            if resolved is None:
                raise HotkeyError(f"tecla não suportada por pynput: {key}")
            self._name_to_key[resolved] = key
        self._listener: Any = None

    @staticmethod
    def _resolve(keyboard: Any, key: str) -> Any:
        attr = getattr(keyboard.Key, key.lower(), None)
        if attr is not None:
            return attr
        if len(key) == 1:
            return keyboard.KeyCode.from_char(key.lower())
        return None

    def start(self) -> None:
        self._listener = self._keyboard.Listener(on_press=self._on_press)
        self._listener.start()

    def _on_press(self, key: Any) -> None:
        name = self._name_to_key.get(key)
        if name is not None:
            self._fire(name)

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None
