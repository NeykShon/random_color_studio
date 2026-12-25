"""Окно инструментов: контраст, зрение, экспорт, избранное, Minecraft."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QTabWidget, QVBoxLayout, QWidget)

from scripts import tools
from scripts.color_math import contrast, luminance, rgb_of, to_hex
from scripts.settings import LANG
from scripts.widgets.controls import CardFrame, button, header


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


class Toolbox(CardFrame):
    """Панель инструментов поверх рабочей зоны: не мешает менять цвета."""
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        box = QVBoxLayout(self)
        box.addLayout(header(LANG["tools_title"], "help_tools", app.open_tools))
        self.tabs = QTabWidget()
        box.addWidget(self.tabs)
        self.build_contrast()
        self.build_vision()
        self.build_files()
        self.setFixedWidth(420)
        self.hide()

    def sync(self):
        """Обновляет то, что зависит от палитры программы."""
        if self.isHidden():
            return
        for matrix, chips in self.vision:
            for widget, (_, color) in zip(chips, self.app.palette_list()):
                seen = tools.simulate(color, matrix)
                widget.setStyleSheet(f"QPushButton {{ background:{to_hex(seen)} }}")
                widget.setToolTip(to_hex(seen))

    def take_selected(self, field):
        field.setText(to_hex(tuple(self.app.selected)))

    def page(self, key):
        widget = QWidget(objectName="page")
        self.tabs.addTab(widget, LANG[key])
        return QVBoxLayout(widget)

    # ---------- контраст ----------
    def build_contrast(self):
        box = self.page("tab_contrast")
        ui = self.app.ui_palette()
        self.fg, self.bg = QLineEdit(to_hex(ui[2])), QLineEdit(to_hex(ui[1]))
        for key, field in (("contrast_text", self.fg), ("contrast_back", self.bg)):
            box.addWidget(QLabel(LANG[key]))
            row = QHBoxLayout()
            row.addWidget(field)
            row.addWidget(button(LANG["from_selected"],
                                 lambda f=field: self.take_selected(f)))
            box.addLayout(row)
            field.textChanged.connect(lambda _: self.check())
        self.sample = QLabel(LANG["contrast_sample"], alignment=Qt.AlignCenter)
        self.sample.setMinimumHeight(90)
        self.result = QLabel(alignment=Qt.AlignCenter)
        box.addWidget(self.sample)
        box.addWidget(self.result)
        box.addWidget(button(LANG["contrast_fix"], self.fix, True))
        box.addWidget(button(LANG["contrast_apply"], self.apply_fg))
        box.addStretch()
        self.check()

    def pair(self):
        a, b = QColor(self.fg.text()), QColor(self.bg.text())
        return (rgb_of(a), rgb_of(b)) if a.isValid() and b.isValid() else None

    def check(self):
        pair = self.pair()
        if not pair:
            return
        ratio = contrast(*pair)
        self.sample.setStyleSheet(f"color:{to_hex(pair[0])};background:{to_hex(pair[1])};"
                                  "font-size:20px;border-radius:5px")
        marks = "   ".join(f"{name} {'✓' if ratio >= need else '✗'}"
                           for name, need in (("AA", 4.5), ("AAA", 7)))
        self.result.setText(f"{ratio:.2f}:1    {marks}")

    def fix(self):
        if self.pair():
            self.fg.setText(to_hex(tools.fix_contrast(*self.pair())))

    def apply_fg(self):
        if self.pair():
            self.app.put_color(self.pair()[0])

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
        box.addStretch()

    # ---------- экспорт и избранное ----------
    def build_files(self):
        box = self.page("tab_files")
        box.addWidget(button(LANG["export"], self.export, True))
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
        path, chosen = QFileDialog.getSaveFileName(
            self, LANG["export"], "palette.css",
            "CSS (*.css);;JSON (*.json);;GIMP (*.gpl);;PNG (*.png)")
        if not path:
            return
        try:
            tools.export(path, self.app.palette_list())
            self.status.setText(LANG["exported"])
        except OSError:
            self.status.setText(LANG["export_error"])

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
