"""Cliente do OBS WebSocket (protocolo v5).

Responsabilidades:
    * conectar automaticamente ao OBS e reconectar caso ele reinicie;
    * traduzir eventos do OBS (RecordStateChanged) em eventos internos
      (:class:`EventType.RECORD_STARTED` / ``RECORD_STOPPED``);
    * fornecer o **timecode oficial da gravação** sob demanda, consultando o OBS
      (``GetRecordStatus.output_timecode``) — nunca o relógio do sistema.

A conexão é supervisionada por uma thread dedicada que detecta quedas e
reconecta com backoff fixo.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from ..timecode import normalize_timecode
from .config import OBSConfig
from .events import (
    EventBus,
    EventType,
    RecordStartedPayload,
    RecordStoppedPayload,
)

logger = logging.getLogger(__name__)

__all__ = ["OBSClient"]

# Estados reportados pelo OBS no evento RecordStateChanged.
_STATE_STARTED = "OBS_WEBSOCKET_OUTPUT_STARTED"
_STATE_STOPPED = "OBS_WEBSOCKET_OUTPUT_STOPPED"


class OBSClient:
    """Wrapper de alto nível sobre ``obsws-python`` com reconexão automática."""

    def __init__(self, config: OBSConfig, bus: EventBus) -> None:
        self._cfg = config
        self._bus = bus
        self._req: Any = None       # obsws_python.ReqClient
        self._events: Any = None    # obsws_python.EventClient
        self._connected = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._waiting_logged = False  # evita repetir "aguardando OBS" a cada retry

    # -- ciclo de vida ----------------------------------------------------

    def start(self) -> None:
        """Inicia a thread supervisora de conexão."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._supervise, name="obs-supervisor", daemon=True
        )
        self._thread.start()
        logger.info("Supervisor de conexão OBS iniciado (%s:%s)", self._cfg.host, self._cfg.port)

    def stop(self) -> None:
        """Para a supervisão e fecha a conexão."""
        self._stop.set()
        self._disconnect()
        if self._thread:
            self._thread.join(timeout=2.0)

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    # -- API pública ------------------------------------------------------

    def get_record_timecode(self) -> str | None:
        """Retorna o timecode atual da gravação como ``HH:MM:SS``.

        Consulta ``GetRecordStatus`` no OBS. Retorna ``None`` se não houver
        gravação ativa ou se a consulta falhar.
        """
        with self._lock:
            req = self._req
        if req is None:
            logger.warning("get_record_timecode chamado sem conexão com o OBS")
            return None
        try:
            status = req.get_record_status()
        except Exception:  # noqa: BLE001
            logger.exception("Falha ao consultar GetRecordStatus")
            return None

        if not getattr(status, "output_active", False):
            logger.debug("GetRecordStatus: gravação não está ativa")
            return None

        raw = getattr(status, "output_timecode", None)
        if not raw:
            return None
        try:
            return normalize_timecode(str(raw))
        except ValueError:
            logger.warning("Timecode do OBS em formato inesperado: %r", raw)
            return None

    def is_recording(self) -> bool:
        with self._lock:
            req = self._req
        if req is None:
            return False
        try:
            return bool(getattr(req.get_record_status(), "output_active", False))
        except Exception:  # noqa: BLE001
            return False

    # -- internals --------------------------------------------------------

    def _supervise(self) -> None:
        """Loop que mantém a conexão viva, reconectando quando necessário."""
        while not self._stop.is_set():
            if not self._connected.is_set():
                self._try_connect()
            else:
                # Health check leve: se falhar, considera desconectado.
                if not self._healthy():
                    logger.warning("Conexão com o OBS perdida; tentando reconectar")
                    self._handle_disconnect()
            # Espera com possibilidade de interrupção.
            self._stop.wait(self._cfg.reconnect_interval)

    def _healthy(self) -> bool:
        with self._lock:
            req = self._req
        if req is None:
            return False
        try:
            req.get_version()
            return True
        except Exception:  # noqa: BLE001
            return False

    def _try_connect(self) -> None:
        try:
            import obsws_python as obsws
        except ImportError:  # pragma: no cover - dependência obrigatória
            logger.error("Pacote 'obsws-python' não instalado. pip install obsws-python")
            self._stop.wait(self._cfg.reconnect_interval)
            return

        try:
            req = obsws.ReqClient(
                host=self._cfg.host,
                port=self._cfg.port,
                password=self._cfg.password,
                timeout=self._cfg.request_timeout,
            )
            events = obsws.EventClient(
                host=self._cfg.host,
                port=self._cfg.port,
                password=self._cfg.password,
            )
            events.callback.register(self._on_record_state_changed)
        except Exception as exc:  # noqa: BLE001
            if not self._waiting_logged:
                logger.warning(
                    "OBS indisponível em %s:%s (%s). Aguardando... "
                    "(reconectando a cada %.0fs)",
                    self._cfg.host,
                    self._cfg.port,
                    type(exc).__name__,
                    self._cfg.reconnect_interval,
                )
                self._waiting_logged = True
            else:
                logger.debug("Tentativa de conexão com o OBS falhou: %s", exc)
            return

        with self._lock:
            self._req = req
            self._events = events
        self._connected.set()
        self._waiting_logged = False
        logger.info("Conectado ao OBS WebSocket em %s:%s", self._cfg.host, self._cfg.port)
        self._bus.emit(EventType.OBS_CONNECTED)

        # Se já estava gravando quando conectamos, sinaliza início.
        if self.is_recording():
            logger.info("OBS já estava gravando ao conectar")
            self._bus.emit(
                EventType.RECORD_STARTED,
                RecordStartedPayload(output_path=None),
            )

    def _handle_disconnect(self) -> None:
        self._disconnect()
        self._bus.emit(EventType.OBS_DISCONNECTED)

    def _disconnect(self) -> None:
        with self._lock:
            req, events = self._req, self._events
            self._req = None
            self._events = None
        self._connected.clear()
        for client in (events, req):
            if client is None:
                continue
            try:
                client.disconnect()
            except Exception:  # noqa: BLE001
                pass

    # -- callbacks do OBS -------------------------------------------------

    def _on_record_state_changed(self, data: Any) -> None:
        """Callback do evento RecordStateChanged do OBS."""
        state = getattr(data, "output_state", "")
        output_path = getattr(data, "output_path", None)
        logger.debug("RecordStateChanged: state=%s path=%s", state, output_path)

        if state == _STATE_STARTED:
            logger.info("Gravação iniciada (path=%s)", output_path or "<desconhecido>")
            self._bus.emit(
                EventType.RECORD_STARTED,
                RecordStartedPayload(output_path=output_path),
            )
        elif state == _STATE_STOPPED:
            logger.info("Gravação finalizada (path=%s)", output_path or "<desconhecido>")
            self._bus.emit(
                EventType.RECORD_STOPPED,
                RecordStoppedPayload(output_path=output_path),
            )
