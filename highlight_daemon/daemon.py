"""Orquestrador do Highlight Daemon.

Conecta os plugins entre si através do event bus e mantém o processo vivo:

    OBSClient  --(RECORD_STARTED/STOPPED)-->  Daemon
    Hotkeys    --(HOTKEY_PRESSED)--------->   Daemon
    Daemon     --consulta timecode-------->   OBSClient
    Daemon     --grava marcador----------->   MarkerSession (storage)
    Daemon     --confirma------------------>  Overlay

O fluxo de gravação:
    * RECORD_STARTED  -> abre uma nova MarkerSession;
    * HOTKEY_PRESSED  -> consulta o timecode no OBS, cria o marcador, mostra overlay;
    * RECORD_STOPPED  -> finaliza a sessão (gera JSON/CSV/MD) e a fecha.
"""

from __future__ import annotations

import logging
import threading

from .plugins.config import Config
from .plugins.events import (
    Event,
    EventBus,
    EventType,
    HotkeyPayload,
    RecordStartedPayload,
    RecordStoppedPayload,
)
from .plugins.hotkeys import HotkeyError, HotkeyListener
from .plugins.obs import OBSClient
from .plugins.overlay import create_overlay
from .plugins.storage import MarkerSession

logger = logging.getLogger(__name__)

__all__ = ["HighlightDaemon"]


class HighlightDaemon:
    """Ciclo de vida e coordenação de todos os componentes."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._bus = EventBus()
        self._obs = OBSClient(config.obs, self._bus)
        self._overlay = create_overlay(config.overlay)
        self._hotkeys = HotkeyListener(
            config.hotkeys.bindings,
            self._on_hotkey,
            backend=config.hotkeys.backend,
        )
        self._session: MarkerSession | None = None
        self._session_lock = threading.Lock()
        self._shutdown = threading.Event()

        self._bus.subscribe(EventType.RECORD_STARTED, self._on_record_started)
        self._bus.subscribe(EventType.RECORD_STOPPED, self._on_record_stopped)

    # -- ciclo de vida ----------------------------------------------------

    def run(self) -> None:
        """Inicia todos os componentes e bloqueia até receber sinal de parada."""
        logger.info("Highlight Daemon iniciando (overlay=%s)", self._overlay.name)
        self._obs.start()
        try:
            self._hotkeys.start()
        except HotkeyError:
            logger.exception(
                "Não foi possível iniciar a captura de hotkeys. "
                "Verifique permissões (grupo 'input') ou instale '.[x11]'."
            )
            self._obs.stop()
            raise

        logger.info("Highlight Daemon pronto. Aguardando gravações...")
        try:
            self._shutdown.wait()
        finally:
            self.stop()

    def stop(self) -> None:
        """Para tudo de forma ordenada (idempotente)."""
        if self._shutdown.is_set() and self._session is None:
            # Já parado.
            pass
        logger.info("Encerrando Highlight Daemon...")
        self._shutdown.set()

        # Se uma gravação ainda estava em andamento, tenta salvar o que houver.
        with self._session_lock:
            session = self._session
            self._session = None
        if session is not None and session.count > 0:
            logger.info("Salvando %d marcador(es) pendente(s) no encerramento", session.count)
            try:
                session.finalize()
            except Exception:  # noqa: BLE001
                logger.exception("Falha ao salvar marcadores pendentes")

        self._hotkeys.stop()
        self._obs.stop()
        self._overlay.close()

    # -- handlers de eventos ----------------------------------------------

    def _on_record_started(self, event: Event) -> None:
        payload = event.payload
        output_path = payload.output_path if isinstance(payload, RecordStartedPayload) else None
        with self._session_lock:
            self._session = MarkerSession(self._config.output, output_path)
        logger.info("Nova sessão de marcadores aberta (vídeo=%s)", output_path or "<pendente>")

    def _on_record_stopped(self, event: Event) -> None:
        payload = event.payload
        output_path = payload.output_path if isinstance(payload, RecordStoppedPayload) else None
        with self._session_lock:
            session = self._session
            self._session = None
        if session is None:
            logger.warning("RECORD_STOPPED sem sessão ativa; ignorando")
            return
        session.set_video_path(output_path)
        try:
            written = session.finalize()
        except Exception:  # noqa: BLE001
            logger.exception("Falha ao gerar arquivos da gravação")
            return
        logger.info(
            "Gravação finalizada: %d marcador(es), %d arquivo(s) gerado(s)",
            session.count,
            len(written),
        )
        self._bus.emit(EventType.OUTPUTS_WRITTEN, written)

    def _on_hotkey(self, key: str) -> None:
        """Chamado pela thread de hotkeys quando uma tecla mapeada é pressionada."""
        marker_type = self._config.marker_for_key(key)
        if marker_type is None:
            logger.debug("Hotkey %s sem tipo associado; ignorando", key)
            return

        self._bus.emit(
            EventType.HOTKEY_PRESSED,
            HotkeyPayload(key=key, marker_type=marker_type.key),
        )

        with self._session_lock:
            session = self._session
        if session is None:
            logger.info("Hotkey %s ignorada: nenhuma gravação em andamento", key)
            return

        timecode = self._obs.get_record_timecode()
        if timecode is None:
            logger.warning("Não foi possível obter o timecode do OBS para a hotkey %s", key)
            return

        marker = session.add(
            timestamp=timecode,
            label=marker_type.label,
            emoji=marker_type.emoji,
        )
        logger.info("Marcador registrado: %s %s @ %s", marker.emoji, marker.label, marker.timestamp)
        self._bus.emit(EventType.MARKER_CREATED, marker)

        message = self._config.overlay.message.format(
            emoji=marker_type.emoji,
            label=marker_type.label,
        )
        self._overlay.notify(message)
