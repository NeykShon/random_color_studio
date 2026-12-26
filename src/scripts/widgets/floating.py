"""Плавающее меню: перетаскивание за шапку, сворачивание, место вне правой панели."""
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QVBoxLayout, QWidget

from scripts.widgets.controls import CardFrame, header, small_button

HEADER = 48   # высота свёрнутого меню
GAP = 12
RIGHT = 430   # ширина закреплённой правой панели


class FloatingPanel(CardFrame):
    def __init__(self, app, title, help_key, toggle, width, height):
        super().__init__(app)
        self.app, self.full_w, self.full_h = app, width, height
        self.collapsed, self.user_pos, self._grab = False, None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 12)
        row = header(title, help_key, toggle)
        self.title_label = row.itemAt(0).widget()
        self.title_label.installEventFilter(self)
        self.title_label.setCursor(Qt.SizeAllCursor)
        self.fold = small_button("–", self.toggle_fold)
        row.insertWidget(row.count() - 1, self.fold)
        outer.addLayout(row)
        self.body = QWidget(objectName="page")
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.body, 1)
        shadow = QGraphicsDropShadowEffect(blurRadius=26, xOffset=0, yOffset=4)
        shadow.setColor(QColor(0, 0, 0, 115))
        self.setGraphicsEffect(shadow)
        self.setCursor(Qt.ArrowCursor)
        self.hide()

    def free_area(self):
        """Свободная колонка между левой и правой закреплёнными панелями."""
        left = self.app.left.geometry().right() + 1 + GAP
        if self.app.right is not None and not self.app.right.isHidden():
            right = self.app.right.geometry().left() - GAP
        else:
            right = self.app.width() - 24
        return QRect(left, 24, max(1, right - left), max(1, self.app.height() - 48))

    def fit(self, height=None):
        width = min(self.full_w, self.free_area().width())
        full = min(self.full_h, height or self.free_area().height())  # не растягиваем
        self.setFixedSize(width, HEADER if self.collapsed else full)

    def toggle_fold(self, state=None):
        self.collapsed = not self.collapsed if state is None else state
        self.body.setVisible(not self.collapsed)
        self.fold.setText("□" if self.collapsed else "–")
        self.fit()
        self.keep_reachable()

    def keep_reachable(self, pos=None):
        """Удерживает меню внутри свободной области между боковыми панелями."""
        pos = pos or self.pos()
        area = self.free_area()
        max_x = area.right() - self.width() + 1
        x = min(max(pos.x(), area.left()), max(area.left(), max_x))
        y = min(max(pos.y(), area.top()), max(area.bottom() - HEADER + 1, area.top()))
        self.move(x, y)

    def open_at(self, other):
        """Ищет свободное место; если его нет, сворачивает соседнее меню."""
        self.fit()
        if self.user_pos is not None:
            self.keep_reachable(self.user_pos)
            return
        area = self.free_area()
        busy = other.geometry() if not other.isHidden() else QRect()
        spots = [QPoint(area.x(), area.y()),
                 QPoint(area.x() + area.width() - self.width(), area.y()),
                 QPoint(area.x(), busy.bottom() + GAP)]
        for spot in spots:
            rect = QRect(spot, self.size())
            if area.contains(rect) and not rect.intersects(busy):
                self.move(spot)
                return
        other.toggle_fold(True)
        other.move(area.topLeft())
        self.fit(area.height() - HEADER - GAP)
        self.move(area.x(), area.y() + HEADER + GAP)

    def reset_to_default(self):
        """Возвращает панель в первую свободную ячейку общей раскладки меню."""
        self.show()
        self.user_pos = None
        self.toggle_fold(False)
        area = self.free_area()
        self.fit()

        others = [m for m in (self.app.picker, self.app.toolbox)
                  if m is not self and m is not None and not m.isHidden()]

        # Сначала верхний левый угол, затем место справа от уже открытой панели,
        # затем место под ней. Координаты строятся от фактических размеров обеих
        # панелей, поэтому повторный сброс не заставляет меню прыгать между ячейками.
        candidates = [area.topLeft()]
        for other in others:
            candidates.extend([
                QPoint(other.geometry().right() + 1 + GAP, other.geometry().top()),
                QPoint(other.geometry().left(), other.geometry().bottom() + 1 + GAP),
                QPoint(other.geometry().right() + 1 + GAP, area.top()),
                QPoint(area.left(), other.geometry().bottom() + 1 + GAP),
            ])

        # Убираем дубликаты, сохраняя порядок приоритета.
        seen = set()
        for point in candidates:
            key = (point.x(), point.y())
            if key in seen:
                continue
            seen.add(key)
            rect = QRect(point, self.size())
            if not area.contains(rect):
                continue
            if any(rect.intersects(m.geometry()) for m in others):
                continue
            self.move(point)
            self.raise_()
            return

        # Если рядом свободного места физически нет, ставим в начало области,
        # не меняя позиции другого меню и оставляя возможность ручного перемещения.
        self.move(area.topLeft())
        self.raise_()

    def summon(self):
        """Возвращает меню в центр свободной зоны и разворачивает."""
        self.show()
        self.user_pos = None
        self.toggle_fold(False)
        area = self.free_area()
        target = area.center() - QPoint(self.width() // 2, self.height() // 2)
        self.keep_reachable(target)
        self.raise_()

    def eventFilter(self, obj, e):
        if obj is self.title_label:
            if e.type() == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
                self.raise_()
                # Храним точное смещение от левого верхнего угла панели до курсора.
                self._grab = e.globalPosition().toPoint() - self.mapToGlobal(QPoint(0, 0))
                return False
            if e.type() == QEvent.MouseMove and self._grab is not None and e.buttons() & Qt.LeftButton:
                target = e.globalPosition().toPoint() - self._grab
                self.keep_reachable(self.parentWidget().mapFromGlobal(target))
                self.user_pos = self.pos()
                return True
            if e.type() == QEvent.MouseButtonRelease:
                self._grab = None
        return super().eventFilter(obj, e)

    def mousePressEvent(self, e):
        self.raise_()
        if e.button() == Qt.LeftButton and e.position().y() < HEADER:
            self._grab = e.globalPosition().toPoint() - self.mapToGlobal(QPoint(0, 0))

    def mouseMoveEvent(self, e):
        if self._grab is not None and e.buttons() & Qt.LeftButton:
            target = e.globalPosition().toPoint() - self._grab
            self.keep_reachable(self.parentWidget().mapFromGlobal(target))
            self.user_pos = self.pos()

    def mouseReleaseEvent(self, e):
        self._grab = None
