from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QPushButton,
    QSlider,
    QWidget,
)

from scripts.color_math import luminance, to_hex


def button(text, slot, primary=False):
    b = QPushButton(text)
    b.setFocusPolicy(Qt.NoFocus)
    b.setCursor(Qt.PointingHandCursor)
    b.setProperty("primary", primary)
    b.clicked.connect(lambda _=False: slot())
    return b


def card(parent, width):
    frame = QFrame(parent, objectName="card")
    frame.setFixedWidth(width)
    shadow = QGraphicsDropShadowEffect(blurRadius=48, xOffset=0, yOffset=12)
    shadow.setColor(QColor(0, 0, 0, 110))
    frame.setGraphicsEffect(shadow)
    return frame


class Swatch(QPushButton):
    """ЛКМ выбирает цвет, ПКМ сразу делает основным."""
    def __init__(self, app, height=40):
        super().__init__()
        self.app, self.color = app, (0, 0, 0)
        self.setMinimumSize(20, height)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.kind, self.index = None, None
        self.clicked.connect(lambda _=False: app.select(self.color, self))

    def set(self, color):
        self.color = color
        ink = "#000" if luminance(color) > .18 else "#fff"
        edge_color = to_hex(self.app.theme()[1])
        edge = (f"2px solid {edge_color}" if self is self.app.active_swatch
                else "1px solid rgba(128,128,128,90)")
        self.setText(to_hex(color))
        self.setStyleSheet(f"background:{to_hex(color)};color:{ink};border:{edge};"
                           "border-radius:5px;padding:0;font-size:11px")

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.app.apply(self.color)
        else:
            super().mousePressEvent(e)


class CheckBox(QCheckBox):
    """Настоящая галочка в скруглённом квадрате."""
    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        return QSize(220, 28)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ink = self.palette().windowText().color()
        box = QRectF(2, 4, 20, 20)
        p.setPen(QPen(ink, 2))
        p.setBrush(ink if self.isChecked() else Qt.NoBrush)
        p.drawRoundedRect(box, 6, 6)
        if self.isChecked():
            back = QColor("#000" if ink.lightness() > 128 else "#fff")
            p.setPen(QPen(back, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(QPolygonF([QPointF(7, 14), QPointF(11, 18),
                                      QPointF(18, 10)]))
        p.setPen(ink)
        p.drawText(QRectF(32, 0, self.width() - 32, 28), Qt.AlignVCenter,
                   self.text())


class Slider(QSlider):
    """Свой ползунок: бегунок целиком внутри виджета и не обрезается."""
    def __init__(self, maximum):
        super().__init__(Qt.Horizontal, maximum=maximum)
        self.stops = None
        self.setFixedHeight(28)
        self.setMinimumWidth(80)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if not self.isEnabled():
            p.setOpacity(.4)
        ink = self.palette().windowText().color()
        x = 12 + (self.width() - 24) * self.value() / max(1, self.maximum())
        height = 14 if self.stops else 6
        track = QRectF(5, 14 - height / 2, self.width() - 10, height)
        if self.stops:
            gradient = QLinearGradient(12, 0, self.width() - 12, 0)
            for i, color in enumerate(self.stops):
                gradient.setColorAt(i / (len(self.stops) - 1), QColor(*color))
            p.setBrush(gradient)
            p.drawRoundedRect(track, height / 2, height / 2)
        else:
            faded = QColor(ink)
            faded.setAlpha(50)
            p.setBrush(faded)
            p.drawRoundedRect(track, 3, 3)
            p.setBrush(ink)
            p.drawRoundedRect(QRectF(5, 11, x - 5, 6), 3, 3)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawEllipse(QPointF(x, 15), 11, 11)
        p.setBrush(QColor("#fff"))
        p.drawEllipse(QPointF(x, 14), 10, 10)
        if self.stops:
            index = round(self.value() / self.maximum() * (len(self.stops) - 1))
            p.setBrush(QColor(*self.stops[index]))
            p.drawEllipse(QPointF(x, 14), 6, 6)

    def mousePressEvent(self, e):
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        part = (e.position().x() - 12) / max(1, self.width() - 24)
        self.setValue(round(min(1, max(0, part)) * self.maximum()))


class Segmented(QWidget):
    """Замена выпадающему списку: все варианты видны сразу."""
    def __init__(self, names, slot, columns):
        super().__init__()
        self.group = QButtonGroup(self)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        for i, name in enumerate(names):
            b = QPushButton(name, checkable=True, checked=i == 0)
            b.setProperty("chip", True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            grid.addWidget(b, i // columns, i % columns)
        self.group.idClicked.connect(lambda _: slot())

    def currentIndex(self):
        return self.group.checkedId()
