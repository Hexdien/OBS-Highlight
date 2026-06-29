"""Testes do carregamento de .env e override de senha."""

from __future__ import annotations

from pathlib import Path

import pytest

from highlight_daemon.plugins.config import _parse_dotenv, load_config

VALID_YAML = """
obs:
  port: 4455
  password: ""
hotkeys:
  bindings:
    F9: "highlight"
markers:
  types:
    highlight:
      label: "Highlight"
      emoji: "⭐"
"""


def test_parse_dotenv_basic() -> None:
    text = """
# comentário
export HIGHLIGHT_DAEMON_OBS_PASSWORD='se cr"et'
PLAIN=valor
QUOTED="com espaço"
SEM_VALOR=
linha_invalida_sem_igual
"""
    parsed = _parse_dotenv(text)
    assert parsed["HIGHLIGHT_DAEMON_OBS_PASSWORD"] == 'se cr"et'
    assert parsed["PLAIN"] == "valor"
    assert parsed["QUOTED"] == "com espaço"
    assert parsed["SEM_VALOR"] == ""
    assert "linha_invalida_sem_igual" not in parsed


def test_dotenv_supplies_password(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HIGHLIGHT_DAEMON_OBS_PASSWORD", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "HIGHLIGHT_DAEMON_OBS_PASSWORD=senha-do-dotenv\n", encoding="utf-8"
    )
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(VALID_YAML, encoding="utf-8")

    cfg = load_config(cfg_path)
    assert cfg.obs.password == "senha-do-dotenv"


def test_shell_env_wins_over_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HIGHLIGHT_DAEMON_OBS_PASSWORD", "do-shell")
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "HIGHLIGHT_DAEMON_OBS_PASSWORD=do-dotenv\n", encoding="utf-8"
    )
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(VALID_YAML, encoding="utf-8")

    cfg = load_config(cfg_path)
    assert cfg.obs.password == "do-shell"
