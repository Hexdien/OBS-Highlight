"""Módulos (plugins) do Highlight Daemon.

Cada plugin encapsula uma responsabilidade isolada e se comunica com o restante
do sistema através do :mod:`highlight_daemon.plugins.events` (event bus), de modo
que novos módulos (Whisper, FFmpeg, DaVinci, API REST...) possam ser adicionados
sem acoplar diretamente ao núcleo.
"""

from __future__ import annotations
