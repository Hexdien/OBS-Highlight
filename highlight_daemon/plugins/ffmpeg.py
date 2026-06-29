"""Integração futura: geração automática de cortes via FFmpeg.

Placeholder reservado para o módulo que irá recortar clipes a partir dos
marcadores registrados (ex.: gerar um arquivo por highlight, ou um único vídeo
condensado com todos os melhores momentos).

Plano de integração:
    * ler o JSON de marcadores de uma gravação;
    * para cada marcador, calcular janela [in, out] (com padding configurável);
    * invocar ffmpeg para recortar/concatenar os trechos.
"""

from __future__ import annotations

__all__ = ["FFmpegCutter"]


class FFmpegCutter:
    """Esqueleto. A implementar quando o corte automático for adicionado."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise NotImplementedError("Integração com FFmpeg ainda não implementada.")
