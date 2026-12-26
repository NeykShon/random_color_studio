"""Предпросмотр палитры перед экспортом и импортом."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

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
