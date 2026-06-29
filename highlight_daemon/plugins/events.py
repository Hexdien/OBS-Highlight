"""Event bus interno e definição dos eventos do sistema.

O daemon usa um padrão *publish/subscribe* síncrono e thread-safe para
desacoplar os produtores de eventos (OBS, hotkeys) dos consumidores
(storage, overlay, logging). Isso facilita plugar novos módulos no futuro:
basta assinar o evento desejado.
"""

from __future__ import annotations

import enum
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "EventType",
    "Event",
    "EventBus",
    "RecordStartedPayload",
    "RecordStoppedPayload",
    "HotkeyPayload",
]


class EventType(enum.Enum):
    """Tipos de evento conhecidos pelo sistema."""

    OBS_CONNECTED = "obs_connected"
    OBS_DISCONNECTED = "obs_disconnected"
    RECORD_STARTED = "record_started"
    RECORD_STOPPED = "record_stopped"
    HOTKEY_PRESSED = "hotkey_pressed"
    MARKER_CREATED = "marker_created"
    OUTPUTS_WRITTEN = "outputs_written"


@dataclass(frozen=True, slots=True)
class RecordStartedPayload:
    """Dados do início de uma gravação."""

    output_path: str | None  # Pode vir vazio do OBS no STARTED; resolvido no STOP.


@dataclass(frozen=True, slots=True)
class RecordStoppedPayload:
    """Dados do fim de uma gravação."""

    output_path: str | None


@dataclass(frozen=True, slots=True)
class HotkeyPayload:
    """Dados de uma hotkey pressionada."""

    key: str            # Ex.: "F9"
    marker_type: str    # Ex.: "highlight"


@dataclass(frozen=True, slots=True)
class Event:
    """Envelope genérico de um evento publicado no barramento."""

    type: EventType
    payload: Any = None
    meta: dict[str, Any] = field(default_factory=dict)


Subscriber = Callable[[Event], None]


class EventBus:
    """Barramento de eventos síncrono e thread-safe.

    Handlers são chamados na thread de quem publicou o evento. Exceções em um
    handler são registradas em log e não interrompem os demais.
    """

    def __init__(self) -> None:
        self._subscribers: dict[EventType, list[Subscriber]] = {}
        self._lock = threading.RLock()

    def subscribe(self, event_type: EventType, handler: Subscriber) -> None:
        """Registra ``handler`` para ser chamado em eventos de ``event_type``."""
        with self._lock:
            self._subscribers.setdefault(event_type, []).append(handler)
        logger.debug("Handler %s assinou %s", getattr(handler, "__qualname__", handler), event_type)

    def unsubscribe(self, event_type: EventType, handler: Subscriber) -> None:
        """Remove um handler previamente registrado (no-op se não existir)."""
        with self._lock:
            handlers = self._subscribers.get(event_type)
            if handlers and handler in handlers:
                handlers.remove(handler)

    def publish(self, event: Event) -> None:
        """Publica ``event``, invocando todos os handlers assinantes."""
        with self._lock:
            handlers = list(self._subscribers.get(event.type, ()))
        logger.debug("Publicando %s para %d handler(s)", event.type, len(handlers))
        for handler in handlers:
            try:
                handler(event)
            except Exception:  # noqa: BLE001 — um handler ruim não pode derrubar o bus
                logger.exception("Erro no handler de %s", event.type)

    def emit(self, event_type: EventType, payload: Any = None, **meta: Any) -> None:
        """Atalho para publicar um evento sem construir :class:`Event` manualmente."""
        self.publish(Event(type=event_type, payload=payload, meta=meta))
