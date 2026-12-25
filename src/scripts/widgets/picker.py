"""Быстрый выбор цвета: квадрат насыщенности и яркости, тон и готовые цвета."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QPushButton, QVBoxLayout, QWidget

from scripts.widgets.controls import CardFrame, Slider, header

PRESETS = (
    "#E53935", "#FB8C00", "#FDD835", "#7CB342", "#43A047", "#00897B", "#00ACC1", "#1E88E5",
    "#3949AB", "#8E24AA", "#D81B60", "#6D4C41", "#FFFFFF", "#BDBDBD", "#616161", "#121212",
)


class ColorSquare(QWidget):
    """По горизонтали насыщенность, по вертикали яркость."""
    moved = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.hue, self.sat, self.val = 0.0, 0.0, 0.0
        self.setFixedSize(276, 220)
        self.setCursor(Qt.CrossCursor)

    def area(self):
        return QRectF(self.rect()).adjusted(9, 9, -9, -9)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = self.area()
        path = QPainterPath()
        path.addRoundedRect(area, 5, 5)
        white = QLinearGradient(area.topLeft(), area.topRight())
        white.setColorAt(0, QColor("#FFFFFF"))
        white.setColorAt(1, QColor.fromHsvF(self.hue, 1, 1))
        p.fillPath(path, white)
        black = QLinearGradient(area.topLeft(), area.bottomLeft())
        black.setColorAt(0, QColor(0, 0, 0, 0))
        black.setColorAt(1, QColor(0, 0, 0, 255))
        p.fillPath(path, black)

        spot = QPointF(area.left() + self.sat * area.width(),
                       area.top() + (1 - self.val) * area.height())
        p.setBrush(QColor.fromHsvF(self.hue, self.sat, self.val))
        p.setPen(QPen(QColor(0, 0, 0, 120), 5))
        p.drawEllipse(spot, 8, 8)
        p.setPen(QPen(QColor("#FFFFFF"), 2.5))
        p.drawEllipse(spot, 8, 8)

    def mousePressEvent(self, e):
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        area = self.area()
        sat = min(1.0, max(0.0, (e.position().x() - area.left()) / area.width()))
        val = 1 - min(1.0, max(0.0, (e.position().y() - area.top()) / area.height()))
        self.moved.emit(sat, val)


class ColorPicker(CardFrame):
    def __init__(self, app, title):
        super().__init__(app)
        self.app = app
        self.current = None  # цвет, которому соответствуют ползунки
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 12, 12, 12)
        box.addLayout(header(title, "help_picker", app.toggle_picker))
        self.square = ColorSquare()
        self.square.moved.connect(self.pick_sv)
        box.addWidget(self.square)
        self.hue = Slider(359)
        self.hue.stops = [QColor.fromHsv(min(h, 359), 255, 255).getRgb()[:3]
                          for h in range(0, 361, 30)]
        self.hue.valueChanged.connect(self.pick_hue)
        box.addWidget(self.hue)
        grid = QGridLayout()
        grid.setSpacing(4)
        for i, code in enumerate(PRESETS):
            b = QPushButton()
            b.setFixedSize(30, 30)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(code)
            b.setStyleSheet(f"QPushButton {{ background:{code}; border-radius:5px; padding:0;"
                            "border:1px solid rgba(128,128,128,120) }")
            b.clicked.connect(lambda _=False, c=code: self.app.put_color(QColor(c).getRgb()[:3]))
            grid.addWidget(b, i // 8, i % 8)
        box.addLayout(grid)
        self.setFixedSize(self.sizeHint())
        self.hide()

    def sync(self):
        """Подстраивает квадрат и тон под выбранный в программе цвет."""
        color = tuple(self.app.selected)
        if self.isHidden() or color == self.current:
            return
        self.current = color
        h, s, v, _ = QColor(*color).getHsvF()
        if h >= 0:  # у серых тона нет, оставляем прежний
            self.square.hue = h
        self.square.sat, self.square.val = s, v
        self.hue.blockSignals(True)
        self.hue.setValue(round(self.square.hue * 360) % 360)
        self.hue.blockSignals(False)
        self.hue.update()
        self.square.update()

    def emit_color(self):
        sq = self.square
        color = QColor.fromHsvF(sq.hue, sq.sat, sq.val).getRgb()[:3]
        self.current = color  # чтобы sync не сбил положение из-за округления
        sq.update()
        self.app.put_color(color)

    def pick_sv(self, sat, val):
        self.square.sat, self.square.val = sat, val
        self.emit_color()

    def pick_hue(self, value):
        self.square.hue = value / 360
        self.emit_color()
