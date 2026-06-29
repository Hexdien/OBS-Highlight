"""Persistência de marcadores e geração dos arquivos auxiliares.

Uma :class:`MarkerSession` representa uma gravação: acumula os marcadores em
memória (e persiste incrementalmente em JSON, para resistir a um crash) e, ao
final, gera os arquivos auxiliares (JSON/CSV/MD) ao lado do vídeo.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .config import OutputConfig

logger = logging.getLogger(__name__)

__all__ = ["Marker", "MarkerSession", "write_outputs"]


@dataclass(slots=True)
class Marker:
    """Um marcador registrado durante a gravação."""

    timestamp: str   # tempo da gravação no OBS, "HH:MM:SS"
    label: str       # ex.: "Highlight"
    emoji: str       # ex.: "⭐"
    real_time: str   # ISO-8601 do relógio (apenas referência humana)
    video: str       # nome do arquivo de vídeo (ex.: "Gameplay_023.mkv")

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def _resolve_output_dir(cfg: OutputConfig, video_path: Path | None) -> Path:
    """Determina o diretório onde os arquivos auxiliares serão gravados."""
    if cfg.directory == "alongside":
        if video_path is not None:
            return video_path.parent
        # Sem caminho de vídeo conhecido: cai para ./outputs.
        return Path.cwd() / "outputs"
    return Path(cfg.directory).expanduser()


def _stem_for(video_path: Path | None) -> str:
    if video_path is not None:
        return video_path.stem
    return f"recording_{datetime.now():%Y%m%d_%H%M%S}"


class MarkerSession:
    """Coleção de marcadores de uma única gravação.

    Thread-safe: hotkeys são adicionadas de uma thread, enquanto o evento de
    fim de gravação (que finaliza a sessão) chega de outra.
    """

    def __init__(self, output_cfg: OutputConfig, video_path: str | None = None) -> None:
        self._cfg = output_cfg
        self._markers: list[Marker] = []
        self._lock = threading.Lock()
        self.video_path: Path | None = Path(video_path) if video_path else None
        self.started_at = datetime.now()

    @property
    def video_name(self) -> str:
        return self.video_path.name if self.video_path else ""

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._markers)

    def set_video_path(self, video_path: str | None) -> None:
        """Atualiza o caminho do vídeo (o OBS só o revela no fim, às vezes)."""
        if video_path:
            self.video_path = Path(video_path)

    def add(self, *, timestamp: str, label: str, emoji: str) -> Marker:
        """Cria e armazena um novo marcador, retornando-o."""
        marker = Marker(
            timestamp=timestamp,
            label=label,
            emoji=emoji,
            real_time=datetime.now().isoformat(timespec="seconds"),
            video=self.video_name,
        )
        with self._lock:
            self._markers.append(marker)
        return marker

    def markers(self) -> list[Marker]:
        with self._lock:
            return list(self._markers)

    def finalize(self) -> list[Path]:
        """Grava todos os formatos configurados e retorna os caminhos criados."""
        markers = self.markers()
        # Preenche o nome do vídeo (caso só descoberto ao final).
        video_name = self.video_name
        if video_name:
            for marker in markers:
                if not marker.video:
                    marker.video = video_name
        return write_outputs(markers, self._cfg, self.video_path)


def write_outputs(
    markers: list[Marker],
    cfg: OutputConfig,
    video_path: Path | None,
) -> list[Path]:
    """Gera os arquivos auxiliares para um conjunto de marcadores.

    Returns:
        Lista de caminhos efetivamente gravados.
    """
    out_dir = _resolve_output_dir(cfg, video_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = cfg.filename_pattern.format(
        stem=_stem_for(video_path),
        date=f"{datetime.now():%Y%m%d}",
        time=f"{datetime.now():%H%M%S}",
    )

    written: list[Path] = []
    writers = {
        "json": _render_json,
        "csv": _render_csv,
        "md": _render_markdown,
    }
    for fmt in cfg.formats:
        renderer = writers.get(fmt)
        if renderer is None:
            logger.warning("Formato desconhecido ignorado: %s", fmt)
            continue
        path = out_dir / f"{stem}.{fmt}"
        content = renderer(markers, stem)
        path.write_text(content, encoding="utf-8")
        written.append(path)
        logger.info("Arquivo gerado: %s", path)

    return written


def _render_json(markers: list[Marker], _stem: str) -> str:
    return json.dumps(
        [m.to_dict() for m in markers],
        ensure_ascii=False,
        indent=2,
    ) + "\n"


def _render_csv(markers: list[Marker], _stem: str) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Timestamp", "Label", "Emoji"])
    for marker in markers:
        writer.writerow([marker.timestamp, marker.label, marker.emoji])
    return buffer.getvalue()


def _render_markdown(markers: list[Marker], stem: str) -> str:
    title = stem.replace("_", " ")
    lines = [f"# {title}", "", "## Highlights", ""]
    if not markers:
        lines.append("_Nenhum marcador registrado._")
    for marker in markers:
        emoji = f"{marker.emoji} " if marker.emoji else ""
        lines.append(f"{emoji}{marker.timestamp} — {marker.label}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
