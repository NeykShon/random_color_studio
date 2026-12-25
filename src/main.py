import colorsys
import json
from datetime import date
import math
import random
import sys

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QCursor,
    QImage,
    QLinearGradient,
    QPainter,
    QPalette,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from scripts.color_math import (
    HARMONY_OFFSETS,
    RGB_HUE,
    RYB,
    contrast,
    from_hsv,
    from_oklch,
    interp,
    luminance,
    mix,
    random_color,
    rgb_of,
    to_hex,
    to_oklch,
)
from scripts.logger import log
from scripts.settings import CONFIG, LANG, PREFS, save_prefs
from scripts.widgets.canvases import ColorSticker, Mosaic, UIPreview, Wheel, WinterOverlay
from scripts.widgets.controls import CardFrame, CheckBox, Segmented, Slider, Swatch, button, card, header, help_button
from scripts.widgets.picker import ColorPicker
from scripts.widgets.dialogs import ImageDialog, ScreenPicker, SettingsDialog
from scripts.widgets.toolbox import Toolbox
from scripts.tools import NAMES, fix_contrast
from scripts.settings import DATA_DIR


def is_winter_holiday(today=None):
    today = today or date.today()
    return (today.month == 12 and today.day >= 20) or (today.month == 1 and today.day <= 10)


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.winter = self.picker = self.toolbox = None  # resizeEvent может прийти раньше, чем они созданы
        self.setWindowTitle(LANG["app_name"])
        self.resize(1280, 780)
        self.setMinimumSize(1040, 600)
        self.setFocusPolicy(Qt.StrongFocus)
        self.color = self.selected = random_color(128)
        self.active_swatch = None
        self.ui_overrides = {}
        self.harmony_overrides = {}
        self.harmony_anchor = None  # от какого цвета построены гармонии
        self.shade_overrides = {}
        self.ui_colors = None
        self.history = [self.color]
        self.locked, self.favorites = {}, []
        self.undo_stack, self.redo_stack, self.last_state = [], [], None
        self.screen_picker = None
        self.wave = None
        self._bg_cache = None
        self._bg_cache_key = None
        self._last_qss_theme = None

        self.anim = QVariantAnimation(
            self,
            duration=420,
            startValue=0.0,
            endValue=1.0,
            easingCurve=QEasingCurve.OutCubic,
        )
        self.anim.valueChanged.connect(self.wave_step)
        self.anim.finished.connect(self.wave_end)
        self.hold = QTimer(self, singleShot=True, interval=CONFIG["hold_ms"])
        self.hold.timeout.connect(self.show_mosaic)
        self.mosaic = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        self.left = card(self, 340)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget(objectName="page")
        self.build_left(QVBoxLayout(inner))
        scroll.setWidget(inner)
        QVBoxLayout(self.left).addWidget(scroll)
        layout.addWidget(self.left)

        middle = QVBoxLayout()
        middle.addStretch()
        self.big = ColorSticker()
        self.big.installEventFilter(self)
        self.status = QLabel(alignment=Qt.AlignCenter)
        middle.addWidget(self.big, alignment=Qt.AlignHCenter)
        middle.addWidget(self.status)
        middle.addStretch()

        self.picked_card = CardFrame(self)
        row = QHBoxLayout(self.picked_card)
        self.chosen = QLabel()
        self.chosen.setFixedSize(36, 36)
        self.chosen_code = QLineEdit(readOnly=True)
        self.chosen_code.setFocusPolicy(Qt.NoFocus)
        self.chosen_code.setFixedWidth(90)
        for widget in (
            self.chosen,
            self.chosen_code,
            button(LANG["btn_copy"], lambda: self.copy(to_hex(self.selected))),
            button(LANG["btn_apply"], lambda: self.apply(self.selected), True),
        ):
            row.addWidget(widget)
        middle.addWidget(self.picked_card, alignment=Qt.AlignHCenter)
        layout.addLayout(middle, 1)

        self.right = card(self, 430)
        self.build_right(QVBoxLayout(self.right))
        layout.addWidget(self.right)

        # Новогодний оверлей (активен с 20 декабря по 10 января)
        self.winter = None
        if PREFS["extras"] and is_winter_holiday():
            self.winter = WinterOverlay(self)
            self.winter.show()
            if not PREFS["animations"]:
                self.winter.timer.stop()
            self.winter.raise_()
            log.info("Активирована новогодняя пасхалка: снежинки и снеговик")

        self.picker = ColorPicker(self, LANG["picker_title"])
        self.toolbox = Toolbox(self)

        QApplication.instance().installEventFilter(self)
        self.load_state()
        self.refresh(force_qss=True)
        self.setFocus()
        self.setAcceptDrops(True)
        self.recorder = QTimer(self, interval=350)  # следит за изменениями для отмены
        self.recorder.timeout.connect(self.record)
        self.recorder.start()
        self.record()
        log.info(f"Приложение запущено. Стартовый цвет: {to_hex(self.color)}")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.picker:
            self.place_picker()
        if self.toolbox:
            self.place_tools()
        if self.winter:
            self.winter.setGeometry(self.rect())
            self.winter.raise_()

    def build_left(self, box):
        box.setContentsMargins(12, 12, 12, 12)
        box.setSpacing(8)
        self.hex = QLineEdit(objectName="hex", maxLength=7)
        self.hex.setFocusPolicy(Qt.ClickFocus)
        self.hex.returnPressed.connect(self.enter_hex)
        row = QHBoxLayout()
        row.addWidget(self.hex, 1)
        row.addWidget(help_button("help_left"))
        box.addLayout(row)
        self.rgb = QLabel(objectName="muted")
        box.addWidget(self.rgb)

        self.editing_target = QLabel(objectName="target_badge")
        self.editing_target.setWordWrap(True)
        box.addWidget(self.editing_target)

        row = QHBoxLayout()
        row.addWidget(button(LANG["btn_picker"], self.toggle_picker))
        row.addWidget(button(LANG["btn_image"], lambda: self.open_image()))
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(button(LANG["btn_tools"], self.open_tools))
        row.addWidget(button(LANG["btn_screen"], self.pick_screen))
        box.addLayout(row)

        self.new = button(LANG["btn_new_color"], lambda: None, True)
        self.new.pressed.connect(self.press_new)
        self.new.released.connect(self.release_new)
        box.addWidget(self.new)
        self.spread_label = QLabel()
        box.addWidget(self.spread_label)
        self.spread = Slider(255)
        self.spread.valueChanged.connect(
            lambda v: self.spread_label.setText(LANG["spread_label"].format(v=v))
        )
        self.spread.setValue(128)
        box.addWidget(self.spread)
        self.randomize = CheckBox(LANG["chk_random_spread"])
        self.randomize.setFocusPolicy(Qt.NoFocus)
        self.randomize.toggled.connect(lambda on: self.spread.setDisabled(on))
        box.addWidget(self.randomize)
        box.addSpacing(14)
        self.mode = Segmented(LANG["modes"], lambda: self.sync_editor(), 4)
        box.addWidget(self.mode)
        self.channels = []
        for _ in range(3):
            row = QHBoxLayout()
            name, bar, value = QLabel(), Slider(255), QDoubleSpinBox()
            name.setFixedWidth(14)
            value.setFixedWidth(58)
            value.setDecimals(0)
            value.setButtonSymbols(QAbstractSpinBox.NoButtons)
            value.setAlignment(Qt.AlignCenter)
            value.setFocusPolicy(Qt.ClickFocus)
            bar.factor = 1
            bar.valueChanged.connect(
                lambda v, b=bar, f=value: f.setValue(v / b.factor)
            )
            value.valueChanged.connect(
                lambda v, b=bar: b.setValue(round(v * b.factor))
            )
            value.valueChanged.connect(lambda _: self.edit())
            for widget in (name, bar, value):
                row.addWidget(widget)
            box.addLayout(row)
            self.channels.append((name, bar, value))
        self.code = QLineEdit(readOnly=True, alignment=Qt.AlignCenter)
        self.code.setFocusPolicy(Qt.NoFocus)
        self.code_copy = button(
            LANG["btn_copy"], lambda: self.copy(self.code.text())
        )
        row = QHBoxLayout()
        row.addWidget(self.code)
        row.addWidget(self.code_copy)
        box.addLayout(row)
        self.gamut = QLabel(objectName="muted", wordWrap=True)
        box.addWidget(self.gamut)
        box.addWidget(QLabel(LANG["history_label"]))
        grid = QGridLayout()
        grid.setSpacing(4)
        self.cells = [Swatch(self, 32) for _ in range(10)]
        for i, cell in enumerate(self.cells):
            cell.kind, cell.index = "history", i
            cell.font_px = 10  # пять кодов в ряд
            grid.addWidget(cell, i // 5, i % 5)
        box.addLayout(grid)
        box.addWidget(
            button(LANG["btn_add_history"], lambda: self.apply(self.color))
        )
        box.addStretch()
        row = QHBoxLayout()
        row.addWidget(button(LANG["btn_panel"], self.toggle_right))
        row.addWidget(button(LANG["btn_settings"], self.open_settings))
        row.addWidget(button(LANG["btn_about"], self.about))
        box.addLayout(row)

    def build_right(self, box):
        box.addLayout(header(LANG["panel_title"], "help_right", self.toggle_right))
        self.tabs = QTabWidget()
        self.tabs.setFocusPolicy(Qt.NoFocus)
        self.tabs.tabBar().setFocusPolicy(Qt.NoFocus)
        box.addWidget(self.tabs)

        def page(name):
            widget = QWidget(objectName="page")
            self.tabs.addTab(widget, name)
            return QVBoxLayout(widget)

        v = page(LANG["tab_harmonies"])
        self.harmony = Segmented(
            LANG["harmonies"], self.change_harmony, 4
        )
        self.wheel = Wheel()
        self.wheel.setMinimumHeight(220)
        v.addWidget(self.harmony)
        v.addWidget(self.wheel, 1)
        row = QHBoxLayout()
        self.chord = [Swatch(self, 52) for _ in range(5)]
        for i, s in enumerate(self.chord):
            s.kind, s.index = "harmony", i
            row.addWidget(s)
        v.addLayout(row)

        v = page(LANG["tab_shades"])
        grid = QGridLayout()
        v.addLayout(grid)
        v.addStretch()
        self.shades = []
        targets = list(
            zip(LANG["shades"], ((255, 255, 255), (0, 0, 0), (128, 128, 128)))
        )
        for i, (name, target) in enumerate(targets):
            grid.addWidget(QLabel(name, alignment=Qt.AlignCenter), 0, i)
            for j in range(10):
                s = Swatch(self, 32)
                s.kind, s.index = "shade", len(self.shades)
                grid.addWidget(s, j + 1, i)
                self.shades.append((s, target, j * 0.1))

        v = page(LANG["tab_ui"])
        self.ui = UIPreview()
        v.addWidget(self.ui, 1)
        grid = QGridLayout()
        self.roles = []
        for i, name in enumerate(LANG["ui_roles"]):
            label, s = QLabel(name), Swatch(self, 32)
            s.kind, s.index = "ui", i
            grid.addWidget(label, i // 3 * 2, i % 3)
            grid.addWidget(s, i // 3 * 2 + 1, i % 3)
            self.roles.append((s, label, name))
        v.addLayout(grid)
        v.addWidget(button(LANG["fix_ui"], self.fix_ui_contrast, True))
        v.addWidget(button(LANG["lock"], self.toggle_lock))

        self.tabs.currentChanged.connect(lambda _: self.sync_tools())

    def change_harmony(self):
        self.harmony_anchor = None
        self.sync_tools()

    def active_target_text(self):
        swatch = self.active_swatch
        if swatch is None:
            return LANG["edit_base"]
        number = swatch.index + 1
        if swatch.kind == "ui":
            return LANG["edit_ui"].format(name=LANG["ui_roles"][swatch.index])
        if swatch.kind == "harmony":
            name = LANG["harmonies"][self.harmony.currentIndex()]
            return LANG["edit_harmony"].format(name=name, n=number)
        if swatch.kind == "shade":
            column, step = divmod(swatch.index, 10)
            return LANG["edit_shade"].format(name=LANG["shades"][column], p=step * 10)
        return LANG["edit_history"].format(n=number)

    def update_target_indicator(self):
        self.editing_target.setText(self.active_target_text())
        self.big.setLifted(self.active_swatch is None)
        for item in self.findChildren(Swatch):
            item.sync_active_state()
        self.picker.sync()
        if self.toolbox:
            self.toolbox.sync()

    def generate(self, origin=None):
        if self.wave:
            return
        spread = (
            random.randint(0, 255)
            if self.randomize.isChecked()
            else self.spread.value()
        )
        if self.randomize.isChecked():
            self.spread.setValue(spread)
        new_col = random_color(spread)
        log.info(f"Сгенерирован цвет {to_hex(new_col)} (разброс: {spread})")
        if self.winter:
            self.winter.wave_hello()
        if self.active_swatch is not None:  # меняется только редактируемый цвет
            self.put_color(new_col)
            return
        self.start_wave(new_col, origin)

    def press_new(self):
        if PREFS["extras"]:
            self.hold.start()

    def release_new(self):
        if self.hold.isActive() or not PREFS["extras"]:
            self.hold.stop()
            if self.new.underMouse():
                self.generate(self.mapFromGlobal(QCursor.pos()))

    def start_wave(self, color, origin=None):
        if not PREFS["animations"]:
            self.apply(color)
            return
        self.wave = [self.color, color, origin or self.rect().center(), 0.0]
        self.anim.start()

    def wave_step(self, value):
        if not self.wave:
            return
        start_col, target_col, _, _ = self.wave
        self.wave[3] = value
        current = mix(start_col, target_col, value)
        self.set_base_color(current)
        self.refresh(editor=False, tools=True, force_qss=False)

    def wave_end(self):
        _, target_col, _, _ = self.wave
        self.wave = None
        self.apply(target_col)

    def set_base_color(self, color):
        self.color = self.selected = color
        self.active_swatch = None
        self.ui_overrides.clear()
        self.ui_overrides.update(self.locked)
        self.harmony_overrides.clear()
        self.harmony_anchor = None
        self.shade_overrides.clear()
        self.ui_colors = None

    def apply(self, color):
        # цвет из показанной гармонии не меняет саму гармонию и порядок в ней
        keep = self.tabs.currentIndex() == 0 and any(
            not s.isHidden() and tuple(s.color) == tuple(color) for s in self.chord)
        anchor = self.harmony_anchor or self.color
        overrides = dict(self.harmony_overrides)
        self.set_base_color(color)
        if keep:
            self.harmony_anchor = anchor
            self.harmony_overrides.update(overrides)
        self.history = [color] + [c for c in self.history if c != color][:9]
        log.info(f"Применён основной цвет: {to_hex(color)}")
        self.refresh(force_qss=True)

    def enter_hex(self):
        text = self.hex.text().strip().lstrip("#")
        if len(text) == 3:
            text = "".join(ch * 2 for ch in text)
        color = QColor("#" + text)
        if len(text) == 6 and color.isValid() and not self.wave:
            self.hex.clearFocus()
            if self.active_swatch is None:
                self.start_wave(rgb_of(color))
            else:
                self.set_active_color(rgb_of(color))
        else:
            self.toast(LANG["toast_invalid_hex"])

    def set_active_color(self, color):
        for (name, bar, spin), value in zip(
            self.channels, self._values_for_mode(color)
        ):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.edit()

    def _values_for_mode(self, color):
        mode, q = self.mode.currentIndex(), QColor(*color)
        if mode == 0:
            return color
        if mode == 3:
            L, C, H = to_oklch(color)
            return (L * 100, C, H)
        h, s, third = (q.getHsv() if mode == 1 else q.getHsl())[:3]
        return (max(h, 0), s / 255 * 100, third / 255 * 100)

    def edit(self):
        a, b, c = (spin.value() for _, _, spin in self.channels)
        mode = self.mode.currentIndex()
        clipped = False
        if mode == 0:
            color = (round(a), round(b), round(c))
        elif mode == 3:
            color, clipped = from_oklch(a / 100, b, c)
        else:
            make = QColor.fromHsvF if mode == 1 else QColor.fromHslF
            color = rgb_of(make(min(a / 360, 0.999), b / 100, c / 100))

        self.put_color(color, editor=False)
        self.gamut.setText(LANG["gamut_clipped"] if clipped else "")

    def put_color(self, color, editor=True):
        """Записывает цвет туда, что сейчас выбрано."""
        if self.wave:
            return
        if self.active_swatch is None:
            self.set_base_color(color)
            self.refresh(editor=editor, force_qss=False)
            return

        self.selected = color
        swatch = self.active_swatch
        swatch.set(color)
        if swatch.kind == "ui":
            self.ui_overrides[swatch.index] = color
            if swatch.index in self.locked:
                self.locked[swatch.index] = color
            self.ui_colors[swatch.index] = color
            self.ui.colors = list(self.ui_colors)
            self.ui.update()
            self.update_ui_labels()
        elif swatch.kind == "harmony":
            self.harmony_overrides[
                (self.harmony.currentIndex(), swatch.index)
            ] = color
            if swatch.index < len(self.wheel.points):
                angle, _ = self.wheel.points[swatch.index]
                self.wheel.points[swatch.index] = (angle, color)
                self.wheel.update()
        elif swatch.kind == "shade":
            self.shade_overrides[swatch.index] = color
        elif swatch.kind == "history" and swatch.index < len(self.history):
            self.history[swatch.index] = color

        self.refresh(editor=editor, tools=False, force_qss=False)

    def open_image(self, image=None):
        self.picker.hide()
        dialog = ImageDialog(self)
        dialog.show()
        if image is None:
            dialog.open_file()
        else:
            dialog.view.set_image(image)
        dialog.exec()
        dialog.deleteLater()

    # ---------- инструменты ----------
    def ui_palette(self):
        panel, ink, muted, track = self.theme()
        hue, s, v = colorsys.rgb_to_hsv(*(n / 255 for n in self.color))
        accent = from_hsv(hue * 360 + 180, max(s, 0.5), max(v, 0.6))
        defaults = (self.color, panel, ink, muted, track, accent)
        return [tuple(self.ui_overrides.get(i, c)) for i, c in enumerate(defaults)]

    def palette_list(self):
        return list(zip(NAMES, [tuple(self.color)] + self.ui_palette()))

    def toggle_lock(self):
        swatch = self.active_swatch
        if swatch is None or swatch.kind != "ui":
            return
        if self.locked.pop(swatch.index, None) is None:
            self.locked[swatch.index] = self.ui_overrides[swatch.index] = tuple(swatch.color)
        self.update_ui_labels()

    def open_tools(self):
        self.toolbox.setVisible(self.toolbox.isHidden())
        if self.toolbox.isVisible():
            self.place_tools()
            ui = self.ui_palette()
            self.toolbox.fg.setText(to_hex(ui[2]))
            self.toolbox.bg.setText(to_hex(ui[1]))
            self.toolbox.raise_()
            self.toolbox.sync()
        self.place_picker()
        self.picker.raise_()
        if self.winter:
            self.winter.raise_()

    def place_tools(self):
        area = self.left.geometry()
        self.toolbox.setFixedHeight(min(580, area.height()))
        self.toolbox.move(area.right() + 13, area.top())

    def fix_ui_contrast(self):
        """Подгоняет «Текст» и «Вторичный» под AA на «Поверхности»."""
        colors = self.ui_palette()
        passed = True
        for i in (2, 3):
            if i not in self.locked:
                self.ui_overrides[i] = colors[i] = fix_contrast(colors[i], colors[1])
            passed = passed and contrast(colors[i], colors[1]) >= 4.5
        if self.active_swatch is not None and self.active_swatch.kind == "ui":
            self.selected = colors[self.active_swatch.index]
        self.refresh()
        self.toast(LANG["ui_fixed" if passed else "ui_locked"])

    def load_favorite(self, item):
        colors = [tuple(c) for c in item["colors"]]
        self.set_base_color(colors[0])
        self.ui_overrides.update(enumerate(colors[1:]))
        self.refresh(force_qss=True)

    def pick_screen(self):
        self.picker.hide()
        self.hide()  # чтобы окно не попало в снимок

        def start():
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            self.screen_picker = ScreenPicker(self, screen)
            self.screen_picker.showFullScreen()
            self.screen_picker.activateWindow()

        QTimer.singleShot(250, start)

    def paste_image(self):
        image = QApplication.clipboard().image()
        if not image.isNull():
            self.open_image(image)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasImage():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            image = QImage(url.toLocalFile())
            if not image.isNull():
                QTimer.singleShot(0, lambda: self.open_image(image))
                return

    # ---------- сохранение и отмена ----------
    def state(self):
        return (self.color, tuple(self.history), dict(self.ui_overrides),
                dict(self.harmony_overrides), dict(self.shade_overrides), self.harmony_anchor)

    def record(self):
        if self.wave:
            return
        now = self.state()
        if now != self.last_state:
            if self.last_state is not None:
                self.undo_stack = self.undo_stack[-99:] + [self.last_state]
                self.redo_stack.clear()
                self.save_state()
            self.last_state = now

    def step_history(self, source, target):
        self.record()
        if not source:
            return
        target.append(self.last_state)
        color, history, ui, harmony, shades, anchor = self.last_state = source.pop()
        self.set_base_color(color)
        self.history = list(history)
        for current, saved in ((self.ui_overrides, ui), (self.harmony_overrides, harmony),
                               (self.shade_overrides, shades)):
            current.clear()
            current.update(saved)
        self.harmony_anchor = anchor
        self.refresh(force_qss=True)

    def save_state(self):
        data = {"color": self.color, "history": self.history, "ui": self.ui_overrides,
                "locked": self.locked, "favorites": self.favorites}
        try:
            (DATA_DIR / "state.json").write_text(json.dumps(data), encoding="utf-8")
        except OSError as exc:
            log.warning(f"Не удалось сохранить состояние: {exc}")

    def load_state(self):
        try:
            data = json.loads((DATA_DIR / "state.json").read_text(encoding="utf-8"))
            color = tuple(data["color"])
            history = [tuple(c) for c in data["history"]]
            ui = {int(k): tuple(v) for k, v in data["ui"].items()}
            locked = {int(k): tuple(v) for k, v in data["locked"].items()}
            favorites = list(data["favorites"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return  # первый запуск или повреждённый файл
        self.locked, self.favorites = locked, favorites
        self.set_base_color(color)
        self.history = history
        self.ui_overrides.update(ui)

    def closeEvent(self, e):
        self.record()
        self.save_state()
        super().closeEvent(e)

    def open_settings(self):
        dialog = SettingsDialog(self)
        if dialog.exec():
            save_prefs(dialog.values())
            QTimer.singleShot(0, self.rebuild)
        dialog.deleteLater()

    def rebuild(self):
        """Пересоздаёт окно, чтобы применить настройки, сохраняя цвета."""
        self.save_state()
        self.recorder.stop()
        window = Main()
        window.setGeometry(self.geometry())
        QApplication.instance().removeEventFilter(self)
        QApplication.instance().main_window = window
        window.show()
        if self.isMaximized():
            window.showMaximized()
        self.close()
        self.deleteLater()

    def toggle_picker(self):
        self.picker.setVisible(self.picker.isHidden())
        if self.picker.isVisible():
            self.picker.current = None
            self.place_picker()
            self.picker.raise_()
            self.picker.sync()
            if self.winter:
                self.winter.raise_()

    def place_picker(self):
        """Ставит палитру рядом с левой панелью."""
        area = self.left.geometry()
        # при открытых инструментах палитра встаёт на правую панель, чтобы видеть оба окна
        busy = self.toolbox is not None and not self.toolbox.isHidden()
        x = self.width() - self.picker.width() - 24 if busy else area.right() + 13
        self.picker.move(x, area.top())

    def copy(self, text):
        QApplication.clipboard().setText(text)
        self.toast(LANG["toast_copied"].format(text=text))

    def toast(self, text):
        self.status.setText(text)
        QTimer.singleShot(2000, lambda: self.status.setText(""))

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle(LANG["about_title"])
        box.setTextFormat(Qt.RichText)
        box.setText(
            LANG["about_body"].format(
                product_name=LANG["app_name"],
                version=CONFIG["version"],
                author=CONFIG["author"],
                github_url=CONFIG["GITHUB_URL"],
            )
        )
        box.exec()

    def toggle_right(self):
        self.right.setVisible(self.right.isHidden())
        if self.winter:
            self.winter.raise_()

    def escape(self):
        if self.mosaic and self.mosaic.isVisible():
            self.mosaic.hide()

    def show_mosaic(self):
        log.info("Активирована пасхалка: Мозаика")
        self.mosaic = Mosaic(self)
        self.mosaic.show()

    def theme(self):
        white, black = (255, 255, 255), (0, 0, 0)
        light = luminance(self.color) > 0.18
        panel = mix(self.color, white if light else black, 0.84 if light else 0.62)
        ink = mix(self.color, black if light else white, 0.84 if light else 0.93)
        return panel, ink, mix(panel, ink, 0.68), mix(panel, ink, 0.18)

    def _apply_fast_theme(self, panel_rgb, ink_rgb, muted_rgb, track_rgb, force_qss=False):
        self.left.setBgColor(panel_rgb)
        self.right.setBgColor(panel_rgb)
        self.picked_card.setBgColor(panel_rgb)
        self.picker.setBgColor(panel_rgb)
        if self.toolbox:
            self.toolbox.setBgColor(panel_rgb)

        pal = self.palette()
        ink_q = QColor(*ink_rgb)
        panel_q = QColor(*panel_rgb)
        track_q = QColor(*track_rgb)
        muted_q = QColor(*muted_rgb)

        pal.setColor(QPalette.Window, panel_q)
        pal.setColor(QPalette.WindowText, ink_q)
        pal.setColor(QPalette.Base, track_q)
        pal.setColor(QPalette.AlternateBase, panel_q)
        pal.setColor(QPalette.Text, ink_q)
        pal.setColor(QPalette.Button, track_q)
        pal.setColor(QPalette.ButtonText, ink_q)
        pal.setColor(QPalette.PlaceholderText, muted_q)
        self.setPalette(pal)

        for w in self.findChildren(QWidget):
            if not isinstance(w, Swatch):
                w.setPalette(pal)

        theme_key = (
            panel_rgb[0] // 8, panel_rgb[1] // 8, panel_rgb[2] // 8,
            ink_rgb[0] // 8, ink_rgb[1] // 8, ink_rgb[2] // 8,
        )
        if force_qss or theme_key != self._last_qss_theme:
            self._last_qss_theme = theme_key
            panel, ink, muted, track = map(to_hex, (panel_rgb, ink_rgb, muted_rgb, track_rgb))
            self.setStyleSheet(
                f"""
                QWidget {{ color:{ink}; font-size:13px }}
                QMessageBox {{ background:{panel}; border-radius:5px }}
                QDialog {{ background:{panel} }}
                #page, QScrollArea, QTabWidget::pane {{ background:transparent; border:0 }}
                #muted {{ color:{muted} }}
                #target_badge {{
                    background:{track};
                    color:{ink};
                    border-radius:5px;
                    padding:5px 8px;
                    font-size:12px;
                    font-weight:bold;
                }}
                #hex {{ font-size:28px; font-weight:bold }}
                QLineEdit, QDoubleSpinBox, QPushButton {{
                    background:{track}; border:0; border-radius:5px; padding:7px }}
                QPushButton:hover {{ border:1px solid {muted} }}
                QPushButton[primary="true"], QPushButton[chip="true"]:checked {{
                    background:{ink}; color:{panel}; font-weight:bold }}
                QPushButton[chip="true"] {{ font-size:12px }}
                QTabBar::tab {{ padding:8px 18px; border-radius:5px; margin-right:4px }}
                QTabBar::tab:selected {{ background:{track} }}
                QScrollBar:vertical {{ width:6px; background:transparent }}
                QScrollBar::handle:vertical {{ background:{track}; border-radius:3px }}
                QScrollBar::add-line, QScrollBar::sub-line {{ height:0 }}"""
            )

    def refresh(self, editor=True, tools=True, force_qss=False):
        panel_rgb, ink_rgb, muted_rgb, track_rgb = self.theme()
        self._apply_fast_theme(panel_rgb, ink_rgb, muted_rgb, track_rgb, force_qss=force_qss)

        if not self.hex.hasFocus():
            self.hex.setText(to_hex(self.selected))
        self.rgb.setText("RGB {}, {}, {}".format(*self.selected))
        self.big.setColor(self.color)
        tone = "#000" if luminance(self.color) > 0.18 else "#fff"
        self.status.setStyleSheet(f"font-size:14px;color:{tone}")
        for i, cell in enumerate(self.cells):
            cell.setVisible(i < len(self.history))
            if i < len(self.history):
                cell.set(self.history[i])
        if editor:
            self.sync_editor()
        else:
            self.sync_code()
            self.sync_oklch()
        if tools:
            self.sync_tools()
        self.update_target_indicator()
        self.show_selected()
        if self.winter:
            self.winter.raise_()
        self.update()

    def sync_editor(self):
        mode, q = self.mode.currentIndex(), QColor(*self.selected)
        factors, decimals = (1, 1, 1), (0, 0, 0)
        if mode == 0:
            names, values, tops = "RGB", self.selected, (255,) * 3
        elif mode == 3:
            L, C, H = to_oklch(self.selected)
            names, values, tops = "LCH", (L * 100, C, H), (100, 0.37, 360)
            factors, decimals = (10, 1000, 1), (1, 3, 0)
        else:
            get = q.getHsvF if mode == 1 else q.getHslF
            h, s, v = get()[:3]
            names, tops = ("HSB", "HSL")[mode - 1], (360, 100, 100)
            values = (round(max(h, 0) * 360), round(s * 100), round(v * 100))
        for (name, bar, spin), n, value, top, f, d in zip(
            self.channels, names, values, tops, factors, decimals
        ):
            name.setText(n)
            bar.factor, bar.stops = f, None
            for widget in (bar, spin):
                widget.blockSignals(True)
            spin.setDecimals(d)
            spin.setMaximum(top)
            spin.setValue(value)
            bar.setMaximum(round(top * f))
            bar.setValue(round(value * f))
            for widget in (bar, spin):
                widget.blockSignals(False)
            bar.update()
        self.code.setVisible(True)
        self.code_copy.setVisible(True)
        self.gamut.setVisible(mode == 3)
        self.gamut.setText("")
        self.sync_code()
        self.sync_oklch()

    def sync_code(self):
        mode = self.mode.currentIndex()
        q = QColor(*self.selected)
        if mode == 0:
            value = "rgb({}, {}, {})".format(*self.selected)
        elif mode == 1:
            h, s, v, _ = q.getHsv()
            value = f"hsb({max(h, 0)}, {s / 255 * 100:.1f}%, {v / 255 * 100:.1f}%)"
        elif mode == 2:
            h, s, light, _ = q.getHsl()
            value = f"hsl({max(h, 0)}, {s / 255 * 100:.1f}%, {light / 255 * 100:.1f}%)"
        else:
            L, C, H = to_oklch(self.selected)
            value = "oklch({:.1f}% {:.3f} {:.0f})".format(L * 100, C, H)
        self.code.setText(value)

    def sync_oklch(self):
        """Градиенты ползунков и код oklch(...)."""
        if self.mode.currentIndex() != 3:
            return
        current = [spin.value() for _, _, spin in self.channels]
        current[0] /= 100
        self.code.setText(
            "oklch({:.1f}% {:.3f} {:.0f})".format(
                current[0] * 100, current[1], current[2]
            )
        )
        for i, ((_, bar, _), top) in enumerate(zip(self.channels, (1, 0.37, 360))):
            stops = []
            for n in range(25):
                probe = list(current)
                probe[i] = top * n / 24
                stops.append(from_oklch(*probe)[0])
            bar.stops = stops
            bar.update()

    def update_ui_labels(self):
        panel = self.ui_colors[1]
        for (swatch, label, name), color in zip(self.roles, self.ui_colors):
            swatch.set(color)
            mark = "🔒 " if swatch.index in self.locked else ""
            label.setText(f"{mark}{name}  {contrast(color, panel):.1f}:1")

    def sync_tools(self):
        """Обновляет открытую вкладку, сохраняя пользовательские цвета элементов."""
        tab = self.tabs.currentIndex()
        source = self.harmony_anchor if tab == 0 and self.harmony_anchor else self.color
        hue, s, v = colorsys.rgb_to_hsv(*(n / 255 for n in source))
        if tab == 0:
            base = interp(hue * 360, RGB_HUE, RYB)
            offsets = HARMONY_OFFSETS[self.harmony.currentIndex()]
            if offsets:
                colors = [
                    source
                    if o == 0
                    else from_hsv(interp((base + o) % 360, RYB, RGB_HUE), s, v)
                    for o in offsets
                ]
                self.wheel.points = [
                    ((base + o) % 360, c) for o, c in zip(offsets, colors)
                ]
            else:
                colors = [mix(source, (0, 0, 0), t) for t in (0.5, 0.25, 0)]
                colors += [mix(source, (255, 255, 255), t) for t in (0.3, 0.6)]
                self.wheel.points = [(base, source)]
            for i, swatch in enumerate(self.chord):
                swatch.setVisible(i < len(colors))
                if i < len(colors):
                    color = self.harmony_overrides.get(
                        (self.harmony.currentIndex(), i), colors[i]
                    )
                    swatch.set(color)
                    if i < len(self.wheel.points):
                        self.wheel.points[i] = (self.wheel.points[i][0], color)
            self.wheel.update()
        elif tab == 1:
            for i, (swatch, target, t) in enumerate(self.shades):
                swatch.set(self.shade_overrides.get(i, mix(self.color, target, t)))
        else:
            panel, ink, muted, track = self.theme()
            accent = from_hsv(hue * 360 + 180, max(s, 0.5), max(v, 0.6))
            defaults = [self.color, panel, ink, muted, track, accent]
            if self.ui_colors is None:
                self.ui_colors = list(defaults)
            else:
                for i, color in enumerate(defaults):
                    if i not in self.ui_overrides:
                        self.ui_colors[i] = color
            for i, color in self.ui_overrides.items():
                self.ui_colors[i] = color
            self.ui.colors = list(self.ui_colors)
            self.ui.update()
            self.update_ui_labels()

    def _get_bg_pixmap(self):
        key = (self.width(), self.height(), self.color)
        if self._bg_cache is not None and self._bg_cache_key == key:
            return self._bg_cache

        pix = QPixmap(self.size())
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        base = QColor(*self.color)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor(*mix(self.color, (255, 255, 255), 0.42)))
        gradient.setColorAt(0.26, QColor(*mix(self.color, (255, 255, 255), 0.14)))
        gradient.setColorAt(0.55, base)
        gradient.setColorAt(0.80, QColor(*mix(self.color, (0, 0, 0), 0.30)))
        gradient.setColorAt(1.0, QColor(*mix(self.color, (0, 0, 0), 0.46)))
        p.fillRect(pix.rect(), gradient)

        for x, y, radius, target, strength in (
            (0.16, 0.18, 0.72, (255, 255, 255), 0.36),
            (0.84, 0.80, 0.82, (0, 0, 0), 0.38),
            (0.76, 0.14, 0.56, (255, 255, 255), 0.22),
        ):
            glow = QRadialGradient(
                self.width() * x,
                self.height() * y,
                max(self.width(), self.height()) * radius,
            )
            tint = QColor(*mix(self.color, target, strength))
            edge = QColor(tint)
            edge.setAlpha(0)
            glow.setColorAt(0, tint)
            glow.setColorAt(1, edge)
            p.fillRect(pix.rect(), glow)

        p.end()
        self._bg_cache = pix
        self._bg_cache_key = key
        return pix

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._get_bg_pixmap())

        if self.wave:
            p.setRenderHint(QPainter.Antialiasing)
            _, color, origin, t = self.wave
            radius = math.hypot(self.width(), self.height()) * t
            p.setPen(Qt.NoPen)
            wave_color = QColor(*color)
            wave_color.setAlpha(int(170 * (1.0 - t * 0.55)))
            p.setBrush(wave_color)
            p.drawEllipse(QPointF(origin), radius, radius)

    def mousePressEvent(self, e):
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QDoubleSpinBox)):
            focus.clearFocus()
            self.setFocus()
        super().mousePressEvent(e)

    def select(self, color, swatch=None):
        self.selected = color
        self.active_swatch = swatch
        self.sync_editor()
        for item in self.findChildren(Swatch):
            item.set(item.color)
        self.update_target_indicator()
        self.show_selected()

    def show_selected(self):
        self.chosen.setStyleSheet(
            f"background:{to_hex(self.selected)};border:1px solid gray;border-radius:5px"
        )
        self.chosen_code.setText(to_hex(self.selected))

    def eventFilter(self, obj, e):
        """Клавиши ловим на уровне приложения: фокус кнопок им не мешает."""
        if obj is self.big and e.type() == QEvent.MouseButtonPress:
            self.select(self.color)
            return True
        if e.type() != QEvent.KeyPress or QApplication.activeModalWidget():
            return False
        key, native = e.key(), e.nativeVirtualKey()
        focus = QApplication.focusWidget()
        if key == Qt.Key_Escape:
            if focus:
                focus.clearFocus()
            self.setFocus()
            self.picker.hide()
            self.toolbox.hide()
            self.escape()
        elif isinstance(focus, (QLineEdit, QDoubleSpinBox)):
            return False
        elif key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if not e.isAutoRepeat():
                self.generate()
        elif key == Qt.Key_C or native == 67:
            self.copy(to_hex(self.color))
        elif key == Qt.Key_S or native == 83:
            self.apply(self.color)
        elif e.modifiers() & Qt.ControlModifier and (key == Qt.Key_Z or native == 90):
            self.step_history(self.undo_stack, self.redo_stack)
        elif e.modifiers() & Qt.ControlModifier and (key == Qt.Key_Y or native == 89):
            self.step_history(self.redo_stack, self.undo_stack)
        elif e.modifiers() & Qt.ControlModifier and (key == Qt.Key_V or native == 86):
            self.paste_image()
        elif key == Qt.Key_T or native == 84:
            self.open_tools()
        elif key == Qt.Key_E or native == 69:
            self.pick_screen()
        elif key == Qt.Key_I or native == 73:
            self.open_image()
        elif key == Qt.Key_P or native == 80:
            self.toggle_picker()
        elif key == Qt.Key_D or native == 68:
            self.toggle_right()
        else:
            return False
        return True


def main():
    try:
        app = QApplication(sys.argv)
        app.setStyle("Fusion")
        window = Main()
        window.show()
        sys.exit(app.exec())
    except Exception as exc:
        log.exception(f"Критическая ошибка при работе приложения: {exc}")
        raise


if __name__ == "__main__":
    main()
