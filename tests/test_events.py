"""Tests du bus d'événements entre la voix et le HUD."""

from __future__ import annotations

import asyncio

from venom.events import EventBus


def test_snapshot_returns_copies() -> None:
    bus = EventBus()
    bus.state("wake", "Mot de réveil")
    bus.audio(1.23456, 0.5)

    snapshot = bus.snapshot()
    assert snapshot[0] == {"type": "state", "state": "wake", "detail": "Mot de réveil"}
    assert snapshot[1] == {"type": "audio", "level": 1.2346, "tone": 0.5}

    snapshot[0]["state"] = "error"
    assert bus.snapshot()[0]["state"] == "wake"


def test_subscriber_receives_published_events() -> None:
    async def scenario() -> None:
        bus = EventBus()
        token, queue = bus.subscribe(asyncio.get_running_loop())

        bus.state("thinking", "Réflexion")
        event = await asyncio.wait_for(queue.get(), timeout=1)
        assert event == {"type": "state", "state": "thinking", "detail": "Réflexion"}

        bus.audio(0.25, 0.75)
        event = await asyncio.wait_for(queue.get(), timeout=1)
        assert event == {"type": "audio", "level": 0.25, "tone": 0.75}

        bus.unsubscribe(token)
        bus.state("idle", "Dis « Hey Venom »")
        await asyncio.sleep(0)
        assert queue.empty()

    asyncio.run(scenario())
