"""Tests de l'interface Qt (hors CI desktop : importorskip)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
try:
    from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
except ImportError as exc:  # bibliothèques Qt système absentes
    pytest.skip(f"Qt indisponible : {exc}", allow_module_level=True)

from venom.config import Config  # noqa: E402
from venom.desktop.hud import HudWidget  # noqa: E402
from venom.desktop.settings import SettingsDialog  # noqa: E402
from venom.desktop.theme import venom_icon  # noqa: E402
from venom.desktop.window import VenomWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_hud_can_render_states(qapp):
    hud = HudWidget()
    hud.resize(420, 420)
    for state in ("idle", "wake", "listening", "thinking", "speaking", "error"):
        hud.set_state(state)
        hud.set_audio(0.3, 0.6)
        hud._tick()
        assert not hud.grab().isNull()
    assert hud.state() == "error"


def test_window_and_roadmap(qapp, tmp_path):
    cfg = Config()
    window = VenomWindow(
        cfg,
        can_hide=False,
        roadmap_path=tmp_path / "roadmap.yaml",
        readme_path=tmp_path / "README.md",
    )
    window.show_transcript("Bonjour")
    assert "Bonjour" in window.exchange_label.text()
    window.show_answer("Salut.")
    window.add_notice("Message de test")
    window.set_state("speaking", "Parle…")
    window.set_audio(0.4, 0.5)
    assert window.windowTitle().startswith("Venom")
    assert window.hud.state() == "speaking"
    assert "Salut" in window.exchange_label.text()
    assert window.notice_label.text() == "Message de test"
    assert window.roadmap.items
    assert window.readme.text
    assert window.side.stack.currentIndex() == 0
    assert not venom_icon(64).isNull()
    window.close()


def test_side_panel_shows_readme_and_switches_to_roadmap(qapp, tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(
        "# Mode d'emploi\n\n## Section\n- Utilise `open_target`\n",
        encoding="utf-8",
    )
    window = VenomWindow(
        Config(),
        can_hide=False,
        roadmap_path=tmp_path / "roadmap.yaml",
        readme_path=readme,
    )
    labels = [label.text() for label in window.readme.findChildren(QLabel)]
    assert any("Mode d'emploi" in text for text in labels)
    assert any("open_target" in text for text in labels)
    assert any("SECTION" in text for text in labels)
    assert window.side.readme_tab.isChecked()
    assert not window.side.roadmap_tab.isChecked()

    window.side.select(1)
    assert window.side.stack.currentIndex() == 1
    assert window.side.roadmap_tab.isChecked()
    assert not window.side.readme_tab.isChecked()

    window.side.select(0)
    readme.write_text("# Nouveau titre\n", encoding="utf-8")
    window.side.refresh()
    labels = [label.text() for label in window.readme.findChildren(QLabel)]
    assert any("Nouveau titre" in text for text in labels)
    window.close()


def test_hidden_window_can_be_shown_again(qapp, tmp_path):
    window = VenomWindow(
        Config(),
        can_hide=True,
        roadmap_path=tmp_path / "roadmap.yaml",
        readme_path=tmp_path / "README.md",
    )
    window.show()
    qapp.processEvents()
    window.hide_window()
    assert not window.isVisible()
    window.show_window()
    qapp.processEvents()
    assert window.isVisible()
    window.prepare_quit()


def test_hidden_window_reopens_on_wake_or_transcript_only(qapp, tmp_path):
    window = VenomWindow(
        Config(),
        can_hide=True,
        roadmap_path=tmp_path / "roadmap.yaml",
        readme_path=tmp_path / "README.md",
    )
    window.show()
    qapp.processEvents()
    window.hide_window()
    assert not window.isVisible()

    # La boucle repasse en écoute après chaque réponse : ne pas rouvrir.
    window.apply_voice_state("listening", "Écoute…")
    assert not window.isVisible()

    # Une transcription signifie que l'utilisateur a réellement parlé.
    window.apply_voice_state("transcribing", "Transcription…")
    qapp.processEvents()
    assert window.isVisible()

    window.hide_window()
    window.apply_voice_state("wake", "Mot de réveil détecté")
    qapp.processEvents()
    assert window.isVisible()
    window.prepare_quit()


def test_settings_provider_defaults(qapp, monkeypatch):
    monkeypatch.setattr(
        "venom.desktop.settings.secrets.get_api_key", lambda provider: None
    )
    dialog = SettingsDialog(Config())
    dialog._provider_changed("openrouter")
    assert dialog.model.currentText() == "openai/gpt-4o-mini"
    assert dialog.base_url.text().startswith("https://openrouter.ai")
    assert "Aucune clé" in dialog.key_state.text()
    assert dialog.stt_model.currentText() == "base-fr"
    dialog.close()
