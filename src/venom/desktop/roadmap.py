"""Panneau Qt de la feuille de route, rechargé quand le fichier change."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from venom.roadmap import STATUS_LABELS, RoadmapItem, load_roadmap, roadmap_path


class RoadmapPanel(QFrame):
    """Liste Fait / En cours / À faire, sans redémarrer l'application."""

    def __init__(self, path: str | Path | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("RoadmapPanel")
        self.setMinimumWidth(330)
        self.setMaximumWidth(500)
        self.path = Path(path).expanduser() if path else roadmap_path()
        self.items: list[RoadmapItem] = []
        self._mtime_ns: int | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("FEUILLE DE ROUTE")
        title.setObjectName("RoadmapHeader")
        header.addWidget(title)
        header.addStretch(1)
        refresh = QPushButton("↻")
        refresh.setObjectName("IconButton")
        refresh.setToolTip("Recharger roadmap.yaml.")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("RoadmapCanvas")
        container.setStyleSheet("background: transparent;")
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._items_layout = QVBoxLayout(container)
        self._items_layout.setContentsMargins(0, 2, 4, 2)
        self._items_layout.setSpacing(8)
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
        self.items = load_roadmap(self.path)
        while self._items_layout.count():
            entry = self._items_layout.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.deleteLater()

        for item in self.items:
            self._items_layout.addWidget(self._row(item))
        self._items_layout.addStretch(1)

        done = sum(1 for item in self.items if item.status == "done")
        self.footer.setText(
            f"{done}/{len(self.items)} terminé(s) · fichier {self.path.name} · "
            "actualisé automatiquement"
        )
        try:
            self._mtime_ns = self.path.stat().st_mtime_ns
        except OSError:
            self._mtime_ns = None

    def _row(self, item: RoadmapItem) -> QWidget:
        row = QFrame()
        row.setObjectName("RoadmapItem")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        badge = QLabel(STATUS_LABELS.get(item.status, "À FAIRE"))
        badge.setObjectName(f"RoadmapBadge{item.status.capitalize()}")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedWidth(62)
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        label = QLabel(item.label)
        label.setObjectName("RoadmapLabel")
        label.setWordWrap(True)
        texts.addWidget(label)
        if item.detail:
            detail = QLabel(item.detail)
            detail.setObjectName("RoadmapDetail")
            detail.setWordWrap(True)
            texts.addWidget(detail)
        layout.addLayout(texts, 1)
        return row
