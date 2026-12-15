"""Tests de l'interface Qt (hors CI desktop : importorskip)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
try:
    from PySide6.QtWidgets import QApplication  # noqa: E402
except ImportError as exc:  # bibliothèques Qt système absentes
    pytest.skip(f"Qt indisponible : {exc}", allow_module_level=True)

from venom.config import Config  # noqa: E402
from venom.desktop.hud import HudWidget  # noqa: E402
from venom.desktop.services import ChatService, ConfirmationBroker  # noqa: E402
from venom.desktop.settings import SettingsDialog  # noqa: E402
from venom.desktop.theme import venom_icon  # noqa: E402
from venom.desktop.window import VenomWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


class StubAgent:
    class Store:
        def history(self, session, limit=20):
            return []

        def clear_session(self, session):
            return 0

    def __init__(self):
        self.store = self.Store()

    def run(self, *args, **kwargs):
        return "Bonjour."


def test_hud_can_render_states(qapp):
    hud = HudWidget()
    hud.resize(420, 420)
    for state in ("idle", "wake", "listening", "thinking", "speaking", "error"):
        hud.set_state(state)
        hud.set_audio(0.3, 0.6)
        hud._tick()
        assert not hud.grab().isNull()
    assert hud.state() == "error"


def test_window_and_chat(qapp):
    cfg = Config()
    agent = StubAgent()
    broker = ConfirmationBroker()
    chat = ChatService(agent, broker)
    window = VenomWindow(cfg, chat, can_hide=False)
    window.add_user_message("Bonjour")
    window.add_bot_message("Salut.")
    window.set_state("speaking", "Parle…")
    window.set_audio(0.4, 0.5)
    assert window.windowTitle().startswith("Venom")
    assert window.hud.state() == "speaking"
    assert not venom_icon(64).isNull()
    window.close()


def test_confirmation_broker_resolves(qapp):
    broker = ConfirmationBroker()
    broker.resolve(True)
    assert broker._event.is_set()
    assert broker._answer is True
    broker.cancel()
    assert broker._answer is False


def test_settings_provider_defaults(qapp, monkeypatch):
    monkeypatch.setattr(
        "venom.desktop.settings.secrets.get_api_key", lambda provider: None
    )
    dialog = SettingsDialog(Config())
    dialog._provider_changed("openrouter")
    assert dialog.model.currentText() == "openai/gpt-4o-mini"
    assert dialog.base_url.text().startswith("https://openrouter.ai")
    assert "Aucune clé" in dialog.key_state.text()
    dialog.close()
