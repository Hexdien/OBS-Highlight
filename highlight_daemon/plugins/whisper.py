"""Integração futura: transcrição via Whisper.

Placeholder reservado para o módulo que, dado o vídeo de uma gravação e seus
marcadores, irá gerar transcrições (e, futuramente, alimentar um LLM para
sugestão automática de highlights).

Plano de integração:
    * assinar :class:`EventType.OUTPUTS_WRITTEN` no event bus;
    * transcrever os trechos em torno de cada marcador (ou o vídeo inteiro);
    * anexar o texto aos marcadores / gerar legendas (.srt).

Nada aqui é executado ainda — o módulo existe para fixar o ponto de extensão.
"""

from __future__ import annotations

__all__ = ["WhisperTranscriber"]


class WhisperTranscriber:
    """Esqueleto. A implementar quando a transcrição for adicionada."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise NotImplementedError("Integração com Whisper ainda não implementada.")
