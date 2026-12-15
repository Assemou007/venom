"""Bus d'événements thread-safe entre la boucle vocale et le HUD web."""

from __future__ import annotations

import asyncio
import threading
from typing import Any

Event = dict[str, Any]


class EventBus:
    """Diffuse état et niveaux audio vers les WebSockets abonnés."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[int, tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = {}
        self._next_id = 0
        self._state: Event = {"type": "state", "state": "idle", "detail": ""}
        self._audio: Event = {"type": "audio", "level": 0.0, "tone": 0.0}

    def subscribe(
        self, loop: asyncio.AbstractEventLoop, maxsize: int = 256
    ) -> tuple[int, asyncio.Queue]:
        queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        with self._lock:
            token = self._next_id
            self._next_id += 1
            self._subscribers[token] = (loop, queue)
        return token, queue

    def unsubscribe(self, token: int) -> None:
        with self._lock:
            self._subscribers.pop(token, None)

    def publish(self, event: Event) -> None:
        with self._lock:
            subscribers = list(self._subscribers.values())
        for loop, queue in subscribers:
            try:
                loop.call_soon_threadsafe(self._put, queue, event)
            except RuntimeError:
                # La boucle a été fermée entre-temps : le client disparaît.
                continue

    @staticmethod
    def _put(queue: asyncio.Queue, event: Event) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(event)

    def state(self, state: str, detail: str = "") -> None:
        event = {"type": "state", "state": state, "detail": detail}
        with self._lock:
            self._state = event
        self.publish(event)

    def audio(self, level: float, tone: float) -> None:
        event = {"type": "audio", "level": round(level, 4), "tone": round(tone, 4)}
        with self._lock:
            self._audio = event
        self.publish(event)

    def transcript(self, text: str) -> None:
        self.publish({"type": "transcript", "text": text})

    def answer(self, text: str) -> None:
        self.publish({"type": "answer", "text": text})

    def snapshot(self) -> list[Event]:
        with self._lock:
            return [dict(self._state), dict(self._audio)]
