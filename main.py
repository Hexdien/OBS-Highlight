#!/usr/bin/env python3
"""Ponto de entrada conveniente para executar o daemon sem instalar o pacote.

Equivalente a usar o comando ``highlight-daemon`` (definido em pyproject.toml).

Exemplos:
    python main.py start
    python main.py status
    python main.py config --init
"""

from __future__ import annotations

import sys

from highlight_daemon.cli import main

if __name__ == "__main__":
    sys.exit(main())
