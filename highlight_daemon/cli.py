"""Interface de linha de comando do Highlight Daemon.

Comandos:
    highlight-daemon start    Inicia o daemon (foreground por padrão).
    highlight-daemon stop     Para uma instância em execução.
    highlight-daemon status   Mostra o estado atual.
    highlight-daemon config   Mostra/cria a configuração.
    highlight-daemon version  Mostra a versão.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import sys
from pathlib import Path

from . import __version__
from .plugins.config import (
    ConfigError,
    find_config_path,
    load_config,
)
from .plugins.logger import setup_logging

_PACKAGE_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLE_CONFIG = _PACKAGE_ROOT / "config" / "config.example.yaml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="highlight-daemon",
        description="Marcadores automáticos para gravações do OBS Studio.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "-c", "--config", metavar="CAMINHO", help="caminho do arquivo de configuração"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="inicia o daemon")
    p_start.add_argument(
        "-b", "--background", action="store_true",
        help="executa em segundo plano (daemoniza o processo)",
    )

    sub.add_parser("stop", help="para o daemon em execução")
    sub.add_parser("status", help="mostra o estado do daemon")

    p_config = sub.add_parser("config", help="mostra ou cria a configuração")
    p_config.add_argument(
        "--init", action="store_true",
        help="cria config/config.yaml a partir do exemplo",
    )

    sub.add_parser("version", help="mostra a versão")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "start": cmd_start,
        "stop": cmd_stop,
        "status": cmd_status,
        "config": cmd_config,
        "version": cmd_version,
    }
    handler = handlers[args.command]
    try:
        return handler(args)
    except ConfigError as exc:
        print(f"Erro de configuração: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


# -- comandos -------------------------------------------------------------


def cmd_version(_args: argparse.Namespace) -> int:
    print(f"highlight-daemon {__version__}")
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    if args.init:
        target = Path.cwd() / "config" / "config.yaml"
        if target.exists():
            print(f"Já existe: {target}")
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(_EXAMPLE_CONFIG, target)
        print(f"Configuração criada em: {target}")
        print("Edite-a com a porta/senha do seu OBS WebSocket.")
        return 0

    path = find_config_path(args.config)
    print(f"# Configuração ativa: {path}\n")
    print(path.read_text(encoding="utf-8"))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    from .pidfile import PidFile

    config = load_config(args.config)
    pid_file = PidFile(config.daemon.pid_file)
    status = pid_file.status()
    if status.running:
        print(f"● Highlight Daemon EM EXECUÇÃO (PID {status.pid})")
        return 0
    print("○ Highlight Daemon parado")
    if status.pid is not None:
        print(f"  (arquivo de PID obsoleto encontrado: {config.daemon.pid_file})")
    return 3


def cmd_stop(args: argparse.Namespace) -> int:
    from .pidfile import PidFile

    config = load_config(args.config)
    pid_file = PidFile(config.daemon.pid_file)
    status = pid_file.status()
    if not status.running:
        print("Nenhuma instância em execução.")
        return 1
    print(f"Parando instância (PID {status.pid})...")
    if pid_file.terminate():
        print("Parado.")
        return 0
    print("Não foi possível parar a instância no tempo esperado.", file=sys.stderr)
    return 1


def cmd_start(args: argparse.Namespace) -> int:
    from .daemon import HighlightDaemon
    from .pidfile import PidFile
    from .plugins.hotkeys import HotkeyError

    config = load_config(args.config)
    setup_logging(
        level=config.logging.level,
        directory=config.logging.directory,
        max_bytes=config.logging.max_bytes,
        backup_count=config.logging.backup_count,
        console=config.logging.console and not args.background,
    )

    pid_file = PidFile(config.daemon.pid_file)
    try:
        pid_file.acquire()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.background:
        _daemonize()
        # Após o fork, reescreve o PID (mudou) e revalida.
        pid_file.path.write_text(str(os.getpid()), encoding="utf-8")

    daemon = HighlightDaemon(config)

    def _handle_signal(signum: int, _frame: object) -> None:
        daemon.stop()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    try:
        daemon.run()
    except HotkeyError as exc:
        print(f"\nNão foi possível iniciar a captura de hotkeys:\n  {exc}\n", file=sys.stderr)
        print(
            "Soluções:\n"
            "  • evdev (recomendado): entre no grupo 'input' e reentre na sessão:\n"
            "        sudo usermod -aG input \"$USER\"\n"
            "        newgrp input        # ativa o grupo no shell atual (ou faça logout/login)\n"
            "  • pynput (X11): pip install -e \".[x11]\"",
            file=sys.stderr,
        )
        return 1
    finally:
        pid_file.release()
    return 0


def _daemonize() -> None:
    """Double-fork clássico para destacar o processo do terminal."""
    if os.fork() > 0:
        os._exit(0)
    os.setsid()
    if os.fork() > 0:
        os._exit(0)
    sys.stdout.flush()
    sys.stderr.flush()
    devnull = os.open(os.devnull, os.O_RDWR)
    os.dup2(devnull, sys.stdin.fileno())
    os.dup2(devnull, sys.stdout.fileno())
    os.dup2(devnull, sys.stderr.fileno())


if __name__ == "__main__":
    raise SystemExit(main())
