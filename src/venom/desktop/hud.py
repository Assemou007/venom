"""HUD circulaire natif, dessiné avec QPainter (aucun moteur web)."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from venom.desktop.theme import STATE_COLORS, STATE_SPEEDS


class HudWidget(QWidget):
    """Anneaux, aiguilles, waveform radiale et particules réactives."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(320, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._state = "idle"
        self._level = 0.0
        self._target_level = 0.0
        self._tone = 0.35
        self._target_tone = 0.35
        self._phase = 0.0
        self._scan = 0.0
        self._pulse = 0.0
        self._last = 0.0
        generator = random.Random(7)
        self._particles = [
            {
                "angle": generator.random() * math.tau,
                "speed": generator.uniform(0.18, 0.7) * (1 if i % 2 else -1),
                "orbit": generator.uniform(0.62, 0.9),
                "size": generator.uniform(0.8, 2.4),
                "wobble": generator.uniform(0.02, 0.08),
            }
            for i in range(26)
        ]
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._static_cache: QPixmap | None = None
        self._static_key: tuple[object, ...] | None = None

    # ------------------------------------------------------------- visibilité

    def showEvent(self, event) -> None:  # noqa: N802 - API Qt
        super().showEvent(event)
        if not self._timer.isActive():
            self._last = 0.0
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - API Qt
        self._timer.stop()
        super().hideEvent(event)

    # ------------------------------------------------------------- état public

    def set_state(self, state: str) -> None:
        if state not in STATE_COLORS:
            state = "idle"
        if state != self._state:
            self._state = state
            self._scan = 0.0
            # L'état veille reste fluide à 20 fps ; les états actifs à 30 fps.
            self._timer.setInterval(50 if state == "idle" else 33)
            if state == "wake":
                self._pulse = 1.0
            self.update()

    def set_audio(self, level: float, tone: float) -> None:
        self._target_level = max(0.0, min(1.0, float(level) * 3.4))
        self._target_tone = max(0.0, min(1.0, float(tone)))

    def state(self) -> str:
        return self._state

    # ----------------------------------------------------------------- animation

    def _tick(self) -> None:
        dt = self._timer.interval() / 1000.0
        speed = STATE_SPEEDS.get(self._state, 0.2)
        self._phase += dt * speed
        self._scan += dt * (0.35 + speed)
        self._level += (self._target_level - self._level) * min(1.0, dt * 7.0)
        self._tone += (self._target_tone - self._tone) * min(1.0, dt * 3.5)
        if self._pulse > 0:
            self._pulse = max(0.0, self._pulse - dt * 0.75)
        self.update()

    # ------------------------------------------------------------------- dessin

    def _draw_static(
        self,
        painter: QPainter,
        center: QPointF,
        radius: float,
        color: QColor,
    ) -> None:
        """Glow, anneaux et crochets : peints une fois dans un pixmap cache."""
        glow = QRadialGradient(center, radius * 1.16)
        glow.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 26))
        glow.setColorAt(0.55, QColor(color.red(), color.green(), color.blue(), 7))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, radius * 1.16, radius * 1.16)

        for ratio, alpha, width in ((0.98, 90, 1.1), (0.82, 38, 1.0), (0.52, 26, 1.0)):
            ring = QColor(color)
            ring.setAlpha(alpha)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, width))
            painter.drawEllipse(center, radius * ratio, radius * ratio)

        bracket = QColor(color)
        bracket.setAlpha(80)
        painter.setPen(QPen(bracket, 1.0))
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x = center.x() + sx * radius * 0.97
            y = center.y() + sy * radius * 0.97
            painter.drawLine(QPointF(x, y), QPointF(x - sx * radius * 0.05, y))
            painter.drawLine(QPointF(x, y), QPointF(x, y - sy * radius * 0.05))

    def _static_layer(
        self,
        center: QPointF,
        radius: float,
        color: QColor,
        key: tuple[object, ...],
    ) -> QPixmap:
        if self._static_cache is not None and self._static_key == key:
            return self._static_cache
        dpr = self.devicePixelRatioF()
        pixmap = QPixmap(
            max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr))
        )
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)
        layer = QPainter(pixmap)
        layer.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._draw_static(layer, center, radius, color)
        layer.end()
        self._static_cache = pixmap
        self._static_key = key
        return pixmap

    def paintEvent(self, _event) -> None:  # noqa: N802 - API Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        center = rect.center()
        radius = min(rect.width(), rect.height()) / 2 - 12
        if radius < 60:
            return

        # La teinte est quantifiée pour que le cache statique reste utile
        # pendant les variations de voix.
        tone_bucket = min(5, max(0, int(self._tone * 6)))
        tone_effective = (tone_bucket + 0.5) / 6.0
        color = QColor(STATE_COLORS.get(self._state, STATE_COLORS["idle"]))
        color = color.lighter(100 + int(tone_effective * 22))

        key = (
            self.width(),
            self.height(),
            self._state,
            tone_bucket,
            round(self.devicePixelRatioF(), 2),
        )
        painter.drawPixmap(0, 0, self._static_layer(center, radius, color, key))

        # Graduations : réagissent au niveau et à la tonalité. Deux chemins
        # groupés (majeures/mineures) au lieu de 96 changements de stylo.
        minor_ticks = QPainterPath()
        major_ticks = QPainterPath()
        painter.save()
        painter.translate(center)
        count = 96
        base_r = radius * 0.90
        for index in range(count):
            angle = (index / count) * math.tau - math.pi / 2
            major = index % 8 == 0
            tick_energy = 0.45 + 0.55 * abs(
                math.sin(index * 0.7 + self._phase * 5.0 + self._tone * 4.0)
            )
            length = (4.0 if major else 2.0) + self._level * 13.0 * tick_energy
            end = base_r + length
            path = major_ticks if major else minor_ticks
            path.moveTo(QPointF(math.cos(angle) * base_r, math.sin(angle) * base_r))
            path.lineTo(QPointF(math.cos(angle) * end, math.sin(angle) * end))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        tick_alpha = min(220, 150 + int(self._level * 70))
        minor_color = QColor(color)
        minor_color.setAlpha(min(160, 60 + int(self._level * 70)))
        painter.setPen(QPen(minor_color, 1.0))
        painter.drawPath(minor_ticks)
        major_color = QColor(color)
        major_color.setAlpha(tick_alpha)
        painter.setPen(QPen(major_color, 2.0))
        painter.drawPath(major_ticks)
        painter.restore()

        # Arcs animés.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index, (ratio, span, alpha, width) in enumerate(
            ((0.93, 58, 190, 2.2), (0.77, 32, 100, 1.4), (0.68, 14, 170, 1.2))
        ):
            arc_color = QColor(color)
            arc_color.setAlpha(alpha)
            painter.setPen(
                QPen(arc_color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            start = (self._scan * (1.0 + index * 0.35) + index * 110) % 360
            arc_rect = QRectF(
                center.x() - radius * ratio,
                center.y() - radius * ratio,
                radius * ratio * 2,
                radius * ratio * 2,
            )
            painter.drawArc(arc_rect, int(start * 16), int(span * 16))

        # Waveform radiale pendant l'écoute et la parole.
        if self._state in {"listening", "speaking", "wake"} or self._level > 0.025:
            painter.save()
            painter.translate(center)
            points = 180
            base = radius * 0.59
            pen = QPen(QColor(color.red(), color.green(), color.blue(), 185), 1.35)
            painter.setPen(pen)
            path = QPainterPath()
            for index in range(points + 1):
                angle = (index / points) * math.tau - math.pi / 2
                wave = (
                    math.sin(index * 0.29 + self._phase * 8.0)
                    * 0.5
                    + math.sin(index * 0.11 - self._phase * 5.0) * 0.3
                    + math.sin(index * 0.73 + self._tone * 9.0) * 0.2
                )
                amplitude = self._level * radius * 0.17 * (0.25 + abs(wave))
                radial = base + amplitude
                point = QPointF(math.cos(angle) * radial, math.sin(angle) * radial)
                if index == 0:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
            painter.drawPath(path)
            painter.restore()

        # Particules orbitales, regroupées en un seul chemin.
        particles = QPainterPath()
        for particle in self._particles:
            angle = particle["angle"] + self._phase * particle["speed"] * 0.7
            orbit = radius * particle["orbit"] + math.sin(
                self._phase * 2.0 + particle["angle"] * 3
            ) * radius * particle["wobble"]
            x = center.x() + math.cos(angle) * orbit
            y = center.y() + math.sin(angle) * orbit
            size = particle["size"] * (1.0 + self._level)
            particles.addEllipse(QPointF(x, y), size, size)
        alpha = 36 + int(120 * (0.25 + self._level))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), alpha))
        painter.drawPath(particles)

        # Onde de choc du réveil.
        if self._pulse > 0:
            shock = QColor(240, 252, 255, int(140 * self._pulse))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(shock, 2.0))
            wave_radius = radius * (0.18 + (1.0 - self._pulse) * 0.96)
            painter.drawEllipse(center, wave_radius, wave_radius)

        # Cœur.
        core_radius = radius * (0.105 + self._level * 0.055 + self._pulse * 0.02)
        core = QRadialGradient(center, core_radius * 2.4)
        core.setColorAt(0.0, QColor(240, 255, 255, 230))
        core.setColorAt(0.34, QColor(color.red(), color.green(), color.blue(), 190))
        core.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(core)
        painter.drawEllipse(center, core_radius * 2.4, core_radius * 2.4)

        inner = QLinearGradient(
            center.x(), center.y() - core_radius, center.x(), center.y() + core_radius
        )
        inner.setColorAt(0.0, QColor(255, 255, 255, 245))
        inner.setColorAt(0.55, QColor(color.red(), color.green(), color.blue(), 235))
        inner.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 120))
        painter.setBrush(inner)
        painter.setPen(QPen(QColor(255, 255, 255, 130), 1.2))
        painter.drawEllipse(center, core_radius, core_radius)

        # « V » discret au centre du cœur.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(
                QColor(3, 18, 24, 190),
                max(1.2, core_radius * 0.12),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
        )
        painter.drawPolyline(
            [
                QPointF(center.x() - core_radius * 0.32, center.y() - core_radius * 0.22),
                QPointF(center.x(), center.y() + core_radius * 0.34),
                QPointF(center.x() + core_radius * 0.32, center.y() - core_radius * 0.22),
            ]
        )
