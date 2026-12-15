"""Fenêtre native de Venom : HUD à gauche, conversation à droite."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from venom.config import Config
from venom.desktop.hud import HudWidget
from venom.desktop.services import ChatService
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


class ChatInput(QTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - API Qt
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.submitted.emit()
                event.accept()
                return
        super().keyPressEvent(event)


class ChatBubble(QFrame):
    def __init__(self, role: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BubbleUser" if role == "user" else "BubbleBot")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 9, 13, 10)
        layout.setSpacing(3)
        label = QLabel("VOUS" if role == "user" else "VENOM")
        label.setObjectName("BubbleRole")
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout.addWidget(label)
        layout.addWidget(body)


class VenomWindow(QMainWindow):
    ptt_requested = Signal()
    settings_requested = Signal()
    hidden = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        cfg: Config,
        chat: ChatService,
        parent: QWidget | None = None,
        *,
        can_hide: bool = True,
        voice: bool = True,
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.chat = chat
        self.can_hide = can_hide
        self.voice_enabled = voice
        self._allow_close = False
        self._thinking_label: QLabel | None = None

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
        body.addWidget(self._build_chat_panel(), 2)
        outer.addLayout(body, 1)

        chat.reply.connect(self.add_bot_message)
        chat.failed.connect(lambda message: self.add_notice(f"Erreur : {message}"))
        chat.thinking.connect(self.set_thinking)
        chat.action.connect(self._on_chat_action)
        chat.tool.connect(lambda name: self.set_detail(f"Outil : {name}"))

        self._load_history()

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
        session = QLabel("SESSION VOCALE" if self.voice_enabled else "SESSION TEXTE")
        session.setObjectName("MetricLabel")
        header.addWidget(session)
        layout.addLayout(header)
        self.state_label = state_label

        title = QLabel(STATE_TITLES["idle"])
        title.setObjectName("StateTitle")
        layout.addWidget(title)
        self.state_title = title

        detail = QLabel("Dis « Hey Venom »")
        detail.setObjectName("StateDetail")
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

        controls = QHBoxLayout()
        talk = QPushButton("◉  Parler")
        talk.setObjectName("TalkButton")
        if self.voice_enabled:
            talk.setToolTip("Écoute immédiate, même sans mot de réveil.")
            talk.clicked.connect(self.ptt_requested.emit)
        else:
            talk.setEnabled(False)
            talk.setToolTip("Voix désactivée : utilise le chat texte.")
        controls.addWidget(talk)
        controls.addStretch(1)
        hint = QLabel(
            "« Hey Venom » ouvre la fenêtre"
            if self.voice_enabled
            else "Chat texte — voix désactivée"
        )
        hint.setObjectName("Hint")
        controls.addWidget(hint)
        layout.addLayout(controls)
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

    def _build_chat_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("ChatPanel")
        panel.setMinimumWidth(330)
        panel.setMaximumWidth(500)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(15, 15, 15, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("CONVERSATION")
        title.setObjectName("ChatHeader")
        header.addWidget(title)
        header.addStretch(1)
        self.thinking_label = QLabel("")
        self.thinking_label.setObjectName("Hint")
        header.addWidget(self.thinking_label)
        clear = QPushButton("Effacer")
        clear.setObjectName("IconButton")
        clear.setToolTip("Efface l'historique de cette session.")
        clear.clicked.connect(self._clear_history)
        header.addWidget(clear)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("ChatCanvas")
        container.setStyleSheet("background: transparent;")
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        messages = QVBoxLayout(container)
        messages.setContentsMargins(0, 2, 4, 2)
        messages.setSpacing(8)
        messages.addStretch(1)
        scroll.setWidget(container)
        self.scroll = scroll
        self.messages_layout = messages
        layout.addWidget(scroll, 1)

        self.input = ChatInput()
        self.input.setObjectName("Input")
        self.input.setPlaceholderText("Écris à Venom…")
        self.input.setFixedHeight(76)
        self.input.submitted.connect(self._send)
        layout.addWidget(self.input)

        actions = QHBoxLayout()
        hint = QLabel("Entrée pour envoyer · Échap pour masquer")
        hint.setObjectName("Hint")
        actions.addWidget(hint)
        actions.addStretch(1)
        send = QPushButton("Envoyer")
        send.clicked.connect(self._send)
        actions.addWidget(send)
        layout.addLayout(actions)
        return panel

    # ------------------------------------------------------------------ messages

    def _load_history(self) -> None:
        history = self.chat.history()
        if not history:
            owner = self.cfg.owner_name.strip()
            if self.voice_enabled:
                greeting = (
                    f"Bonjour {owner}. Dis « Hey Venom » ou écris-moi."
                    if owner
                    else "Bonjour. Dis « Hey Venom » ou écris-moi."
                )
            else:
                greeting = (
                    f"Bonjour {owner}. Écris-moi." if owner else "Bonjour. Écris-moi."
                )
            self.add_bot_message(greeting)
            return
        for item in history:
            role = "user" if item["role"] == "user" else "bot"
            self._append_bubble(role, item["content"])

    def _append_bubble(self, role: str, text: str) -> None:
        bubble = ChatBubble(role, text)
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, bubble)
        QTimer.singleShot(0, self._scroll_bottom)

    def _scroll_bottom(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def add_user_message(self, text: str) -> None:
        if text.strip():
            self._append_bubble("user", text.strip())

    def add_bot_message(self, text: str) -> None:
        if text.strip():
            self._append_bubble("bot", text.strip())

    def add_notice(self, text: str) -> None:
        label = QLabel(text)
        label.setObjectName("Notice")
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.messages_layout.insertWidget(self.messages_layout.count() - 1, label)
        QTimer.singleShot(0, self._scroll_bottom)

    def set_thinking(self, thinking: bool) -> None:
        self.thinking_label.setText("···" if thinking else "")

    def set_detail(self, text: str) -> None:
        self.state_detail.setText(text)

    def _send(self) -> None:
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.add_user_message(text)
        self.input.clear()
        if not self.chat.submit(text):
            self.add_notice("Venom est déjà en train de répondre. Patiente un instant.")

    def _clear_history(self) -> None:
        self.chat.agent.store.clear_session(self.chat.session)
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.add_bot_message("Historique effacé.")

    def _on_chat_action(self, action: str) -> None:
        if action == "hide":
            self.hide_window()
        elif action == "quit":
            self.quit_requested.emit()

    # --------------------------------------------------------------------- état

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

    def show_window(self, focus_chat: bool = False) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if focus_chat:
            self.input.setFocus()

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
