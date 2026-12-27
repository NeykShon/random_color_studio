"""Меню со всей историей цветов."""
from PySide6.QtWidgets import QGridLayout

from scripts.settings import LANG
from scripts.widgets.controls import Swatch
from scripts.widgets.floating import FloatingPanel


class HistoryPanel(FloatingPanel):
    def __init__(self, app):
        super().__init__(app, LANG["history_label"], "help_history", app.toggle_history, 360, 300)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.cells = [Swatch(app, 32) for _ in range(30)]
        for i, cell in enumerate(self.cells):
            cell.kind, cell.index = "history", i
            cell.font_px = 10
            grid.addWidget(cell, i // 5, i % 5)
        self.content.addLayout(grid)
        self.content.addStretch()
