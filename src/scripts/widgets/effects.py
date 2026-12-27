"""Стартовая заставка и пасхалка с мыльными пузырями."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget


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
