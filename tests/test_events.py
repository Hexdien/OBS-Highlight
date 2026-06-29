"""Testes do event bus."""

from __future__ import annotations

import threading

from highlight_daemon.plugins.events import (
    Event,
    EventBus,
    EventType,
    HotkeyPayload,
)


def test_subscribe_and_publish() -> None:
    bus = EventBus()
    received: list[Event] = []
    bus.subscribe(EventType.HOTKEY_PRESSED, received.append)

    bus.emit(EventType.HOTKEY_PRESSED, HotkeyPayload(key="F9", marker_type="highlight"))

    assert len(received) == 1
    assert received[0].type == EventType.HOTKEY_PRESSED
    assert received[0].payload.key == "F9"


def test_multiple_subscribers() -> None:
    bus = EventBus()
    calls: list[str] = []
    bus.subscribe(EventType.OBS_CONNECTED, lambda _e: calls.append("a"))
    bus.subscribe(EventType.OBS_CONNECTED, lambda _e: calls.append("b"))
    bus.emit(EventType.OBS_CONNECTED)
    assert calls == ["a", "b"]


def test_unsubscribe() -> None:
    bus = EventBus()
    calls: list[str] = []

    def handler(_e: Event) -> None:
        calls.append("x")

    bus.subscribe(EventType.OBS_CONNECTED, handler)
    bus.unsubscribe(EventType.OBS_CONNECTED, handler)
    bus.emit(EventType.OBS_CONNECTED)
    assert calls == []


def test_handler_exception_does_not_break_bus() -> None:
    bus = EventBus()
    calls: list[str] = []

    def bad(_e: Event) -> None:
        raise RuntimeError("boom")

    bus.subscribe(EventType.OBS_CONNECTED, bad)
    bus.subscribe(EventType.OBS_CONNECTED, lambda _e: calls.append("ok"))
    bus.emit(EventType.OBS_CONNECTED)  # não deve propagar a exceção
    assert calls == ["ok"]


def test_no_subscribers_is_noop() -> None:
    bus = EventBus()
    bus.emit(EventType.RECORD_STOPPED)  # não deve levantar


def test_thread_safety_smoke() -> None:
    bus = EventBus()
    counter = {"n": 0}
    lock = threading.Lock()

    def handler(_e: Event) -> None:
        with lock:
            counter["n"] += 1

    bus.subscribe(EventType.MARKER_CREATED, handler)

    def worker() -> None:
        for _ in range(100):
            bus.emit(EventType.MARKER_CREATED)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert counter["n"] == 500
