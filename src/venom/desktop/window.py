"""Fenêtre native de Venom : HUD à gauche, README et feuille de route à droite."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from venom.config import Config
from venom.desktop.hud import HudWidget
from venom.desktop.side import SidePanel
from venom.desktop.theme import STATE_LABELS, venom_icon

STATE_TITLES = {
    "idle": "Système en veille",
    "wake": "Réveil",
    "listening": "Je vous écoute",
    "transcribing": "Je transcris",
    "thinking": "Je réfléchis",
    "speaking": "Je réponds",
    "error": "Anomalie",
}


class VenomWindow(QMainWindow):
    ptt_requested = Signal()
    settings_requested = Signal()
    hidden = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        cfg: Config,
        parent: QWidget | None = None,
        *,
        can_hide: bool = True,
        voice: bool = True,
        roadmap_path: str | Path | None = None,
        readme_path: str | Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.can_hide = can_hide
        self.voice_enabled = voice
        self._allow_close = False

        self.setWindowTitle(f"{cfg.name} — assistant personnel")
        self.setWindowIcon(venom_icon())
        self.resize(1180, 780)
        self.setMinimumSize(900, 640)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 14, 16, 16)
        outer.setSpacing(12)

        outer.addLayout(self._build_topbar())

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_stage(), 3)
        self.side = SidePanel(roadmap_path=roadmap_path, readme_path=readme_path)
        self.roadmap = self.side.roadmap
        self.readme = self.side.readme
        body.addWidget(self.side, 2)
        outer.addLayout(body, 1)

        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._clear_notice)

    # ------------------------------------------------------------------ structure

    def _build_topbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 0, 4, 0)
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand = QLabel("VENOM")
        brand.setObjectName("Brand")
        sub = QLabel("ASSISTANT PERSONNEL · LOCAL-FIRST")
        sub.setObjectName("BrandSub")
        brand_box.addWidget(brand)
        brand_box.addWidget(sub)
        bar.addLayout(brand_box)
        bar.addStretch(1)

        provider = self.cfg.llm.provider
        chip = QLabel(f"{provider.upper()} · {self.cfg.llm.model}")
        chip.setObjectName("Chip")
        chip.setToolTip(f"Fournisseur : {provider}\nModèle : {self.cfg.llm.model}")
        bar.addWidget(chip)

        settings = QPushButton("Réglages")
        settings.setObjectName("IconButton")
        settings.clicked.connect(self.settings_requested.emit)
        bar.addWidget(settings)

        hide = QPushButton("Masquer")
        hide.setObjectName("IconButton")
        hide.setToolTip("Venom reste en veille et écoute « Hey Venom ».")
        hide.clicked.connect(self.hide_window)
        bar.addWidget(hide)
        return bar

    def _build_stage(self) -> QWidget:
        stage = QFrame()
        stage.setObjectName("Stage")
        stage.setMinimumWidth(430)
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)

        header = QHBoxLayout()
        state_label = QLabel("EN VEILLE")
        state_label.setObjectName("StateLabel")
        header.addWidget(state_label)
        header.addStretch(1)
        session = QLabel("SESSION VOCALE" if self.voice_enabled else "MODE SANS VOIX")
        session.setObjectName("MetricLabel")
        header.addWidget(session)
        layout.addLayout(header)
        self.state_label = state_label

        title = QLabel(STATE_TITLES["idle"])
        title.setObjectName("StateTitle")
        layout.addWidget(title)
        self.state_title = title

        detail = QLabel("Dis « Hey Venom »" if self.voice_enabled else "Voix désactivée")
        detail.setObjectName("StateDetail")
        detail.setWordWrap(True)
        layout.addWidget(detail)
        self.state_detail = detail

        hud = HudWidget()
        hud.setMaximumWidth(600)
        self.hud = hud
        layout.addWidget(hud, 1, Qt.AlignmentFlag.AlignHCenter)

        metrics = QHBoxLayout()
        metrics.setSpacing(22)
        self.level_bar, self.level_value = self._metric(metrics, "NIVEAU", "0 %")
        self.tone_bar, self.tone_value = self._metric(metrics, "TONALITÉ", "0 %")
        layout.addLayout(metrics)

        exchange = QLabel("")
        exchange.setObjectName("LastExchange")
        exchange.setWordWrap(True)
        exchange.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        exchange.setMaximumHeight(56)
        layout.addWidget(exchange)
        self.exchange_label = exchange

        controls = QHBoxLayout()
        talk = QPushButton("◉  Parler")
        talk.setObjectName("TalkButton")
        if self.voice_enabled:
            talk.setToolTip("Écoute immédiate, même sans mot de réveil.")
            talk.clicked.connect(self.ptt_requested.emit)
        else:
            talk.setEnabled(False)
            talk.setToolTip("Voix désactivée.")
        controls.addWidget(talk)
        self.talk = talk
        controls.addStretch(1)
        hint = QLabel(
            "« Hey Venom » ouvre la fenêtre · « au revoir » la masque"
            if self.voice_enabled
            else "Mode sans voix"
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        controls.addWidget(hint)
        layout.addLayout(controls)

        notice = QLabel("")
        notice.setObjectName("Notice")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.notice_label = notice
        return stage

    def _metric(
        self, layout: QHBoxLayout, label: str, value: str
    ) -> tuple[QProgressBar, QLabel]:
        box = QVBoxLayout()
        box.setSpacing(3)
        top = QHBoxLayout()
        name = QLabel(label)
        name.setObjectName("MetricLabel")
        number = QLabel(value)
        number.setObjectName("MetricValue")
        top.addWidget(name)
        top.addStretch(1)
        top.addWidget(number)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setTextVisible(False)
        bar.setFixedWidth(140)
        box.addLayout(top)
        box.addWidget(bar)
        wrapper = QWidget()
        wrapper.setLayout(box)
        layout.addWidget(wrapper)
        return bar, number

    # ------------------------------------------------------------------ messages

    def add_notice(self, text: str) -> None:
        """Affiche un message court sous le HUD, sans masquer la fenêtre."""
        self.notice_label.setText(text.strip())
        self._notice_timer.start(9000)

    def _clear_notice(self) -> None:
        self.notice_label.clear()

    def show_transcript(self, text: str) -> None:
        text = " ".join(text.split())
        if text:
            self.exchange_label.setText(f"Vous : {text}")
            self.exchange_label.setToolTip(text)

    def show_answer(self, text: str) -> None:
        text = " ".join(text.split())
        if not text:
            return
        self.exchange_label.setToolTip(text)
        shortened = text if len(text) <= 220 else text[:217].rstrip() + "…"
        self.exchange_label.setText(f"Venom : {shortened}")

    def set_detail(self, text: str) -> None:
        self.state_detail.setText(text)

    # --------------------------------------------------------------------- état

    def apply_voice_state(self, state: str, detail: str = "") -> None:
        """Met à jour l'état et rouvre la fenêtre quand la voix le justifie."""
        self.set_state(state, detail)
        # « listening » se répète après chaque réponse : rouvrir à ce moment
        # annulerait le bouton Masquer. On rouvre au réveil et à la
        # transcription, c'est-à-dire quand l'utilisateur a vraiment parlé.
        if state in {"wake", "transcribing"} and not self.isVisible():
            self.show_window()

    def set_state(self, state: str, detail: str = "") -> None:
        self.hud.set_state(state)
        self.state_label.setText(STATE_LABELS.get(state, state.upper()))
        self.state_title.setText(STATE_TITLES.get(state, state))
        if detail:
            self.state_detail.setText(detail)

    def set_audio(self, level: float, tone: float) -> None:
        self.hud.set_audio(level, tone)
        level_pct = max(0, min(100, round(level * 340)))
        tone_pct = max(0, min(100, round(tone * 100)))
        self.level_bar.setValue(level_pct)
        self.tone_bar.setValue(tone_pct)
        self.level_value.setText(f"{level_pct} %")
        self.tone_value.setText(f"{tone_pct} %")

    # ------------------------------------------------------------------ fenêtre

    def show_window(self, focus: bool = False) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if focus:
            self.talk.setFocus()

    def hide_window(self) -> None:
        self.hide()
        self.hidden.emit()

    def prepare_quit(self) -> None:
        self._allow_close = True
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        if self._allow_close:
            event.accept()
            return
        if not self.can_hide:
            event.accept()
            self.quit_requested.emit()
            return
        event.ignore()
        self.hide_window()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - API Qt
        if event.key() == Qt.Key.Key_Escape:
            self.hide_window()
            event.accept()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - API Qt
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            QTimer.singleShot(0, self.hide_window)

    def sizeHint(self) -> QSize:  # noqa: N802 - API Qt
        return QSize(1180, 780)

    def icon(self) -> QIcon:
        return venom_icon()
