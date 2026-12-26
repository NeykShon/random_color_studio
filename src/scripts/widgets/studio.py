"""Предпросмотр палитр и увеличенный пример интерфейса."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QProgressBar, QPushButton,
                               QRadioButton, QSlider, QSpinBox, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from scripts.color_math import luminance, to_hex
from scripts.settings import LANG
from scripts.widgets.controls import button


class PreviewDialog(QDialog):
    def __init__(self, parent, palette, action):
        super().__init__(parent.window())
        self.setWindowTitle(LANG["preview_title"])
        box = QVBoxLayout(self)
        grid = QGridLayout()
        for i, (name, color) in enumerate(palette):
            chip = QLabel(f"{name}\n{to_hex(color)}", alignment=Qt.AlignCenter)
            ink = "#000" if luminance(color) > .18 else "#fff"
            chip.setStyleSheet(f"background:{to_hex(color)};color:{ink};border-radius:5px")
            chip.setMinimumSize(108, 54)
            grid.addWidget(chip, i // 5, i % 5)
        box.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(button(LANG["btn_cancel"], self.reject))
        row.addWidget(button(action, self.accept, True))
        box.addLayout(row)


class Chart(QWidget):
    def __init__(self):
        super().__init__()
        self.color = QColor("gray")
        self.setMinimumHeight(110)

    def paintEvent(self, _):
        p = QPainter(self)
        step = self.width() / 12
        for i, value in enumerate((40, 65, 50, 80, 55, 90, 70, 95, 60, 75, 85, 100)):
            h = self.height() * value / 100
            p.fillRect(int(i * step + 4), int(self.height() - h), int(step - 8), int(h), self.color)


class Showcase(QDialog):
    """Большой макет приложения из настоящих элементов в цветах палитры."""
    def __init__(self, parent):
        super().__init__(parent)
        t = LANG["demo"]  # список подписей
        self.setWindowTitle(LANG["zoom_title"])
        self.resize(920, 640)
        root = QHBoxLayout(self)
        menu = QListWidget()
        menu.addItems(t[:5])
        menu.setCurrentRow(0)
        menu.setFixedWidth(160)
        root.addWidget(menu)
        page = QVBoxLayout()
        root.addLayout(page, 1)
        page.addWidget(QLabel(t[5], objectName="title"))
        page.addWidget(QLabel(t[6], objectName="muted"))
        row = QHBoxLayout()
        for name, value in zip(t[7:10], ("1 284", "76%", "$4 920")):
            card = QFrame(objectName="box")
            inner = QVBoxLayout(card)
            inner.addWidget(QLabel(name, objectName="muted"))
            inner.addWidget(QLabel(value, objectName="title"))
            row.addWidget(card)
        page.addLayout(row)
        self.chart = Chart()
        page.addWidget(self.chart)
        tabs = QTabWidget()
        page.addWidget(tabs, 1)
        table = QTableWidget(4, 3)
        table.setHorizontalHeaderLabels(t[10:13])
        for r in range(4):
            for c, value in enumerate((f"#{1040 + r}", t[13 + r % 2], f"${120 * (r + 1)}")):
                table.setItem(r, c, QTableWidgetItem(value))
        table.horizontalHeader().setStretchLastSection(True)
        tabs.addTab(table, t[15])
        form = QWidget()
        grid = QGridLayout(form)
        combo = QComboBox()
        combo.addItems(t[:3])
        slider = QSlider(Qt.Horizontal, value=60)
        bar = QProgressBar(value=60)
        slider.valueChanged.connect(bar.setValue)
        for i, w in enumerate((QLineEdit(placeholderText=t[16]), combo, QSpinBox(value=12),
                               QCheckBox(t[17], checked=True), QRadioButton(t[18], checked=True),
                               QRadioButton(t[19]), slider, bar)):
            grid.addWidget(w, i // 2, i % 2)
        tabs.addTab(form, t[20])
        page.addWidget(QLabel(t[21], objectName="alert"))
        row = QHBoxLayout()
        primary = QPushButton(t[22], objectName="primary")
        disabled = QPushButton(t[24], enabled=False)
        for w in (primary, QPushButton(t[23]), disabled):
            row.addWidget(w)
        row.addStretch()
        page.addLayout(row)

    def sync(self, colors):
        bg, panel, ink, muted, line, accent = map(to_hex, colors)
        on = "#000" if luminance(colors[5]) > .18 else "#fff"
        self.chart.color = QColor(accent)
        self.chart.update()
        self.setStyleSheet(f"""
            QDialog {{ background:{bg} }}
            QWidget {{ color:{ink}; font-size:13px }}
            QListWidget, QTabWidget::pane, QTableWidget, #box, QLineEdit, QComboBox, QSpinBox,
            QHeaderView::section {{ background:{panel}; border:1px solid {line}; border-radius:5px;
                padding:4px }}
            QLabel {{ background:{panel}; padding:2px 6px; border-radius:4px }}
            #title {{ font-size:22px; font-weight:bold }}
            #muted {{ color:{muted} }}
            #alert {{ border-left:4px solid {accent}; padding:8px }}
            QListWidget::item {{ padding:10px }}
            QListWidget::item:selected, #primary {{ background:{accent}; color:{on} }}
            QPushButton {{ background:{line}; border:0; border-radius:5px; padding:8px 18px }}
            QPushButton:disabled {{ color:{muted} }}
            QTabBar::tab {{ background:{panel}; padding:7px 16px }}
            QTabBar::tab:selected {{ border-bottom:2px solid {accent} }}
            QProgressBar {{ background:{line}; border-radius:5px; text-align:center }}
            QProgressBar::chunk {{ background:{accent}; border-radius:5px }}
            QCheckBox, QRadioButton {{ background:{panel}; padding:4px }}""")
