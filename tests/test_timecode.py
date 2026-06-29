"""Testes de conversão de timecode."""

from __future__ import annotations

import pytest

from highlight_daemon.timecode import (
    normalize_timecode,
    seconds_to_timecode,
    timecode_to_seconds,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("00:14:55.123", "00:14:55"),
        ("00:14:55", "00:14:55"),
        ("01:02:03,5", "01:02:03"),  # vírgula decimal
        ("14:55", "00:14:55"),       # sem horas
        ("1:2:3", "01:02:03"),       # sem zero à esquerda
        ("0:0:0.999", "00:00:00"),   # fração truncada, não arredondada
    ],
)
def test_normalize_timecode(raw: str, expected: str) -> None:
    assert normalize_timecode(raw) == expected


@pytest.mark.parametrize("bad", ["", "abc", "::", "12", "1:2:3:4"])
def test_normalize_timecode_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        normalize_timecode(bad)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "00:00:00"),
        (59, "00:00:59"),
        (60, "00:01:00"),
        (3661, "01:01:01"),
        (90, "00:01:30"),
        (45.9, "00:00:45"),  # float truncado
    ],
)
def test_seconds_to_timecode(seconds: float, expected: str) -> None:
    assert seconds_to_timecode(seconds) == expected


def test_seconds_to_timecode_negative() -> None:
    with pytest.raises(ValueError):
        seconds_to_timecode(-1)


def test_roundtrip() -> None:
    assert timecode_to_seconds("01:02:03") == 3723
    assert seconds_to_timecode(timecode_to_seconds("12:34:56")) == "12:34:56"
