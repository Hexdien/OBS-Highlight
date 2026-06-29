"""Testes de persistência e geração dos arquivos auxiliares."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from highlight_daemon.plugins.config import OutputConfig
from highlight_daemon.plugins.storage import Marker, MarkerSession, write_outputs


def _make_markers() -> list[Marker]:
    return [
        Marker("00:14:55", "Highlight", "⭐", "2026-06-29T22:14:52", "Gameplay_023.mkv"),
        Marker("00:31:22", "Funny", "😂", "2026-06-29T22:31:20", "Gameplay_023.mkv"),
        Marker("01:12:41", "Short", "🔥", "2026-06-29T23:12:39", "Gameplay_023.mkv"),
    ]


def test_write_all_formats(tmp_path: Path) -> None:
    cfg = OutputConfig(directory=str(tmp_path), formats=["json", "csv", "md"])
    written = write_outputs(_make_markers(), cfg, Path("/videos/Gameplay_023.mkv"))

    names = {p.name for p in written}
    assert names == {"Gameplay_023.json", "Gameplay_023.csv", "Gameplay_023.md"}
    for p in written:
        assert p.exists()


def test_json_content(tmp_path: Path) -> None:
    cfg = OutputConfig(directory=str(tmp_path), formats=["json"])
    write_outputs(_make_markers(), cfg, Path("/videos/Gameplay_023.mkv"))
    data = json.loads((tmp_path / "Gameplay_023.json").read_text(encoding="utf-8"))
    assert len(data) == 3
    assert data[0] == {
        "timestamp": "00:14:55",
        "label": "Highlight",
        "emoji": "⭐",
        "real_time": "2026-06-29T22:14:52",
        "video": "Gameplay_023.mkv",
    }


def test_csv_content(tmp_path: Path) -> None:
    cfg = OutputConfig(directory=str(tmp_path), formats=["csv"])
    write_outputs(_make_markers(), cfg, Path("/videos/Gameplay_023.mkv"))
    rows = list(csv.reader((tmp_path / "Gameplay_023.csv").read_text(encoding="utf-8").splitlines()))
    assert rows[0] == ["Timestamp", "Label", "Emoji"]
    assert rows[1] == ["00:14:55", "Highlight", "⭐"]
    assert len(rows) == 4  # header + 3


def test_markdown_content(tmp_path: Path) -> None:
    cfg = OutputConfig(directory=str(tmp_path), formats=["md"])
    write_outputs(_make_markers(), cfg, Path("/videos/Gameplay_023.mkv"))
    md = (tmp_path / "Gameplay_023.md").read_text(encoding="utf-8")
    assert md.startswith("# Gameplay 023")
    assert "## Highlights" in md
    assert "⭐ 00:14:55 — Highlight" in md
    assert "🔥 01:12:41 — Short" in md


def test_alongside_uses_video_dir(tmp_path: Path) -> None:
    video = tmp_path / "rec" / "Gameplay_999.mkv"
    video.parent.mkdir(parents=True)
    cfg = OutputConfig(directory="alongside", formats=["json"])
    written = write_outputs(_make_markers(), cfg, video)
    assert written[0].parent == video.parent
    assert written[0].name == "Gameplay_999.json"


def test_session_add_and_finalize(tmp_path: Path) -> None:
    cfg = OutputConfig(directory=str(tmp_path), formats=["json"])
    session = MarkerSession(cfg, str(tmp_path / "Gameplay_007.mkv"))
    session.add(timestamp="00:00:10", label="Highlight", emoji="⭐")
    session.add(timestamp="00:00:20", label="Bug", emoji="🐞")
    assert session.count == 2

    written = session.finalize()
    data = json.loads(written[0].read_text(encoding="utf-8"))
    assert len(data) == 2
    assert data[0]["video"] == "Gameplay_007.mkv"
    assert data[1]["label"] == "Bug"


def test_video_name_filled_at_finalize(tmp_path: Path) -> None:
    # Vídeo desconhecido no início (caso comum do OBS no STARTED).
    cfg = OutputConfig(directory=str(tmp_path), formats=["json"])
    session = MarkerSession(cfg, None)
    session.add(timestamp="00:00:10", label="Highlight", emoji="⭐")
    session.set_video_path(str(tmp_path / "Gameplay_042.mkv"))
    written = session.finalize()
    data = json.loads(written[0].read_text(encoding="utf-8"))
    assert data[0]["video"] == "Gameplay_042.mkv"
