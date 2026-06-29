"""Configuração centralizada de logging.

Fornece logs rotativos em arquivo e, opcionalmente, no console. É idempotente:
chamar :func:`setup_logging` mais de uma vez não duplica handlers.
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

__all__ = ["setup_logging"]

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_CONFIGURED = False


def setup_logging(
    *,
    level: str = "INFO",
    directory: str | Path = "logs",
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
    console: bool = True,
    filename: str = "highlight-daemon.log",
) -> Path:
    """Configura o logger raiz da aplicação.

    Returns:
        O caminho do arquivo de log.
    """
    global _CONFIGURED

    log_dir = Path(directory).expanduser()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / filename

    root = logging.getLogger()
    numeric_level = getattr(logging, str(level).upper(), logging.INFO)
    root.setLevel(numeric_level)

    if _CONFIGURED:
        # Reconfiguração: apenas atualiza o nível.
        for handler in root.handlers:
            handler.setLevel(numeric_level)
        return log_path

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    file_handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(numeric_level)
    root.addHandler(file_handler)

    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(numeric_level)
        root.addHandler(console_handler)

    # Silencia libs muito verbosas. O obsws_python registra um traceback
    # completo a cada tentativa de conexão recusada (OBS fechado); como a
    # reconexão é tratada por nós, suprimimos esse ruído.
    logging.getLogger("websocket").setLevel(logging.CRITICAL)
    logging.getLogger("obsws_python").setLevel(logging.CRITICAL)

    _CONFIGURED = True
    return log_path
