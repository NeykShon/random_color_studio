import math
import random

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QLabel, QWidget

from scripts.color_math import RGB_HUE, RYB, from_hsv, interp, luminance, mix, to_hex
from scripts.geometry import clip
from scripts.settings import LANG


class UIPreview(QWidget):
    """Макет приложения в цветах палитры."""
    def __init__(self):
        super().__init__()
        self.colors = [(0, 0, 0)] * 6
        self.setMinimumHeight(260)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg, panel, ink, muted, line, accent = (QColor(*c) for c in self.colors)
        on_accent = QColor("#000" if luminance(self.colors[5]) > .18 else "#fff")
        zoom = min(self.height() / 280, self.width() / 340, 1.3)
        p.translate(0, (self.height() - 280 * zoom) / 2)
        p.scale(zoom, zoom)
        w = self.width() / zoom

        def box(x, y, bw, bh, color, radius=5):
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, y, bw, bh), radius, radius)

        def text(x, y, value, color, size=12, bold=False):
            font = p.font()
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(color)
            p.drawText(QPointF(x, y), value)

        box(0, 0, w, 280, bg, 5)
        box(10, 10, w - 20, 260, panel, 5)
        text(24, 36, LANG["preview_app_title"], ink, 15, True)
        box(w - 46, 20, 22, 22, accent, 11)
        for i, name in enumerate(LANG["preview_tabs"]):
            text(24 + i * 84, 66, name, muted if i else ink, 12, not i)
        box(24, 74, 44, 3, accent, 1)
        box(24, 77, w - 48, 1, line, 0)
        half = (w - 58) / 2
        stats = (
            (LANG["preview_stat_users"], "1 284"),
            (LANG["preview_stat_activity"], "76%"),
        )
        for i, (title, value) in enumerate(stats):
            x = 24 + i * (half + 10)
            box(x, 90, half, 64, line, 5)
            box(x + 1, 91, half - 2, 62, panel, 5)
            text(x + 12, 112, title, muted, 11)
            text(x + 12, 140, value, ink, 20, True)
        box(24, 166, w - 48, 8, line, 4)
        box(24, 166, (w - 48) * .76, 8, accent, 4)
        box(24, 186, w - 48, 30, line)
        text(36, 206, LANG["preview_search"], muted)
        box(24, 230, 110, 30, accent, 5)
        text(48, 250, LANG["preview_save"], on_accent, 12, True)
        box(144, 230, 90, 30, line, 5)
        text(168, 250, LANG["preview_cancel"], ink)


