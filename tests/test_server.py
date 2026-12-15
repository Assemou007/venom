"""Tests de l'API web et du flux WebSocket du HUD."""

from __future__ import annotations

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from venom.config import Config  # noqa: E402
from venom.events import EventBus  # noqa: E402
from venom.server import app as server  # noqa: E402


class DummyAgent:
    def run(self, *_args: object, **_kwargs: object) -> str:
        return "réponse"

    def warmup(self) -> None:
        return None


class DummyStore:
    def all_facts(self, limit: int = 500) -> list[object]:
        return []


class DummyRuntime:
    agent = DummyAgent()
    store = DummyStore()


def test_health_and_websocket_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "build_runtime", lambda _cfg: DummyRuntime())
    bus = EventBus()
    app = server.create_app(Config(), bus)

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["wake_engine"] == "vosk"
        assert health.json()["voice"] is False

        with client.websocket_connect("/api/events") as websocket:
            assert websocket.receive_json() == {
                "type": "state",
                "state": "idle",
                "detail": "Mode texte — lance « venom hud » pour la voix",
            }
            assert websocket.receive_json() == {
                "type": "audio",
                "level": 0.0,
                "tone": 0.0,
            }

            bus.state("listening", "Écoute…")
            assert websocket.receive_json() == {
                "type": "state",
                "state": "listening",
                "detail": "Écoute…",
            }

            bus.audio(0.42, 0.17)
            assert websocket.receive_json() == {
                "type": "audio",
                "level": 0.42,
                "tone": 0.17,
            }


def test_hud_assets_are_served(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "build_runtime", lambda _cfg: DummyRuntime())
    app = server.create_app(Config(), EventBus())

    with TestClient(app) as client:
        index = client.get("/")
        assert index.status_code == 200
        assert "id=\"orb\"" in index.text
        assert client.get("/static/hud.js").status_code == 200
        assert client.get("/static/hud.css").status_code == 200
