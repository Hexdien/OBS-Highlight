"""Testes de carregamento e validação de configuração."""

from __future__ import annotations

from pathlib import Path

import pytest

from highlight_daemon.plugins.config import (
    ConfigError,
    load_config,
)

VALID_YAML = """
obs:
  host: "127.0.0.1"
  port: 4455
  password: "secret"
hotkeys:
  backend: "evdev"
  bindings:
    F9: "highlight"
    F10: "funny"
markers:
  types:
    highlight:
      label: "Highlight"
      emoji: "⭐"
    funny:
      label: "Funny"
      emoji: "😂"
overlay:
  backend: "notify"
  duration_ms: 1000
output:
  directory: "alongside"
  formats: ["json", "csv", "md"]
logging:
  level: "DEBUG"
"""


def _write(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    return path


def test_load_valid_config(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, VALID_YAML))
    assert cfg.obs.host == "127.0.0.1"
    assert cfg.obs.port == 4455
    assert cfg.obs.password == "secret"
    assert cfg.hotkeys.bindings == {"F9": "highlight", "F10": "funny"}
    assert cfg.markers.types["highlight"].emoji == "⭐"
    assert cfg.overlay.duration_ms == 1000
    assert cfg.output.formats == ["json", "csv", "md"]
    assert cfg.logging.level == "DEBUG"


def test_marker_for_key(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, VALID_YAML))
    marker = cfg.marker_for_key("F9")
    assert marker is not None
    assert marker.label == "Highlight"
    assert cfg.marker_for_key("F1") is None


def test_env_overrides_password(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HIGHLIGHT_DAEMON_OBS_PASSWORD", "from-env")
    cfg = load_config(_write(tmp_path, VALID_YAML))
    assert cfg.obs.password == "from-env"


def test_binding_to_unknown_type_fails(tmp_path: Path) -> None:
    bad = VALID_YAML.replace('F10: "funny"', 'F10: "inexistente"')
    with pytest.raises(ConfigError, match="inexistente"):
        load_config(_write(tmp_path, bad))


def test_invalid_overlay_backend_fails(tmp_path: Path) -> None:
    bad = VALID_YAML.replace('backend: "notify"', 'backend: "holograma"')
    with pytest.raises(ConfigError, match="overlay.backend"):
        load_config(_write(tmp_path, bad))


def test_empty_bindings_fails(tmp_path: Path) -> None:
    content = """
hotkeys:
  bindings: {}
markers:
  types:
    highlight:
      label: "Highlight"
      emoji: "⭐"
"""
    with pytest.raises(ConfigError, match="Nenhuma hotkey"):
        load_config(_write(tmp_path, content))


def test_unknown_format_fails(tmp_path: Path) -> None:
    bad = VALID_YAML.replace('["json", "csv", "md"]', '["json", "xml"]')
    with pytest.raises(ConfigError, match="xml"):
        load_config(_write(tmp_path, bad))


def test_missing_file_raises() -> None:
    with pytest.raises(ConfigError):
        load_config("/caminho/que/nao/existe/config.yaml")