class Wheel(QWidget):
    def __init__(self):
        super().__init__()
        self.points = []
        self.setMinimumHeight(260)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = min(self.width(), self.height()) / 2 - 20
        center = QPointF(self.width() / 2, self.height() / 2)
        ring = QRectF(center.x() - r, center.y() - r, 2 * r, 2 * r)
        for a in range(0, 360, 5):
            color = from_hsv(interp((a + 2) % 360, RYB, RGB_HUE), 1, .95)
            p.setPen(QPen(QColor(*color), 24, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(ring, (90 + a) * 16, 6 * 16)
        spots = []
        for angle, color in sorted(self.points):
            rad = math.radians(90 + angle)
            spots.append((center + QPointF(r * math.cos(rad),
                                           -r * math.sin(rad)), color))
        pen = QPen(self.palette().windowText().color(), 2)
        p.setPen(pen)
        p.drawPolygon(QPolygonF([s for s, _ in spots]))
        pen.setWidth(4)
        p.setPen(pen)
        for spot, color in spots:
            p.setBrush(QColor(*color))
            p.drawEllipse(spot, 12, 12)


class Mosaic(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setGeometry(parent.rect())
        self.seed = random.randrange(10 ** 9)

    def mousePressEvent(self, _):
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rnd = random.Random(self.seed)
        style, size = rnd.choice((0, 1, 2)), 90
        p.fillRect(self.rect(), QColor("#F6E7C1" if style == 2 else "#202020"))
        p.setPen(Qt.NoPen)

        def poly(*points):
            p.setBrush(QColor.fromHsvF(rnd.random(), rnd.uniform(.5, .9),
                                       rnd.uniform(.7, 1)))
            p.drawPolygon(QPolygonF([QPointF(*q) for q in points]))

        cols, rows = self.width() // size + 2, self.height() // size + 2
        seeds = {(i, j): ((i + rnd.uniform(.15, .85)) * size,
                          (j + rnd.uniform(.15, .85)) * size)
                 for i in range(-3, cols + 2) for j in range(-3, rows + 2)}
        for i in range(-1, cols):
            for j in range(-1, rows):
                a, b = i * size, j * size
                c, d = a + size - 3, b + size - 3
                if style == 0:
                    poly((a, b), (c, b), (c, d), (a, d))
                elif style == 1:
                    poly((a, b), (c, b), (a, d))
                    poly((c, b), (c, d), (a, d))
                else:
                    sx, sy = seeds[i, j]
                    s = 2 * size
                    cell = [(sx - s, sy - s), (sx + s, sy - s),
                            (sx + s, sy + s), (sx - s, sy + s)]
                    for di in range(-2, 3):
                        for dj in range(-2, 3):
                            if di or dj:
                                cell = clip(cell, (sx, sy), seeds[i + di, j + dj])
                    poly(*[(sx + (x - sx) * .9, sy + (y - sy) * .9)
                           for x, y in cell])


class ColorSticker(QLabel):
    """Большая наклонённая карточка основного цвета с анимацией поднятия и замятышем."""
    def __init__(self):
        super().__init__()
        self.color = (0, 0, 0)
        self.lifted = True
        self._lift = 1.0
        self._anim = QVariantAnimation(
            self,
            duration=220,
            easingCurve=QEasingCurve.OutCubic,
        )
        self._anim.valueChanged.connect(self._set_lift_value)
        self.setFixedSize(296, 296)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(LANG["sticker_tooltip"])

    def _set_lift_value(self, value):
        self._lift = float(value)
        self.update()

    def setLifted(self, state):
        if self.lifted == state:
            return
        self.lifted = state
        self._anim.stop()
        self._anim.setStartValue(self._lift)
        self._anim.setEndValue(1.0 if state else 0.0)
        self._anim.start()

    def setColor(self, color):
        self.color = color
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = self._lift

        p.translate(self.width() / 2 - 4 * t, self.height() / 2 - 7 * t)
        p.rotate(-5 + 1.5 * t)
        scale = 1.0 + 0.03 * t
        p.scale(scale, scale)

        rect = QRectF(-112, -112, 224, 224)
        outer = rect.adjusted(-5, -5, 5, 5)
        fold = 36.0 * t

        def sticker_path(box, cut):
            path = QPainterPath()
            r = 5.0
            left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
            if cut <= 0.5:
                path.addRoundedRect(box, r, r)
                return path
            path.moveTo(left + r, top)
            path.lineTo(right - r, top)
            path.quadTo(right, top, right, top + r)
            path.lineTo(right, bottom - cut)
            path.lineTo(right - cut, bottom)
            path.lineTo(left + r, bottom)
            path.quadTo(left, bottom, left, bottom - r)
            path.lineTo(left, top + r)
            path.quadTo(left, top, left + r, top)
            path.closeSubpath()
            return path

        p.setPen(Qt.NoPen)
        shadow_offset_x = 4 + 8 * t
        shadow_offset_y = 6 + 12 * t
        p.save()
        p.translate(shadow_offset_x, shadow_offset_y)
        p.setBrush(QColor(0, 0, 0, int(45 + 35 * t)))
        p.drawPath(sticker_path(outer, fold))
        p.restore()

        p.setBrush(QColor(255, 255, 255, 240))
        p.drawPath(sticker_path(outer, fold))

        p.save()
        p.setClipPath(sticker_path(outer, fold))
        p.setBrush(QColor(*self.color))
        p.drawRoundedRect(rect, 3, 3)
        p.restore()

        if fold > 0.5:
            right, bottom = outer.right(), outer.bottom()
            p1 = QPointF(right, bottom - fold)
            p2 = QPointF(right - fold, bottom)
            tip = QPointF(right - fold * 0.88, bottom - fold * 0.88)

            under_shadow = QPolygonF([
                p1,
                p2,
                QPointF(tip.x() - 4 * t, tip.y() + 4 * t),
            ])
            p.setBrush(QColor(0, 0, 0, int(55 * t)))
            p.drawPolygon(under_shadow)

            flap = QPolygonF([p1, tip, p2])
            flap_grad = QLinearGradient(
                tip,
                QPointF((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2),
            )
            back_light = mix(self.color, (255, 255, 255), 0.88)
            back_shade = mix(self.color, (210, 210, 215), 0.72)
            flap_grad.setColorAt(0.0, QColor(*back_light))
            flap_grad.setColorAt(1.0, QColor(*back_shade))
            p.setBrush(flap_grad)
            p.setPen(QPen(QColor(0, 0, 0, 35), 0.8))
            p.drawPolygon(flap)
            p.setPen(Qt.NoPen)

        ink = QColor("#000000" if luminance(self.color) > .18 else "#FFFFFF")
        p.setPen(ink)
        font = p.font()
        font.setPixelSize(25)
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(-100, -16, 200, 42), Qt.AlignCenter,
                   to_hex(self.color))
        font.setPixelSize(10)
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor(ink.red(), ink.green(), ink.blue(), 190))
        p.drawText(QRectF(-100, 28, 200, 20), Qt.AlignCenter,
                   LANG["sticker_subtitle"])
