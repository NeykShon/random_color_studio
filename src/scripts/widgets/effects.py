"""Стартовая заставка и пасхалка с мыльными пузырями."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget


class Intro(QWidget):
    """Стикер с крутящимся колесом гармоник и названием. Клик пропускает."""
    def __init__(self, app, name):
        super().__init__(app)
        self.app, self.name = app, name
        self.color = QColor(*app.color)
        self.start = time.monotonic()
        self.setGeometry(app.rect())
        self.timer = QTimer(self, interval=16)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.show()
        self.raise_()

    def tick(self):
        if time.monotonic() - self.start > 2.6:
            self.finish()
        else:
            self.update()

    def finish(self):
        self.timer.stop()
        self.hide()
        self.deleteLater()

    def mousePressEvent(self, _):
        self.finish()

    def paintEvent(self, _):
        t = time.monotonic() - self.start
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(min(1.0, max(0.0, (2.6 - t) / 0.5)))  # в конце растворяется
        p.fillRect(self.rect(), self.color.darker(190))
        center = QPointF(self.width() / 2, self.height() / 2)
        pop = 1 - (1 - min(1.0, t / 0.5)) ** 3
        p.translate(center)
        p.scale(0.85 + 0.15 * pop, 0.85 + 0.15 * pop)
        sticker = QRectF(-166, -166, 332, 332)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawRoundedRect(sticker.translated(8, 10), 8, 8)
        p.setBrush(QColor("#F7F5F0"))
        p.drawRoundedRect(sticker, 8, 8)

        spin = (1 - (1 - min(1.0, t / 2.2)) ** 2) * 420
        ring = QRectF(-125, -125, 250, 250)
        for i in range(12):
            p.setPen(QPen(QColor.fromHsv(i * 30, 205, 235), 22, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(ring, int((spin + i * 30) * 16), 29 * 16)
        points = [QPointF(125 * math.cos(math.radians(spin + a)),
                          -125 * math.sin(math.radians(spin + a))) for a in (15, 135, 255)]
        p.setPen(QPen(QColor(40, 40, 40, 110), 2))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF(points))
        p.setPen(QPen(QColor("#FFFFFF"), 4))
        for i, point in enumerate(points):
            p.setBrush(QColor.fromHsv((i * 120 + 15) % 360, 205, 235))
            p.drawEllipse(point, 12, 12)

        font = QFont(self.font())
        font.setPixelSize(24)
        font.setBold(True)
        p.setFont(font)
        ink = QColor("#222222")
        ink.setAlphaF(min(1.0, max(0.0, (t - 0.45) / 0.6)))
        p.setPen(ink)
        p.drawText(QRectF(-95, -60, 190, 120), Qt.AlignCenter | Qt.TextWordWrap, self.name)


class Bubbles(QWidget):
    """Пузыри вылетают из края окна и за 6 секунд все лопаются."""
    def __init__(self, app):
        super().__init__(app)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(app.rect())
        w, h = self.width(), self.height()
        side = random.choice((-1, 1))
        self.bubbles = [{
            "x": -60 if side > 0 else w + 60, "y": random.uniform(h * 0.3, h * 0.95),
            "vx": side * random.uniform(w * 0.18, w * 0.75), "vy": random.uniform(-70, -20),
            "r": random.uniform(20, 52), "pop": random.uniform(2.6, 5.7),
            "phase": random.uniform(0, 6.3)} for _ in range(10)]
        self.start = time.monotonic()
        self.dirty = QRegion()
        self.timer = QTimer(self, interval=16)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.show()
        self.raise_()

    def place(self, b, t):
        moment = min(t, b["pop"])
        ease = 1 - math.exp(-moment * 1.1)  # резкий вылет и плавное торможение
        return QPointF(b["x"] + b["vx"] * ease + 9 * math.sin(moment * 2 + b["phase"]),
                       b["y"] + b["vy"] * moment)

    def tick(self):
        t = time.monotonic() - self.start
        if t > 6.0:
            self.timer.stop()
            self.deleteLater()
            return
        now = QRegion()
        for b in self.bubbles:
            if t < b["pop"] + 0.3:
                c, r = self.place(b, t), b["r"] * 1.9
                now += QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r).toAlignedRect()
        self.update(now + self.dirty)
        self.dirty = now

    def paintEvent(self, _):
        t = time.monotonic() - self.start
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for b in self.bubbles:
            c, r, burst = self.place(b, t), b["r"], (t - b["pop"]) / 0.3
            if burst >= 1:
                continue
            if burst > 0:  # лопнул: расходящиеся брызги
                p.setPen(QPen(QColor(255, 255, 255, int(230 * (1 - burst))), 2.5,
                              Qt.SolidLine, Qt.RoundCap))
                for i in range(9):
                    a = b["phase"] + i * math.tau / 9
                    d = QPointF(math.cos(a), math.sin(a))
                    p.drawLine(c + d * r * (1 + burst * 0.5), c + d * r * (1.2 + burst * 0.6))
                continue
            film = QRadialGradient(c, r)
            film.setColorAt(0.0, QColor(255, 255, 255, 8))
            film.setColorAt(0.75, QColor(150, 215, 255, 45))
            film.setColorAt(0.9, QColor(255, 170, 235, 95))
            film.setColorAt(1.0, QColor(255, 255, 255, 190))
            p.setPen(QPen(QColor(255, 255, 255, 150), 1.2))
            p.setBrush(film)
            p.drawEllipse(c, r, r)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 210))
            p.drawEllipse(c + QPointF(-r * 0.4, -r * 0.45), r * 0.18, r * 0.11)
