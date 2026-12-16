"""Palette et feuille de style du HUD desktop."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

STATE_COLORS = {
    "idle": "#38d6ff",
    "wake": "#f4fbff",
    "listening": "#54ffc8",
    "transcribing": "#b68cff",
    "thinking": "#ffc857",
    "speaking": "#ff5fd2",
    "error": "#ff4d5e",
}

STATE_LABELS = {
    "idle": "EN VEILLE",
    "wake": "RÉVEIL",
    "listening": "ÉCOUTE",
    "transcribing": "TRANSCRIPTION",
    "thinking": "RÉFLEXION",
    "speaking": "PAROLE",
    "error": "ERREUR",
}

STATE_SPEEDS = {
    "idle": 0.18,
    "wake": 1.6,
    "listening": 0.75,
    "transcribing": 0.9,
    "thinking": 0.32,
    "speaking": 0.75,
    "error": 0.25,
}


def venom_icon(size: int = 256) -> QIcon:
    """Icône dessinée : orbe cyan et « V » au centre."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(2, 2, size - 4, size - 4)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#04070c"))
    painter.drawEllipse(rect)

    center = QPointF(size / 2, size / 2)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for ratio, alpha in ((0.46, 230), (0.38, 120), (0.29, 60)):
        color = QColor("#38d6ff")
        color.setAlpha(alpha)
        painter.setPen(QPen(color, max(1.0, size * 0.012)))
        painter.drawEllipse(center, size * ratio, size * ratio)

    glow = QColor("#38d6ff")
    glow.setAlpha(40)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(center, size * 0.24, size * 0.24)

    painter.setPen(
        QPen(QColor("#eaffff"), max(2.0, size * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    )
    painter.drawPolyline(
        [
            QPointF(size * 0.36, size * 0.38),
            QPointF(size * 0.50, size * 0.65),
            QPointF(size * 0.64, size * 0.38),
        ]
    )
    painter.end()
    return QIcon(pixmap)


def build_stylesheet() -> str:
    return """
    * {
        font-family: "Ubuntu", "DejaVu Sans", "Segoe UI", sans-serif;
        color: #d9edf7;
    }
    QMainWindow, #Root {
        background: #04070c;
    }
    #Stage {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 #050a12, stop:0.55 #04070c, stop:1 #07131c);
        border: 1px solid #122736;
        border-radius: 18px;
    }
    #SidePanel {
        background: #070d14;
        border: 1px solid #122736;
        border-radius: 18px;
    }
    #Brand {
        color: #eafcff;
        font-size: 24px;
        font-weight: 800;
        letter-spacing: 7px;
    }
    #BrandSub {
        color: #4e7d91;
        font-size: 9px;
        font-weight: 600;
        letter-spacing: 3px;
    }
    #StateLabel {
        color: #8fe9ff;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 4px;
    }
    #StateDetail {
        color: #6f96a8;
        font-size: 12px;
    }
    #StateTitle {
        color: #eafcff;
        font-size: 28px;
        font-weight: 300;
        letter-spacing: 1px;
    }
    #MetricLabel {
        color: #456b7d;
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 2px;
    }
    #MetricValue {
        color: #9fdcf0;
        font-size: 10px;
        font-weight: 600;
    }
    QProgressBar {
        background: #0a141d;
        border: 1px solid #133040;
        border-radius: 3px;
        max-height: 6px;
        min-height: 6px;
    }
    QProgressBar::chunk {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 #1b7894, stop:1 #54e7ff);
        border-radius: 3px;
    }
    #Chip {
        color: #7fb6c9;
        background: #0a1620;
        border: 1px solid #153244;
        border-radius: 10px;
        padding: 4px 10px;
        font-size: 10px;
    }
    QPushButton {
        background: #0b1822;
        border: 1px solid #1a3a4c;
        border-radius: 9px;
        padding: 8px 14px;
        color: #bfe8f5;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton:hover {
        background: #102633;
        border-color: #2d6c85;
    }
    QPushButton:pressed {
        background: #07121a;
    }
    #TalkButton {
        background: #0d2b38;
        border: 1px solid #2a7d99;
        color: #d9fbff;
        padding: 10px 20px;
    }
    #TalkButton:hover {
        background: #124153;
        border-color: #54e7ff;
    }
    #IconButton {
        background: transparent;
        border: 1px solid #17303f;
        border-radius: 8px;
        padding: 6px 10px;
        color: #6fa2b5;
        font-size: 14px;
    }
    #IconButton:hover {
        color: #d9fbff;
        border-color: #2a7d99;
    }
    QScrollArea {
        border: none;
        background: transparent;
    }
    QScrollArea > QWidget > QWidget, QWidget#RoadmapCanvas, QWidget#ReadmeCanvas {
        background: transparent;
    }
    QScrollBar:vertical {
        background: transparent;
        width: 7px;
        margin: 4px 0;
    }
    QScrollBar::handle:vertical {
        background: #17384a;
        border-radius: 3px;
        min-height: 24px;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0;
    }
    #SideTab {
        background: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 5px 9px;
        color: #4e7d91;
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 2px;
    }
    #SideTab:hover {
        color: #9fdcf0;
        border-color: #17303f;
    }
    #SideTab:checked {
        color: #eafcff;
        background: #0b1c27;
        border-color: #1b4658;
    }
    #ReadmeH1 {
        color: #eafcff;
        font-size: 17px;
        font-weight: 600;
    }
    #ReadmeH2 {
        color: #8fe9ff;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 2px;
    }
    #ReadmeH3 {
        color: #78aec1;
        font-size: 10px;
        font-weight: 700;
    }
    #ReadmeText {
        color: #9fbecd;
        font-size: 11px;
    }
    #ReadmeBullet {
        color: #c3dce8;
        font-size: 11px;
    }
    #RoadmapItem {
        background: #0a131c;
        border: 1px solid #142c3a;
        border-radius: 11px;
    }
    #RoadmapLabel {
        color: #d9edf7;
        font-size: 12px;
        font-weight: 600;
    }
    #RoadmapDetail {
        color: #5f8799;
        font-size: 10px;
    }
    #RoadmapBadgeDone {
        color: #8ff0c2;
        background: #0d2b24;
        border: 1px solid #1e6b52;
        border-radius: 7px;
        padding: 3px 2px;
        font-size: 8px;
        font-weight: 700;
        letter-spacing: 1px;
    }
    #RoadmapBadgeDoing {
        color: #ffd98f;
        background: #2b230d;
        border: 1px solid #6b551e;
        border-radius: 7px;
        padding: 3px 2px;
        font-size: 8px;
        font-weight: 700;
        letter-spacing: 1px;
    }
    #RoadmapBadgeTodo {
        color: #7fa7b9;
        background: #0b1a23;
        border: 1px solid #1b3b4c;
        border-radius: 7px;
        padding: 3px 2px;
        font-size: 8px;
        font-weight: 700;
        letter-spacing: 1px;
    }
    #LastExchange {
        color: #7fa9bb;
        font-size: 11px;
        padding: 2px 4px;
    }
    #Hint {
        color: #3d5d6c;
        font-size: 9px;
    }
    #Notice {
        color: #e5b96b;
        font-size: 10px;
    }
    QToolTip {
        background: #0b1822;
        color: #d9edf7;
        border: 1px solid #2a7d99;
        padding: 4px;
    }
    QDialog {
        background: #060b11;
    }
    QLabel#DialogTitle {
        color: #eafcff;
        font-size: 18px;
        font-weight: 600;
    }
    QGroupBox {
        border: 1px solid #172c3a;
        border-radius: 10px;
        margin-top: 14px;
        padding-top: 12px;
        color: #7fb6c9;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 2px;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 5px;
    }
    QLineEdit, QComboBox {
        background: #0a1620;
        border: 1px solid #17384a;
        border-radius: 7px;
        padding: 7px;
        color: #e5f8ff;
        min-height: 18px;
    }
    QComboBox QAbstractItemView {
        background: #0a1620;
        border: 1px solid #17384a;
        selection-background-color: #123240;
        color: #e5f8ff;
    }
    QCheckBox {
        color: #bfd8e4;
        font-size: 12px;
        spacing: 8px;
    }
    QMessageBox {
        background: #060b11;
    }
    """
