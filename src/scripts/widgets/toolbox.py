"""Окно инструментов: зрение, экспорт, избранное, Minecraft."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QTabWidget, QVBoxLayout, QWidget)

from scripts import tools
from scripts.color_math import luminance, to_hex
from scripts.settings import LANG
from scripts.widgets.controls import Segmented, button
from scripts.widgets.floating import FloatingPanel


def chip(color, text="", slot=None):
    b = button(text, slot or (lambda: None))
    ink = "#000" if luminance(color) > .18 else "#fff"
    b.setStyleSheet(f"QPushButton {{ background:{to_hex(color)}; color:{ink} }}")
    return b


def clear(layout):
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget:
            widget.hide()
            widget.deleteLater()


class Toolbox(FloatingPanel):
    """Панель инструментов поверх рабочей зоны: не мешает менять цвета."""
    def __init__(self, app):
        super().__init__(app, LANG["tools_title"], "help_tools", app.open_tools, 420, 500)
        self.tabs = QTabWidget()
        self.content.addWidget(self.tabs)
        self.build_vision()
        self.build_files()

    def sync(self):
        """Обновляет то, что зависит от палитры программы."""
        if self.isHidden():
            return
        for matrix, chips in self.vision:
            for widget, (_, color) in zip(chips, self.app.palette_list()):
                seen = tools.simulate(color, matrix)
                widget.setStyleSheet(f"QPushButton {{ background:{to_hex(seen)} }}")
                widget.setToolTip(to_hex(seen))

    def page(self, key):
        widget = QWidget(objectName="page")
        self.tabs.addTab(widget, LANG[key])
        return QVBoxLayout(widget)

    # ---------- дальтонизм ----------
    def build_vision(self):
        box = self.page("tab_vision")
        self.vision = []
        for name, matrix in tools.VISION.items():
            box.addWidget(QLabel(LANG["vision_" + name]))
            row = QHBoxLayout()
            chips = [button("", lambda: None) for _ in tools.NAMES]
            for widget in chips:
                widget.setMinimumHeight(36)
                row.addWidget(widget)
            box.addLayout(row)
            self.vision.append((matrix, chips))
        box.addWidget(button(LANG["export_vision"], self.export_vision, True))
        box.addStretch()

    def export_vision(self):
        palette = [(f"{name}_{role}", tools.simulate(color, matrix))
                   for name, matrix in tools.VISION.items()
                   for role, color in self.app.palette_list()]
        self.app.export_flow(palette, self)

    # ---------- экспорт и избранное ----------
    def build_files(self):
        box = self.page("tab_files")
        self.kind = Segmented(LANG["kinds"], lambda: None, 4)
        box.addWidget(self.kind)
        row = QHBoxLayout()
        row.addWidget(button(LANG["export"], self.export, True))
        row.addWidget(button(LANG["import"], self.app.import_flow))
        box.addLayout(row)
        self.status = QLabel()
        box.addWidget(self.status)
        row = QHBoxLayout()
        self.name = QLineEdit(placeholderText=LANG["fav_name"])
        row.addWidget(self.name)
        row.addWidget(button(LANG["fav_save"], self.add_favorite))
        box.addLayout(row)
        self.favorites = QGridLayout()
        box.addLayout(self.favorites)
        box.addStretch()
        self.list_favorites()

    def export(self):
        kind = ("ui", "harmony", "shade", "history")[self.kind.currentIndex()]
        self.app.export_flow(self.app.palette_of(kind), self)

    def add_favorite(self):
        name = self.name.text().strip() or to_hex(self.app.color)
        colors = [list(c) for _, c in self.app.palette_list()]
        self.app.favorites.append({"name": name, "colors": colors})
        self.app.save_state()
        self.list_favorites()

    def list_favorites(self):
        clear(self.favorites)
        for i, item in enumerate(self.app.favorites[-8:]):
            color = tuple(item["colors"][0])
            self.favorites.addWidget(
                chip(color, item["name"], lambda item=item: self.app.load_favorite(item)), i, 0)
            self.favorites.addWidget(
                button("✕", lambda item=item: self.remove_favorite(item)), i, 1)
        self.favorites.setColumnStretch(0, 1)

    def remove_favorite(self, item):
        self.app.favorites.remove(item)
        self.app.save_state()
        self.list_favorites()
