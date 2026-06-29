"""Carregamento e validação da configuração.

A configuração é lida de um arquivo YAML e convertida em dataclasses tipadas,
de modo que o restante do código nunca lide com dicionários soltos. Segredos
(senha do OBS) podem ser fornecidos via variável de ambiente para evitar
versionamento em texto puro.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

__all__ = [
    "Config",
    "OBSConfig",
    "HotkeysConfig",
    "MarkerType",
    "MarkersConfig",
    "OverlayConfig",
    "OutputConfig",
    "LoggingConfig",
    "DaemonConfig",
    "ConfigError",
    "load_config",
    "find_config_path",
]

# Variáveis de ambiente que sobrescrevem valores do arquivo.
ENV_CONFIG_PATH = "HIGHLIGHT_DAEMON_CONFIG"
ENV_OBS_PASSWORD = "HIGHLIGHT_DAEMON_OBS_PASSWORD"
ENV_DOTENV_PATH = "HIGHLIGHT_DAEMON_ENV"  # caminho explícito de um arquivo .env

_PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def _parse_dotenv(text: str) -> dict[str, str]:
    """Parser mínimo de arquivos .env (KEY=VALUE).

    Suporta: linhas em branco, comentários ``#``, prefixo ``export`` e valores
    entre aspas simples ou duplas. Não faz interpolação de variáveis.
    """
    result: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            result[key] = value
    return result


def _load_dotenv() -> None:
    """Carrega arquivos .env no ambiente do processo (sem sobrescrever o já definido).

    Permite que segredos (ex.: a senha do OBS) funcionem independentemente de como
    o programa é iniciado — terminal, wofi, systemd, etc. Variáveis já presentes
    em ``os.environ`` têm prioridade sobre o .env.

    Ordem de busca (todos os encontrados são lidos; o primeiro vence por chave):
        1. ``$HIGHLIGHT_DAEMON_ENV`` (caminho explícito)
        2. ``./.env`` (diretório de trabalho)
        3. ``~/.config/highlight-daemon/.env``
        4. ``<repo>/.env``
    """
    candidates: list[Path] = []
    if explicit := os.environ.get(ENV_DOTENV_PATH):
        candidates.append(Path(explicit).expanduser())
    candidates.append(Path.cwd() / ".env")
    candidates.append(Path.home() / ".config" / "highlight-daemon" / ".env")
    candidates.append(_PACKAGE_ROOT / ".env")

    seen: set[Path] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved in seen or not candidate.is_file():
            continue
        seen.add(resolved)
        try:
            values = _parse_dotenv(candidate.read_text(encoding="utf-8"))
        except OSError:
            continue
        for key, value in values.items():
            os.environ.setdefault(key, value)


class ConfigError(Exception):
    """Erro de configuração inválida ou ausente."""


@dataclass(slots=True)
class OBSConfig:
    host: str = "localhost"
    port: int = 4455
    password: str = ""
    reconnect_interval: float = 3.0
    request_timeout: float = 5.0


@dataclass(slots=True)
class HotkeysConfig:
    backend: str = "auto"  # auto | evdev | pynput
    bindings: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class MarkerType:
    key: str       # identificador (ex.: "highlight")
    label: str     # rótulo exibido (ex.: "Highlight")
    emoji: str     # emoji (ex.: "⭐")


@dataclass(slots=True)
class MarkersConfig:
    types: dict[str, MarkerType] = field(default_factory=dict)


@dataclass(slots=True)
class OverlayConfig:
    backend: str = "auto"  # auto | notify | tk | none
    duration_ms: int = 1000
    position: str = "top-right"
    message: str = "{emoji} {label} salvo"


@dataclass(slots=True)
class OutputConfig:
    directory: str = "alongside"
    formats: list[str] = field(default_factory=lambda: ["json", "csv", "md"])
    filename_pattern: str = "{stem}"


@dataclass(slots=True)
class LoggingConfig:
    level: str = "INFO"
    directory: str = "logs"
    max_bytes: int = 5 * 1024 * 1024
    backup_count: int = 5
    console: bool = True


@dataclass(slots=True)
class DaemonConfig:
    pid_file: str = "logs/highlight-daemon.pid"


@dataclass(slots=True)
class Config:
    """Configuração completa, já validada."""

    obs: OBSConfig = field(default_factory=OBSConfig)
    hotkeys: HotkeysConfig = field(default_factory=HotkeysConfig)
    markers: MarkersConfig = field(default_factory=MarkersConfig)
    overlay: OverlayConfig = field(default_factory=OverlayConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    daemon: DaemonConfig = field(default_factory=DaemonConfig)
    source_path: Path | None = None

    def marker_for_key(self, key: str) -> MarkerType | None:
        """Resolve o :class:`MarkerType` associado a uma tecla, se houver."""
        type_key = self.hotkeys.bindings.get(key)
        if type_key is None:
            return None
        return self.markers.types.get(type_key)


def find_config_path(explicit: str | os.PathLike[str] | None = None) -> Path:
    """Descobre qual arquivo de configuração usar.

    Ordem de prioridade:
        1. ``explicit`` (ex.: flag --config)
        2. ``$HIGHLIGHT_DAEMON_CONFIG``
        3. ``./config/config.yaml``
        4. ``~/.config/highlight-daemon/config.yaml``
        5. ``<repo>/config/config.example.yaml`` (fallback)
    """
    # Um caminho explícito (flag/env) deve existir — não cair em fallback.
    explicit_path = explicit or os.environ.get(ENV_CONFIG_PATH)
    if explicit_path:
        path = Path(explicit_path).expanduser()
        if path.is_file():
            return path
        raise ConfigError(f"Arquivo de configuração não encontrado: {path}")

    candidates: list[Path] = []
    candidates.append(Path.cwd() / "config" / "config.yaml")
    candidates.append(Path.home() / ".config" / "highlight-daemon" / "config.yaml")
    candidates.append(_PACKAGE_ROOT / "config" / "config.example.yaml")

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    raise ConfigError(
        "Nenhum arquivo de configuração encontrado. Crie 'config/config.yaml' "
        "(copie de config/config.example.yaml) ou use --config."
    )


def load_config(path: str | os.PathLike[str] | None = None) -> Config:
    """Carrega, valida e retorna a configuração.

    Raises:
        ConfigError: se o arquivo for inválido.
    """
    _load_dotenv()
    config_path = find_config_path(path)
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido em {config_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"Configuração em {config_path} deve ser um mapa YAML.")

    config = _build_config(raw)
    config.source_path = config_path

    # Sobrescrita de segredo via ambiente.
    if env_pw := os.environ.get(ENV_OBS_PASSWORD):
        config.obs.password = env_pw

    _validate(config)
    return config


def _section(raw: dict[str, Any], key: str) -> dict[str, Any]:
    value = raw.get(key, {})
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"Seção '{key}' deve ser um mapa.")
    return value


def _build_config(raw: dict[str, Any]) -> Config:
    # NB: dataclasses com slots=True não expõem os defaults como atributos de
    # classe, então usamos instâncias-default como fonte dos valores padrão.
    d = Config()

    obs_raw = _section(raw, "obs")
    obs = OBSConfig(
        host=str(obs_raw.get("host", d.obs.host)),
        port=int(obs_raw.get("port", d.obs.port)),
        password=str(obs_raw.get("password", "") or ""),
        reconnect_interval=float(obs_raw.get("reconnect_interval", d.obs.reconnect_interval)),
        request_timeout=float(obs_raw.get("request_timeout", d.obs.request_timeout)),
    )

    hotkeys_raw = _section(raw, "hotkeys")
    bindings_raw = hotkeys_raw.get("bindings", {}) or {}
    if not isinstance(bindings_raw, dict):
        raise ConfigError("hotkeys.bindings deve ser um mapa de tecla -> tipo.")
    bindings = {str(k): str(v) for k, v in bindings_raw.items()}
    hotkeys = HotkeysConfig(
        backend=str(hotkeys_raw.get("backend", d.hotkeys.backend)),
        bindings=bindings,
    )

    markers_raw = _section(raw, "markers")
    types_raw = markers_raw.get("types", {}) or {}
    if not isinstance(types_raw, dict):
        raise ConfigError("markers.types deve ser um mapa.")
    types: dict[str, MarkerType] = {}
    for key, spec in types_raw.items():
        if not isinstance(spec, dict):
            raise ConfigError(f"markers.types.{key} deve ser um mapa.")
        types[str(key)] = MarkerType(
            key=str(key),
            label=str(spec.get("label", key)),
            emoji=str(spec.get("emoji", "")),
        )
    markers = MarkersConfig(types=types)

    overlay_raw = _section(raw, "overlay")
    overlay = OverlayConfig(
        backend=str(overlay_raw.get("backend", d.overlay.backend)),
        duration_ms=int(overlay_raw.get("duration_ms", d.overlay.duration_ms)),
        position=str(overlay_raw.get("position", d.overlay.position)),
        message=str(overlay_raw.get("message", d.overlay.message)),
    )

    output_raw = _section(raw, "output")
    formats_raw = output_raw.get("formats", d.output.formats) or []
    if not isinstance(formats_raw, list):
        raise ConfigError("output.formats deve ser uma lista.")
    output = OutputConfig(
        directory=str(output_raw.get("directory", d.output.directory)),
        formats=[str(f).lower() for f in formats_raw],
        filename_pattern=str(output_raw.get("filename_pattern", d.output.filename_pattern)),
    )

    logging_raw = _section(raw, "logging")
    log_cfg = LoggingConfig(
        level=str(logging_raw.get("level", d.logging.level)),
        directory=str(logging_raw.get("directory", d.logging.directory)),
        max_bytes=int(logging_raw.get("max_bytes", d.logging.max_bytes)),
        backup_count=int(logging_raw.get("backup_count", d.logging.backup_count)),
        console=bool(logging_raw.get("console", d.logging.console)),
    )

    daemon_raw = _section(raw, "daemon")
    daemon = DaemonConfig(pid_file=str(daemon_raw.get("pid_file", d.daemon.pid_file)))

    return Config(
        obs=obs,
        hotkeys=hotkeys,
        markers=markers,
        overlay=overlay,
        output=output,
        logging=log_cfg,
        daemon=daemon,
    )


_VALID_HOTKEY_BACKENDS = {"auto", "evdev", "pynput"}
_VALID_OVERLAY_BACKENDS = {"auto", "notify", "tk", "none"}
_VALID_FORMATS = {"json", "csv", "md"}


def _validate(config: Config) -> None:
    if not (1 <= config.obs.port <= 65535):
        raise ConfigError(f"obs.port inválido: {config.obs.port}")

    if config.hotkeys.backend not in _VALID_HOTKEY_BACKENDS:
        raise ConfigError(
            f"hotkeys.backend inválido: {config.hotkeys.backend!r} "
            f"(use um de {sorted(_VALID_HOTKEY_BACKENDS)})"
        )

    if config.overlay.backend not in _VALID_OVERLAY_BACKENDS:
        raise ConfigError(
            f"overlay.backend inválido: {config.overlay.backend!r} "
            f"(use um de {sorted(_VALID_OVERLAY_BACKENDS)})"
        )

    if not config.hotkeys.bindings:
        raise ConfigError("Nenhuma hotkey configurada em hotkeys.bindings.")

    # Toda hotkey deve apontar para um tipo existente.
    for key, type_key in config.hotkeys.bindings.items():
        if type_key not in config.markers.types:
            raise ConfigError(
                f"Hotkey {key!r} aponta para o tipo {type_key!r}, que não existe "
                f"em markers.types ({sorted(config.markers.types)})."
            )

    unknown_formats = set(config.output.formats) - _VALID_FORMATS
    if unknown_formats:
        raise ConfigError(
            f"output.formats contém formatos desconhecidos: {sorted(unknown_formats)} "
            f"(suportados: {sorted(_VALID_FORMATS)})"
        )

    if config.overlay.duration_ms <= 0:
        raise ConfigError("overlay.duration_ms deve ser positivo.")
