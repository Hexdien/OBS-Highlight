"""Integração futura: DaVinci Resolve.

Placeholder reservado para o módulo que irá importar os marcadores como
*markers* na timeline do DaVinci Resolve (via Scripting API do Resolve) ou
exportar um arquivo de marcadores compatível (ex.: EDL/.drt).

Plano de integração:
    * mapear cada marcador para um marker do Resolve no frame correspondente
      (timecode -> frame usando o frame rate do projeto);
    * usar a API de scripting do Resolve quando disponível, ou exportar EDL.
"""

from __future__ import annotations

__all__ = ["DaVinciExporter"]


class DaVinciExporter:
    """Esqueleto. A implementar quando a integração com Resolve for adicionada."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        raise NotImplementedError("Integração com DaVinci Resolve ainda não implementada.")
