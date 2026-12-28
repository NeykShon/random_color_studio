"""Всплывающее сообщение под стикером."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from scripts.motion import busy
from scripts.settings import PREFS


class Toast(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.text, self.t = app, "", 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.anim = QVariantAnimation(self, duration=170, easingCurve=QEasingCurve.OutCubic)
        self.goal, self.icon = 0.0, "check"
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(self.done)
        # один перезапускаемый таймер: старое сообщение не сотрёт новое раньше срока
        self.timer = QTimer(self, singleShot=True, interval=2400)
        self.timer.timeout.connect(lambda: self.fade(0.0))
        self.hide()

    def font_(self):
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setBold(True)
        return font

    def show_message(self, text, icon="check"):
        self.text, self.icon = text, icon
        width = min(QFontMetrics(self.font_()).horizontalAdvance(text) + 70, self.app.width() - 40)
        self.resize(width, 56)
        self.place()
        self.show()
        self.raise_()
        if self.app.winter:
            self.app.winter.raise_()
        self.timer.start()
        if self.t < 1.0:  # уже видимое сообщение только меняет текст, без мигания
            self.fade(1.0)
        self.update()

    def place(self):
        spot = self.app.spot.geometry()
        self.move(spot.center().x() - self.width() // 2, spot.bottom() + 6)

    def fade(self, goal):
        self.anim.stop()
        self.goal = goal
        if not PREFS["animations"]:
            self.step(goal)
            self.done()
            return
        busy(0.2)
        self.anim.setStartValue(self.t)
        self.anim.setEndValue(goal)
        self.anim.start()

    def step(self, value):
        self.t = float(value)
        self.update()

    def done(self):
        if self.goal <= 0:  # прячем только по окончании исчезновения, а не по первому кадру
            self.hide()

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
        p.setPen(QPen(QColor(*panel), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.save()
        p.translate(badge.center())
        draw_icon(p, self.icon)
        p.restore()
        p.setPen(QColor(*ink))
        p.setFont(self.font_())
        p.drawText(pill.adjusted(40, 0, -12, 0), Qt.AlignCenter, self.text)


def draw_icon(p, kind):
    """Значок действия в круге, координаты от его центра."""
    def line(*points):
        p.drawPolyline([QPointF(x, y) for x, y in points])

    if kind == "copy":
        line((-6, 2), (-6, -6), (2, -6))
        p.drawRoundedRect(QRectF(-2, -2, 8, 8), 1.5, 1.5)
    elif kind == "save":  # закладка
        line((-4, -6), (4, -6), (4, 6), (0, 2.5), (-4, 6), (-4, -6))
    elif kind in ("undo", "redo"):
        if kind == "redo":
            p.scale(-1, 1)
        arc = QPainterPath(QPointF(-4, -2))
        arc.cubicTo(3, -6, 9, 1, 3, 6)
        p.drawPath(arc)
        line((-3, -7), (-6, -1), (0, 0))
    elif kind == "export":
        line((-6, 2), (-6, 6), (6, 6), (6, 2))
        line((0, 2), (0, -6))
        line((-4, -2.5), (0, -6.5), (4, -2.5))
    elif kind == "lock":
        p.drawRoundedRect(QRectF(-5, -1, 10, 7.5), 1.5, 1.5)
        p.drawArc(QRectF(-3.5, -6.5, 7, 10), 0, 180 * 16)
    elif kind == "warn":
        line((0, -6), (0, 1.5))
        p.drawPoint(QPointF(0, 5.5))
    elif kind == "info":
        p.drawPoint(QPointF(0, -5.5))
        line((0, -1.5), (0, 6))
    else:
        line((-5, 0), (-1.5, 3.5), (5.5, -3.5))
