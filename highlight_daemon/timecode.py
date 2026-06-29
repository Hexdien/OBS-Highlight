"""Conversões de timecode/timestamp.

O OBS reporta o tempo da gravação como ``output_timecode`` no formato
``HH:MM:SS.mmm``. Aqui normalizamos esse valor para o formato canônico
``HH:MM:SS`` usado nos arquivos gerados, sem nunca recorrer ao relógio do
sistema para obter o tempo da gravação.
"""

from __future__ import annotations

import re

__all__ = ["normalize_timecode", "seconds_to_timecode", "timecode_to_seconds"]

_TIMECODE_RE = re.compile(
    r"^\s*"
    r"(?:(?P<h>\d+):)?"      # horas (opcional)
    r"(?P<m>\d{1,2}):"        # minutos
    r"(?P<s>\d{1,2})"          # segundos
    r"(?:[.,](?P<frac>\d+))?"  # fração de segundo (opcional)
    r"\s*$"
)


def normalize_timecode(raw: str) -> str:
    """Normaliza um timecode do OBS para ``HH:MM:SS``.

    Aceita entradas como ``"00:14:55.123"``, ``"14:55"`` ou ``"1:02:03,5"``.
    A fração de segundo é descartada (truncada, não arredondada).

    Raises:
        ValueError: se ``raw`` não puder ser interpretado.
    """
    match = _TIMECODE_RE.match(raw)
    if not match:
        raise ValueError(f"timecode inválido: {raw!r}")

    hours = int(match.group("h") or 0)
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))

    # Normaliza overflow (ex.: 90s -> 1m30s) por segurança.
    total = hours * 3600 + minutes * 60 + seconds
    return seconds_to_timecode(total)


def seconds_to_timecode(total_seconds: int | float) -> str:
    """Converte um número de segundos em ``HH:MM:SS`` (segundos truncados)."""
    total = int(total_seconds)
    if total < 0:
        raise ValueError(f"segundos não podem ser negativos: {total_seconds!r}")
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def timecode_to_seconds(timecode: str) -> int:
    """Inverso de :func:`seconds_to_timecode` (fração descartada)."""
    match = _TIMECODE_RE.match(timecode)
    if not match:
        raise ValueError(f"timecode inválido: {timecode!r}")
    hours = int(match.group("h") or 0)
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    return hours * 3600 + minutes * 60 + seconds
