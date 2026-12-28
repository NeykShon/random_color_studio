"""Всплывающее сообщение под стикером."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from scripts.settings import PREFS


class Toast(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.text, self.t = app, "", 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.anim = QVariantAnimation(self, duration=170, easingCurve=QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.step)
        # один перезапускаемый таймер: старое сообщение не сотрёт новое раньше срока
        self.timer = QTimer(self, singleShot=True, interval=2400)
        self.timer.timeout.connect(lambda: self.fade(0.0))
        self.hide()

    def font_(self):
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setBold(True)
        return font

    def show_message(self, text):
        self.text = text
        width = min(QFontMetrics(self.font_()).horizontalAdvance(text) + 70, self.app.width() - 40)
        self.resize(width, 56)
        self.place()
        self.show()
        self.raise_()
        if self.app.winter:
            self.app.winter.raise_()
        self.fade(1.0)
        self.timer.start()
        self.update()

    def place(self):
        spot = self.app.spot.geometry()
        self.move(spot.center().x() - self.width() // 2, spot.bottom() + 6)

    def fade(self, goal):
        self.anim.stop()
        if not PREFS["animations"]:
            self.step(goal)
            return
        self.anim.setStartValue(self.t)
        self.anim.setEndValue(goal)
        self.anim.start()

    def step(self, value):
        self.t = float(value)
        if self.t <= 0:
            self.hide()
        self.update()

    def paintEvent(self, _):
        panel, ink = self.app.qss_colors
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.t)
        p.translate(0, 10 * (1.0 - self.t))
        pill = QRectF(4, 2, self.width() - 8, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawRoundedRect(pill.translated(0, 3), 20, 20)
        p.setBrush(QColor(*panel))
        p.drawRoundedRect(pill, 20, 20)
        badge = QRectF(12, 10, 24, 24)
        p.setBrush(QColor(*ink))
        p.drawEllipse(badge)
        p.setPen(QPen(QColor(*panel), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([badge.center() + d for d in self.tick_points()])
        p.setPen(QColor(*ink))
        p.setFont(self.font_())
        p.drawText(pill.adjusted(40, 0, -12, 0), Qt.AlignCenter, self.text)

    @staticmethod
    def tick_points():
        from PySide6.QtCore import QPointF
        return [QPointF(-5, 0), QPointF(-1.5, 3.5), QPointF(5.5, -3.5)]
