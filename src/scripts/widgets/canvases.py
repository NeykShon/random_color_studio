import math
import random
import time
from scripts.motion import is_busy

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRect,
    QRectF,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QRegion,
)
from PySide6.QtWidgets import QLabel, QWidget

from scripts.color_math import RGB_HUE, RYB, from_hsv, interp, luminance, mix, to_hex
from scripts.geometry import clip
from scripts.settings import LANG, PREFS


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
    grabbed = Signal(int)
    dragged = Signal(int, float)

    def angle_at(self, pos):
        dx, dy = pos.x() - self.width() / 2, self.height() / 2 - pos.y()
        return (math.degrees(math.atan2(dy, dx)) - 90) % 360

    def mousePressEvent(self, e):
        angle = self.angle_at(e.position())
        gap = lambda i: abs((self.points[i][0] - angle + 180) % 360 - 180)  # noqa: E731
        self.held = min(range(len(self.points)), key=gap) if self.points else None
        if self.held is not None:
            self.grabbed.emit(self.held)

    def mouseMoveEvent(self, e):
        if self.held is not None:
            self.dragged.emit(self.held, self.angle_at(e.position()))

    def __init__(self):
        super().__init__()
        self.points = []
        self.held = None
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


class WinterOverlay(QWidget):
    """Новогодняя пасхалка (20 декабря — 10 января): падающие снежинки и снеговик в углу."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setGeometry(parent.rect())
        self.flakes = []
        self._phase = 0.0
        self._wave_t = 0.0
        self._init_flakes(65)
        self._sprites, self._last = {}, time.monotonic()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)

    def _init_flakes(self, count):
        w = max(self.width(), 1280)
        h = max(self.height(), 780)
        self.flakes = []
        for _ in range(count):
            self.flakes.append([
                random.uniform(0, w),
                random.uniform(0, h),
                random.uniform(2.2, 5.8),
                random.uniform(0.7, 2.0),
                random.uniform(0, math.tau),
                random.random() > 0.65,
            ])

    def resizeEvent(self, e):
        self.setGeometry(self.parentWidget().rect())
        super().resizeEvent(e)

    def _flake_rect(self, flake):
        half = int(flake[2]) + 8
        return QRect(int(flake[0]) - half, int(flake[1]) - half, half * 2, half * 2)

    def _tick(self):
        if not self.isVisible() or is_busy():
            return
        now = time.monotonic()
        k = min(3.0, (now - self._last) / 0.033)  # скорость не зависит от частоты кадров
        self._last = now
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        self._phase += 0.04 * k
        if self._wave_t > 0:
            self._wave_t = max(0.0, self._wave_t - 0.025 * k)

        dirty = QRegion(QRect(int(w / 2) - 275, h - 130, 120, 130))  # снеговик
        for flake in self.flakes:
            before = self._flake_rect(flake)
            flake[1] += flake[3] * k
            flake[0] += math.sin(self._phase + flake[4]) * 0.65 * k
            if flake[1] > h + 10:
                flake[1] = -10.0
                flake[0] = random.uniform(0, w)
            if flake[0] < -10:
                flake[0] = w + 10
            elif flake[0] > w + 10:
                flake[0] = -10
            dirty += before
            dirty += self._flake_rect(flake)
        self.update(dirty)

    def _sprite(self, r, detailed, turn):
        """Снежинка рисуется один раз, дальше копируется готовой картинкой."""
        key = (r, detailed, turn)
        if key not in self._sprites:
            half = int(r) + 6
            ratio = self.devicePixelRatioF()
            pix = QPixmap(int(half * 2 * ratio), int(half * 2 * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            if detailed:
                self._draw_snowflake(p, half, half, r + 1.5, math.radians(turn * 5))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 185))
                p.drawEllipse(QPointF(half, half), r * 0.65, r * 0.65)
            p.end()
            self._sprites[key] = (pix, half)
        return self._sprites[key]

    def wave_hello(self):
        self._wave_t = 1.0

    def _draw_snowflake(self, p, x, y, r, angle):
        p.save()
        p.translate(x, y)
        p.rotate(math.degrees(angle))
        p.setPen(QPen(QColor(255, 255, 255, 210), 1.3, Qt.SolidLine, Qt.RoundCap))
        for i in range(3):
            p.rotate(60)
            p.drawLine(QPointF(-r, 0), QPointF(r, 0))
            branch = r * 0.45
            p.drawLine(QPointF(r * 0.55, 0), QPointF(r * 0.55 + branch * 0.6, -branch * 0.6))
            p.drawLine(QPointF(r * 0.55, 0), QPointF(r * 0.55 + branch * 0.6, branch * 0.6))
            p.drawLine(QPointF(-r * 0.55, 0), QPointF(-r * 0.55 - branch * 0.6, -branch * 0.6))
            p.drawLine(QPointF(-r * 0.55, 0), QPointF(-r * 0.55 - branch * 0.6, branch * 0.6))
        p.restore()

    def _draw_snowman(self, p):
        # Размещаем снеговика внизу по центру между левой и правой карточками
        cx = self.width() / 2 - 215
        by = self.height() - 16
        sway = math.sin(self._phase * 0.8) * 1.5

        p.save()
        p.translate(cx, by)

        # Лёгкий сугроб под снеговиком
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 195))
        p.drawEllipse(QPointF(0, 2), 46, 12)

        def snow_ball(x, y, r):
            grad = QRadialGradient(x - r * 0.28, y - r * 0.28, r * 1.35)
            grad.setColorAt(0.0, QColor(255, 255, 255, 245))
            grad.setColorAt(0.75, QColor(236, 244, 255, 240))
            grad.setColorAt(1.0, QColor(200, 218, 240, 235))
            p.setBrush(grad)
            p.setPen(QPen(QColor(180, 200, 225, 140), 1.0))
            p.drawEllipse(QPointF(x, y), r, r)

        # Три снежных кома
        snow_ball(0, -18, 22)
        snow_ball(sway * 0.5, -48, 16)
        snow_ball(sway, -71, 12)

        # Руки-веточки (правая машет при клике)
        p.setPen(QPen(QColor(102, 68, 42, 230), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-14 + sway * 0.5, -50), QPointF(-30 + sway * 0.5, -60))
        p.drawLine(QPointF(-25 + sway * 0.5, -57), QPointF(-28 + sway * 0.5, -64))

        arm_wave = math.sin(self._phase * 5.0) * 10 * self._wave_t
        p.drawLine(
            QPointF(14 + sway * 0.5, -50),
            QPointF(30 + sway * 0.5, -62 - arm_wave),
        )
        p.drawLine(
            QPointF(25 + sway * 0.5, -58 - arm_wave * 0.7),
            QPointF(29 + sway * 0.5, -65 - arm_wave),
        )

        # Красный шарф
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(218, 56, 56, 235))
        p.drawRoundedRect(QRectF(-12 + sway * 0.8, -61, 24, 5.5), 2.5, 2.5)
        p.drawRoundedRect(QRectF(4 + sway * 0.8, -58, 5.5, 15), 2.5, 2.5)

        # Пуговицы-угольки
        p.setBrush(QColor(40, 45, 55, 230))
        for py in (-51, -44, -24, -15):
            p.drawEllipse(QPointF(sway * 0.4, py), 1.8, 1.8)

        # Глаза
        p.drawEllipse(QPointF(-4 + sway, -73), 1.6, 1.6)
        p.drawEllipse(QPointF(4 + sway, -73), 1.6, 1.6)

        # Нос-морковка
        p.setBrush(QColor(245, 130, 32, 245))
        carrot = QPolygonF([
            QPointF(sway, -70),
            QPointF(sway + 11, -68.5),
            QPointF(sway, -67),
        ])
        p.drawPolygon(carrot)

        # Ведёрко на голове
        p.save()
        p.translate(sway, -81)
        p.rotate(-8)
        hat_grad = QLinearGradient(-8, -12, 8, 0)
        hat_grad.setColorAt(0.0, QColor(90, 105, 125, 240))
        hat_grad.setColorAt(1.0, QColor(50, 60, 75, 240))
        p.setBrush(hat_grad)
        bucket = QPolygonF([
            QPointF(-6.5, -12),
            QPointF(6.5, -12),
            QPointF(8.5, 0),
            QPointF(-8.5, 0),
        ])
        p.drawPolygon(bucket)
        p.restore()

        p.restore()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        flakes = self.flakes if PREFS["animations"] else []  # без анимаций снега нет
        for x, y, r, _, phase, detailed in flakes:
            # у снежинки 60-градусная симметрия: 12 поворотов по 5 градусов хватает
            turn = int(math.degrees(self._phase * 0.4 + phase) / 5) % 12 if detailed else 0
            pix, half = self._sprite(round(r * 2) / 2, detailed, turn)
            p.drawPixmap(QPointF(x - half, y - half), pix)

        self._draw_snowman(p)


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
        self.resize(332, 332)  # размер задаёт окно: в углу стикер меньше
        self._cache = {}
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
        if not PREFS["animations"]:
            self._set_lift_value(1.0 if state else 0.0)
            return
        self._anim.setStartValue(self._lift)
        self._anim.setEndValue(1.0 if state else 0.0)
        self._anim.start()

    def setColor(self, color):
        self.color = color
        self.update()

    def paintEvent(self, _):
        """Стикер рисуется в картинку один раз, при движении она только копируется."""
        ratio = self.devicePixelRatioF()
        key = (tuple(self.color), round(self._lift * 24), LANG["sticker_subtitle"], ratio)
        pix = self._cache.get(key)
        if pix is None:
            if len(self._cache) > 40:
                self._cache.clear()
            pix = QPixmap(int(332 * ratio), int(332 * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing)
            self._draw(painter, key[1] / 24)
            painter.end()
            self._cache[key] = pix
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), pix)

    def _draw(self, p, t):
        p.translate(166 - 4 * t, 166 - 7 * t)
        p.rotate(-5 * t)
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

            def curl(shift):
                """Отворот одной плавной дугой, без углов."""
                move = QPointF(-shift, shift)
                path = QPainterPath(p1)
                path.cubicTo(p1 + (tip - p1) * 0.92 + move, p2 + (tip - p2) * 0.92 + move, p2)
                path.closeSubpath()
                return path

            p.setBrush(QColor(0, 0, 0, int(55 * t)))
            p.drawPath(curl(4 * t))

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
            p.drawPath(curl(0))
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
