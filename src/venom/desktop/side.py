"""Panneau droit : README d'utilisation et feuille de route, en onglets."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from venom.desktop.readme import ReadmePanel
from venom.desktop.roadmap import RoadmapPanel

README_INDEX = 0
ROADMAP_INDEX = 1


class SidePanel(QFrame):
    """Deux vues rechargées à chaud : README par défaut, feuille de route à côté."""

    def __init__(
        self,
        *,
        roadmap_path: str | Path | None = None,
        readme_path: str | Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SidePanel")
        self.setMinimumWidth(330)
        self.setMaximumWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 12, 15, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(6)
        self.readme_tab = self._tab("README", README_INDEX)
        self.roadmap_tab = self._tab("ROADMAP", ROADMAP_INDEX)
        header.addWidget(self.readme_tab)
        header.addWidget(self.roadmap_tab)
        header.addStretch(1)
        self.refresh_button = QPushButton("↻")
        self.refresh_button.setObjectName("IconButton")
        self.refresh_button.clicked.connect(self.refresh)
        header.addWidget(self.refresh_button)
        layout.addLayout(header)

        self.stack = QStackedWidget()
        self.readme = ReadmePanel(readme_path)
        self.roadmap = RoadmapPanel(roadmap_path)
        self.stack.addWidget(self.readme)
        self.stack.addWidget(self.roadmap)
        layout.addWidget(self.stack, 1)

        self.select(README_INDEX)

    def _tab(self, label: str, index: int) -> QPushButton:
        button = QPushButton(label)
        button.setObjectName("SideTab")
        button.setCheckable(True)
        button.setAutoExclusive(True)
        button.clicked.connect(lambda: self.select(index))
        return button

    def select(self, index: int) -> None:
        index = ROADMAP_INDEX if index == ROADMAP_INDEX else README_INDEX
        self.stack.setCurrentIndex(index)
        self.readme_tab.setChecked(index == README_INDEX)
        self.roadmap_tab.setChecked(index == ROADMAP_INDEX)
        if index == README_INDEX:
            self.refresh_button.setToolTip("Recharger le README.")
        else:
            self.refresh_button.setToolTip("Recharger roadmap.yaml.")

    def refresh(self) -> None:
        if self.stack.currentIndex() == README_INDEX:
            self.readme.refresh()
        else:
            self.roadmap.refresh()
