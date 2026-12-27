from PySide6.QtCore import QPoint, QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QPainterPath, QPen, QColor, QLinearGradient, QPainter, QPolygonF, QPalette
from PySide6.QtWidgets import (
    QLineEdit,
    QAbstractSpinBox,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QWidget,
)

from scripts.color_math import luminance, to_hex
from scripts.settings import LANG, PREFS
from scripts.widgets.appear import set_visible


class HexLineEdit(QLineEdit):
    """Поле HEX: знак # рисуется отдельно и не входит в редактируемый текст."""
    pasteRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMaxLength(6)
        # Знак решётки рисуется отдельно, поэтому редактируемая часть всегда
        # начинается после него и не может удалить/дублировать префикс.
        self.setTextMargins(27, 0, 4, 0)

    def setText(self, text):
        # Программные значения часто приходят из to_hex() уже с #.
        # Храним в QLineEdit только шесть символов самого кода.
        value = str(text or "").strip().replace("#", "").replace(" ", "")
        super().setText(value[:6])

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.PlaceholderText))
        painter.setFont(self.font())
        painter.drawText(6, 0, 19, self.height(), Qt.AlignVCenter | Qt.AlignLeft, "#")
        missing = 6 - len(self.text())
        if missing > 0:  # тире на местах недостающих символов, сразу за набранными
            metrics = self.fontMetrics()
            typed = metrics.horizontalAdvance(self.text()[:self.cursorPosition()])
            x = self.cursorRect().center().x() - typed + metrics.horizontalAdvance(self.text())
            color = QColor("#D83A4E") if self.property("hexInvalid") else QColor(
                self.palette().color(QPalette.ColorRole.Text))
            color.setAlpha(230 if self.property("hexInvalid") else 80)
            painter.setPen(color)
            painter.drawText(QRectF(x, 0, self.width(), self.height()),
                             Qt.AlignVCenter | Qt.AlignLeft, "-" * missing)
        painter.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_V and event.modifiers() & Qt.ControlModifier:
            self.pasteRequested.emit()
            return
        if event.text() == "#":
            return
        if self.cursorPosition() == 0 and not self.hasSelectedText():
            if event.key() in (Qt.Key_Backspace, Qt.Key_Left):
                return
        super().keyPressEvent(event)


def button(text, slot, primary=False):
    b = QPushButton(text)
    b.setFocusPolicy(Qt.NoFocus)
    b.setCursor(Qt.PointingHandCursor)
    b.setProperty("primary", primary)
    b.clicked.connect(lambda _=False: slot())
    return b


def small_button(text, slot):
    b = button(text, slot)
    b.setFixedSize(28, 26)
    b.setStyleSheet("QPushButton { padding:0; font-weight:bold }")
    return b


def help_button(key):
    """Кнопка «?»: показывает справку с текстом LANG[key]."""
    b = small_button("?", lambda: QMessageBox.information(b.window(), LANG["help_title"], LANG[key]))
    b.setToolTip(LANG["help_title"])
    return b


def header(title, help_key, on_close):
    """Шапка закрываемой панели: название, справка и крестик."""
    row = QHBoxLayout()
    row.addWidget(QLabel(title), 1)
    row.addWidget(help_button(help_key))
    row.addWidget(small_button("✕", on_close))
    return row


class CardFrame(QFrame):
    """Панель с быстрой перерисовкой фона через QPainter без CSS-каскада."""
    def __init__(self, parent=None):
        super().__init__(parent, objectName="card")
        self._bg = QColor("#FFFFFF")

    def setVisible(self, visible):
        set_visible(self, visible, lambda v: QFrame.setVisible(self, v))

    def setBgColor(self, color):
        c = QColor(*color)
        if self._bg != c:
            self._bg = c
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(self._bg)
        p.drawRoundedRect(rect, 5, 5)
        # Здесь рисуется только поверхность панели. Тень находится снаружи
        # и создаётся QGraphicsDropShadowEffect в card(), не внутри рамки.
        p.end()


def card(parent, width):
    frame = CardFrame(parent)
    frame.setFixedWidth(width)
    return frame


class Swatch(QPushButton):
    """ЛКМ выбирает цвет, ПКМ сразу делает основным."""
    def __init__(self, app, height=40):
        super().__init__()
        self.app, self.color = app, (0, 0, 0)
        self._hover = False
        self._lift = 0.0
        self._anim = QVariantAnimation(
            self,
            duration=160,
            easingCurve=QEasingCurve.OutCubic,
        )
        self._anim.valueChanged.connect(self._on_anim)
        self.setMinimumSize(20, height + 4)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.kind, self.index = None, None
        self.font_px = 11
        self.clicked.connect(lambda _=False: app.select(self.color, self))

    def _on_anim(self, val):
        self._lift = float(val)
        self.update()

    def sync_active_state(self):
        target = 1.0 if self is self.app.active_swatch else 0.0
        if self._anim.endValue() != target:
            self._anim.stop()
            if not PREFS["animations"]:
                self._on_anim(target)
                self._anim.setEndValue(target)
                return
            self._anim.setStartValue(self._lift)
            self._anim.setEndValue(target)
            self._anim.start()

    def set(self, color):
        self.color = color
        self.setText(to_hex(color))
        self.sync_active_state()
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        t = self._lift
        lift_y = 3.5 * t
        rect = QRectF(1.0, 4.0 - lift_y, self.width() - 2.0, self.height() - 5.0)

        if t > 0.01:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, int(65 * t)))
            p.drawRoundedRect(rect.translated(0, 2.5 * t + 1.0), 5, 5)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(*self.color))
        p.drawRoundedRect(rect, 5, 5)

        if t > 0.01:
            clip_path = QPainterPath()
            clip_path.addRoundedRect(rect, 5, 5)
            p.save()
            p.setClipPath(clip_path)

            gloss = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gloss.setColorAt(0.0, QColor(255, 255, 255, int(115 * t)))
            gloss.setColorAt(0.45, QColor(255, 255, 255, int(35 * t)))
            gloss.setColorAt(0.55, QColor(255, 255, 255, 0))
            gloss.setColorAt(1.0, QColor(255, 255, 255, int(20 * t)))
            p.setBrush(gloss)
            p.drawRect(rect)

            p.setPen(QPen(QColor(255, 255, 255, int(170 * t)), 1.2))
            p.drawLine(
                QPointF(rect.left() + 4, rect.top() + 0.8),
                QPointF(rect.right() - 4, rect.top() + 0.8),
            )
            p.restore()

        if t > 0.5:
            edge_color = QColor(*self.app.theme()[1])
            p.setPen(QPen(edge_color, 1.8))
        elif self._hover:
            edge_color = QColor(*self.app.theme()[1])
            edge_color.setAlpha(150)
            p.setPen(QPen(edge_color, 1.3))
        else:
            p.setPen(QPen(QColor(128, 128, 128, 90), 1.0))

        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, 5, 5)

        ink = QColor("#000" if luminance(self.color) > .18 else "#fff")
        p.setPen(ink)
        font = p.font()
        font.setPixelSize(self.font_px)
        font.setBold(t > 0.5)
        p.setFont(font)
        p.drawText(rect, Qt.AlignCenter, self.text())

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.app.create_palette(self.color)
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
