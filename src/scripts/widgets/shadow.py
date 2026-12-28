"""Дешёвая тень панели: один раз нарисованная картинка под виджетом.

QGraphicsDropShadowEffect заново размывал всю панель на каждом кадре снега и перелива.
"""
from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

PAD, DROP, LAYERS = 8, 3, 4


class Shadow(QWidget):
    def __init__(self, target):
        super().__init__(target.parentWidget())
        self.target, self._cache = target, None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        target.installEventFilter(self)
        target.shadow = self
        self.follow()

    def follow(self):
        self.setGeometry(self.target.geometry().adjusted(-PAD, -PAD + DROP, PAD, PAD + DROP))
        self.stackUnder(self.target)
        self.setVisible(not self.target.isHidden())

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide, QEvent.ZOrderChange):
            self.follow()
        return False

    def paintEvent(self, _):
        if self._cache is None or self._cache.deviceIndependentSize().toSize() != self.size():
            ratio = self.devicePixelRatioF()
            self._cache = QPixmap(self.size() * ratio)
            self._cache.setDevicePixelRatio(ratio)
            self._cache.fill(Qt.transparent)
            p = QPainter(self._cache)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 9))
            inner = QRectF(self.rect()).adjusted(PAD, PAD, -PAD, -PAD)
            for i in range(LAYERS):
                grow = PAD * (i + 1) / LAYERS
                p.drawRoundedRect(inner.adjusted(-grow, -grow, grow, grow), 5 + grow, 5 + grow)
            p.end()
        QPainter(self).drawPixmap(0, 0, self._cache)
