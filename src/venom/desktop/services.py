"""Services partagés entre l'interface et la boucle vocale."""

from __future__ import annotations

import threading

from venom.agent.loop import Agent


class LockedAgent:
    """Sérialise les appels au même agent : un seul tour à la fois."""

    def __init__(self, agent: Agent) -> None:
        self._agent = agent
        self._lock = threading.Lock()

    @property
    def store(self):
        return self._agent.store

    def run(self, *args, **kwargs):
        with self._lock:
            return self._agent.run(*args, **kwargs)

    def warmup(self) -> None:
        with self._lock:
            self._agent.warmup()

