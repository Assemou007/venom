"""Panneau Qt du README, rechargé quand le fichier change."""

from __future__ import annotations

import html
import re
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from venom.readme import load_readme, parse_readme, readme_path

INLINE_CODE = re.compile(r"`([^`]+)`")
BOLD = re.compile(r"\*\*([^*]+)\*\*")


def _inline(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = INLINE_CODE.sub(r'<span style="color:#8fe9ff;">\1</span>', escaped)
    return BOLD.sub(r"<b>\1</b>", escaped)


class ReadmePanel(QWidget):
    """Mode d'emploi affiché à droite, sans redémarrer l'application."""

    def __init__(self, path: str | Path | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.path = Path(path).expanduser() if path else readme_path()
        self.text = ""
        self._mtime_ns: int | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("ReadmeCanvas")
        container.setStyleSheet("background: transparent;")
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._content = QVBoxLayout(container)
        self._content.setContentsMargins(0, 2, 4, 2)
        self._content.setSpacing(7)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)

        self.footer = QLabel("")
        self.footer.setObjectName("Hint")
        self.footer.setWordWrap(True)
        layout.addWidget(self.footer)

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._refresh_if_changed)
        self._timer.start()
        self.refresh()

    # ------------------------------------------------------------------ données

    def _refresh_if_changed(self) -> None:
        try:
            mtime_ns = self.path.stat().st_mtime_ns
        except OSError:
            mtime_ns = None
        if mtime_ns != self._mtime_ns:
            self.refresh()

    def refresh(self) -> None:
        self.text = load_readme(self.path)
        while self._content.count():
            entry = self._content.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.deleteLater()

        for kind, value in parse_readme(self.text):
            self._content.addWidget(self._block(kind, value))
        self._content.addStretch(1)

        self.footer.setText(f"{self.path.name} · modifiable · actualisé automatiquement")
        self.footer.setToolTip(str(self.path))
        try:
            self._mtime_ns = self.path.stat().st_mtime_ns
        except OSError:
            self._mtime_ns = None

    def _block(self, kind: str, value: str) -> QLabel:
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setWordWrap(True)
        if kind == "li":
            label.setObjectName("ReadmeBullet")
            label.setText(f"• {_inline(value)}")
            label.setContentsMargins(8, 0, 0, 0)
        elif kind == "h1":
            label.setObjectName("ReadmeH1")
            label.setText(_inline(value))
        elif kind == "h2":
            label.setObjectName("ReadmeH2")
            label.setText(_inline(value).upper())
            label.setContentsMargins(0, 6, 0, 0)
        elif kind == "h3":
            label.setObjectName("ReadmeH3")
            label.setText(_inline(value))
        else:
            label.setObjectName("ReadmeText")
            label.setText(_inline(value))
        return label
