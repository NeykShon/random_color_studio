"""Кнопки с нарисованными клавишами и значками."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton, QStylePainter


def _ready(b, slot):
    b.setFocusPolicy(Qt.NoFocus)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda _=False: slot())


class KeyButton(QPushButton):
    """Подпись и рядом «клавиша» с горячей кнопкой."""
    def __init__(self, text, key, slot, primary=False):
        super().__init__(text)
        self.spread = False  # подпись слева, клавиша у правого края
        self.key = key
        self.setProperty("primary", primary)
        _ready(self, slot)

    def cap_font(self):
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        return font

    def cap_width(self):
        return max(18, QFontMetrics(self.cap_font()).horizontalAdvance(self.key) + 10)

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(hint.width() + self.cap_width() + 6, hint.height())

    def paintEvent(self, _):
        p = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""  # фон и рамку рисует стиль, подпись с клавишей рисуем сами
        p.drawControl(QStyle.CE_PushButton, option)
        p.setRenderHint(QPainter.Antialiasing)
        colors = getattr(self.window(), "qss_colors", None)
        if colors:  # палитра виджета может отставать от стиля, и подпись сливалась с фоном
            panel, fore = colors
            primary = self.property("primary")
            ink = QColor(*(panel if primary else fore))
            under = QColor(*(fore if primary else self.window().qss_track))
        else:
            under = self.palette().color(QPalette.Button)
            ink = self.palette().color(QPalette.ButtonText)
        text_w = self.fontMetrics().horizontalAdvance(self.text())
        cap_w = self.cap_width()
        x = max(4, (self.width() - text_w - 6 - cap_w) / 2)
        cap_x = x + text_w + 6
        if self.spread:
            x, cap_x = 10, self.width() - cap_w - 8
        p.setPen(ink)
        p.drawText(QRectF(x, 0, text_w + 2, self.height()), Qt.AlignVCenter, self.text())

        cap = QRectF(cap_x, (self.height() - 18) / 2, cap_w, 16)
        side, face, edge = QColor(ink), QColor(ink), QColor(ink)
        side.setAlpha(110)
        face.setAlpha(28)
        edge.setAlpha(150)
        p.setPen(Qt.NoPen)
        p.setBrush(side)
        p.drawRoundedRect(cap.translated(0, 2), 4, 4)  # боковина клавиши
        p.setBrush(under)  # лицевая сторона цвета самой кнопки, боковина видна только снизу
        p.drawRoundedRect(cap, 4, 4)
        p.setBrush(face)
        p.setPen(QPen(edge, 1))
        p.drawRoundedRect(cap, 4, 4)
        p.setPen(ink)
        p.setFont(self.cap_font())
        p.drawText(cap, Qt.AlignCenter, self.key)


class IconButton(QPushButton):
    """Значок «копировать» или «вставить», цвет берётся из темы."""
    def __init__(self, kind, tip, slot):
        super().__init__()
        self.kind = kind
        self.setFixedSize(34, 28)
        self.setToolTip(tip)
        _ready(self, slot)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ink = self.palette().color(QPalette.ButtonText)
        p.setPen(QPen(ink, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.translate(self.width() / 2 - 8, self.height() / 2 - 8)
        if self.kind == "copy":  # два листа
            back = QPainterPath(QPointF(3, 11))
            back.lineTo(2, 11)
            back.lineTo(2, 2)
            back.lineTo(11, 2)
            back.lineTo(11, 3)
            p.drawPath(back)
            p.drawRoundedRect(QRectF(5.5, 5.5, 9, 9), 2, 2)
        else:  # планшет с зажимом и стрелкой вниз
            p.drawRoundedRect(QRectF(3, 2.5, 10, 12.5), 2, 2)
            p.drawRoundedRect(QRectF(5.5, 1, 5, 3), 1, 1)
            p.drawLine(QPointF(8, 6.5), QPointF(8, 11.5))
            p.drawLine(QPointF(5.8, 9.5), QPointF(8, 11.7))
            p.drawLine(QPointF(10.2, 9.5), QPointF(8, 11.7))
