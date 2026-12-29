import colorsys
import copy
import json
from datetime import date
import math
import random
import sys
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QPen,
    QPainterPath,
    QColor,
    QCursor,
    QImage,
    QLinearGradient,
    QPainter,
    QPalette,
    QPixmap,
    QRadialGradient,
    QRegion,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QAbstractButton,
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
from scripts.widgets.controls import CardFrame, CheckBox, HexLineEdit, Segmented, Slider, Swatch, button, card, header, help_button
from scripts.widgets.picker import ColorPicker
from scripts.widgets.dialogs import ImageDialog, ScreenPicker, SettingsDialog
from scripts.widgets.toolbox import Toolbox
from scripts.tools import NAMES, export, fix_contrast, load
from scripts.widgets.studio import PreviewDialog
from scripts.widgets.shadow import Shadow
from scripts.widgets.appear import DialogFader
from scripts.widgets.effects import Bubbles
from scripts.widgets.toast import Toast
from PySide6.QtCore import QRect
from scripts.widgets.keys import IconButton, KeyButton
from scripts.settings import FIRST_RUN
from scripts.widgets.dialogs import LanguageDialog
from scripts.widgets.fader import Fader
from scripts.widgets.history import HistoryPanel
from scripts.settings import bg_animated
from scripts.settings import DATA_DIR


def is_winter_holiday(today=None):
    today = today or date.today()
    return (today.month == 12 and today.day >= 20) or (today.month == 1 and today.day <= 10)


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.winter = self.picker = self.toolbox = self.history_menu = None  # resizeEvent может прийти раньше, чем они созданы
        self.setWindowTitle(LANG["app_name"])
        self.resize(1280, 780)
        self.setMinimumSize(1160, 600)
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
        self.seed = self.color  # из него строятся палитры
        self.bg_color, self.custom, self.custom_start = None, [], []
        self.undo_stack, self.redo_stack, self.last_state = [], [], None
        self.screen_picker = None
        self.wave = None
        self._bg_cache = None
        self._bg_cache_key = None
        self._flow_image = self._flow_base = self._flow_base_key = None
        self.flow_time = 0.0
        self._last_qss_theme = None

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
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # без полосы, колесо работает
        scroll.setWidget(inner)
        column = QVBoxLayout(self.left)
        column.addWidget(scroll)
        self.bottom_row.setContentsMargins(12, 0, 12, 12)  # нижние кнопки на тех же отступах
        column.addLayout(self.bottom_row)  # всегда на виду, не прокручивается
        layout.addWidget(self.left)

        middle = QVBoxLayout()
        middle.addStretch()
        self.big = ColorSticker()
        self.big.installEventFilter(self)
        self.status = QLabel(alignment=Qt.AlignCenter)
        self.spot = QWidget()  # место стикера в центре; сам стикер свободно летает над окном
        self.spot.setFixedSize(332, 332)
        self.spot.setAttribute(Qt.WA_TransparentForMouseEvents)  # клики идут стикеру под ним
        middle.addWidget(self.spot, alignment=Qt.AlignHCenter)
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
            button(LANG["btn_apply"], lambda: self.create_palette(self.selected), True),
        ):
            row.addWidget(widget)
        self.bar_spot = QWidget()
        self.bar_spot.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.bar_spot.setFixedSize(self.picked_card.sizeHint())
        middle.addWidget(self.bar_spot, alignment=Qt.AlignHCenter)
        layout.addLayout(middle, 1)

        self.right = card(self, 430)
        self.dock, self._dock_goal = 0.0, 0.0  # 0: в центре, 1: отложен в угол
        self.dock_anim = QVariantAnimation(self, duration=300, easingCurve=QEasingCurve.InOutCubic)
        self.dock_anim.valueChanged.connect(self.set_dock)
        self.dock_anim.finished.connect(self.dock_finished)
        self.big.setParent(self)
        self.big.lower()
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
        self.history_menu = HistoryPanel(self)
        self.fader = Fader(self)
        for panel in (self.left, self.right, self.picked_card, self.picker, self.toolbox,
                      self.history_menu):
            Shadow(panel)
        self.spot.installEventFilter(self)
        self.bar_spot.installEventFilter(self)
        self.toaster = Toast(self)

        # Контекстные действия на кнопках меню обрабатываются через ПКМ;
        # обычный ЛКМ остаётся стандартным одиночным нажатием QPushButton.
        QApplication.instance().installEventFilter(self)
        self.bg_swatch = Swatch(self, 1)  # невидимый образец: фон под стикером
        self.bg_swatch.hide()
        self.bg_swatch.kind, self.bg_swatch.index = "bg", 0
        self.flow = QTimer(self, interval=16)
        self.flow.setTimerType(Qt.PreciseTimer)
        self.flow.timeout.connect(self.update_background)
        self.flow_opacity = 0.0
        self.flow_anim = QVariantAnimation(self, duration=850, easingCurve=QEasingCurve.OutCubic)
        self.flow_anim.valueChanged.connect(self._set_flow_opacity)
        # Отдельная анимация самого фона: градиентная картинка перерисовывается
        # по промежуточному цвету, а не мгновенно подменяется новым pixmap.
        self._display_bg_color = tuple(self.bg_color or self.color)
        self.bg_color_anim = QVariantAnimation(self, duration=320, easingCurve=QEasingCurve.InOutCubic)
        self.bg_color_anim.valueChanged.connect(self._set_bg_surface_color)
        self.edit_timer = QTimer(self, singleShot=True, interval=16)  # не чаще раза за кадр
        self.edit_timer.timeout.connect(self.apply_edit)
        self.edit_done = QTimer(self, singleShot=True, interval=150)  # доводит стиль после паузы
        self.edit_done.timeout.connect(lambda: self.refresh(editor=False, tools=False))
        self.live_edit, self._qss_time = False, 0.0
        self.flow_paused = self.flow_waiting = False  # пауза перелива для сравнения цветов
        self.flow_resume = QTimer(self, singleShot=True, interval=2000)
        self.flow_resume.timeout.connect(self.resume_flow)
        self._last_press = 0.0
        self.settle = QTimer(self, singleShot=True, interval=260)  # после серии нажатий
        self.settle.timeout.connect(lambda: self.fader.run(lambda: self.refresh(force_qss=True)))
        for b in self.left.findChildren(KeyButton):
            b.spread = b.key in ("P", "T", "I", "E")
        self.sticker_from, self.sticker_t, self.bar_from = None, 1.0, None
        self.sticker_anim = QVariantAnimation(self, duration=260, startValue=0.0, endValue=1.0,
                                              easingCurve=QEasingCurve.InOutCubic)
        self.sticker_anim.valueChanged.connect(self.slide_sticker)
        self.load_state()
        self._display_bg_color = tuple(self.bg_color or self.color)
        # При включении закрепления фиксируем текущий видимый цвет фона.
        # Подключаем после load_state, чтобы восстановление настроек не считалось действием пользователя.
        self.bg_lock.toggled.connect(self.toggle_bg_lock)
        self.refresh(force_qss=True)
        self.setFocus()
        self.setAcceptDrops(True)
        self.recorder = QTimer(self, interval=350)  # следит за изменениями для отмены
        self.recorder.timeout.connect(self.record)
        self.recorder.start()
        self.record()
        log.info(f"Приложение запущено. Стартовый цвет: {to_hex(self.color)}")

    def resizeEvent(self, e):
        if getattr(self, "fader", None):
            self.fader.finish()
        super().resizeEvent(e)
        if self.toolbox:
            self.place_menus()
        if self.winter:
            self.winter.setGeometry(self.rect())
            self.winter.raise_()

    def build_left(self, box):
        box.setContentsMargins(12, 12, 12, 0)  # сверху столько же, сколько по бокам
        box.setSpacing(4)
        self.hex = HexLineEdit()
        self.hex.setObjectName("hex")
        self.hex.setFocusPolicy(Qt.ClickFocus)
        self.hex.returnPressed.connect(self.enter_hex)
        self.hex.textChanged.connect(self.update_hex_counter)
        self.hex.pasteRequested.connect(self.paste_hex)
        # Не сжимаем HEX-поле дополнительными элементами: строка ввода
        # сохраняет исходную ширину, а счётчик и вставка вынесены ниже.
        row = QHBoxLayout()
        row.addWidget(self.hex, 1)
        row.addWidget(help_button("help_left"))
        box.addLayout(row)
        hex_tools = QHBoxLayout()
        self.copy_hex_button = IconButton("copy", LANG["tip_copy_hex"],
                                          lambda: self.copy(to_hex(self.selected)))
        self.paste_hex_button = IconButton("paste", LANG["btn_paste"], self.paste_hex)
        hex_tools.addWidget(self.copy_hex_button)
        hex_tools.addWidget(self.paste_hex_button)
        hex_tools.addStretch(1)
        box.addLayout(hex_tools)
        self.hex_blink_timer = QTimer(self, interval=170)
        self.hex_blink_timer.timeout.connect(self._blink_hex_error)
        self._hex_blinks = 0
        self._hex_invalid_text = None
        self.rgb = QLabel(objectName="muted")
        box.addWidget(self.rgb)
        box.addSpacing(8)  # отделяет блок HEX от остального

        self.editing_target = QLabel(objectName="target_badge")
        self.editing_target.setWordWrap(True)
        box.addWidget(self.editing_target)

        row = QHBoxLayout()
        self.picker_button = KeyButton(LANG["btn_picker"], "P", self.toggle_picker)
        row.addWidget(self.picker_button)
        row.addWidget(KeyButton(LANG["btn_image"], "I", lambda: self.open_image()))
        box.addLayout(row)
        row = QHBoxLayout()
        self.tools_button = KeyButton(LANG["btn_tools"], "T", self.open_tools)
        row.addWidget(self.tools_button)
        row.addWidget(KeyButton(LANG["btn_screen"], "E", self.pick_screen))
        box.addLayout(row)

        row = QHBoxLayout()
        self.bg_lock = CheckBox(LANG["lock_bg"])
        self.bg_lock.setFocusPolicy(Qt.NoFocus)
        self.bg_lock.setFixedWidth(220)
        row.addWidget(self.bg_lock)
        row.addStretch()
        box.addLayout(row)

        self.new = KeyButton(LANG["btn_new_color"], "Space", lambda: None, True)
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
        box.addSpacing(4)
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
        self.cells = [Swatch(self, 27) for _ in range(10)]
        for i, cell in enumerate(self.cells):
            cell.kind, cell.index = "history", i
            cell.font_px = 10  # пять кодов в ряд
            grid.addWidget(cell, i // 5, i % 5)
        box.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(KeyButton(LANG["btn_add_history"], "S", self.save_to_history))
        self.history_button = button("", self.toggle_history)
        row.addWidget(self.history_button)
        box.addLayout(row)
        box.addStretch()
        row = self.bottom_row = QHBoxLayout()
        row.addWidget(KeyButton(LANG["btn_panel"], "D", self.toggle_right))
        row.addWidget(button(LANG["btn_settings"], self.open_settings))
        row.addWidget(button(LANG["btn_about"], self.about))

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
        self.wheel.grabbed.connect(self.grab_wheel)
        self.wheel.dragged.connect(self.drag_wheel)
        self.custom_row = QWidget()
        row = QHBoxLayout(self.custom_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button(LANG["add_hue"], self.add_hue))
        row.addWidget(button(LANG["remove_hue"], self.remove_hue))
        policy = self.custom_row.sizePolicy()
        policy.setRetainSizeWhenHidden(True)  # место занято всегда: колесо не прыгает
        self.custom_row.setSizePolicy(policy)
        self.custom_row.hide()
        self.wheel.setMinimumHeight(220)
        v.addWidget(self.harmony)
        v.addWidget(self.wheel, 1)
        v.addWidget(self.custom_row)
        row = QHBoxLayout()
        self.chord = [Swatch(self, 52) for _ in range(8)]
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
        v.addSpacing(16)
        v.addWidget(button(LANG["fix_ui"], self.fix_ui_contrast, True))
        v.addWidget(button(LANG["fix_ui_aaa"], lambda: self.fix_ui_contrast(7.0), True))
        v.addWidget(button(LANG["lock"], self.toggle_lock))

        self.tabs.currentChanged.connect(lambda _: self.sync_tools())
        row = QHBoxLayout()
        row.setContentsMargins(9, 0, 9, 9)
        row.addWidget(button(LANG["reset_tab"], self.reset_tab))
        box.addLayout(row)

    def change_harmony(self):
        if self.harmony.currentIndex() == 7:
            self.start_custom()
        self.sync_tools()

    def active_target_text(self):
        swatch = self.active_swatch
        if swatch is None:
            return LANG["edit_base"]
        number = swatch.index + 1
        if swatch.kind == "bg":
            return LANG["edit_bg"]
        if swatch.kind == "ui":
            return LANG["edit_ui"].format(name=LANG["ui_roles"][swatch.index])
        if swatch.kind == "harmony":
            name = LANG["harmonies"][self.harmony.currentIndex()]
            return LANG["edit_harmony"].format(name=name, n=number)
        if swatch.kind == "shade":
            column, step = divmod(swatch.index, 10)
            return LANG["edit_shade"].format(name=LANG["shades"][column], p=step * 10)
        return LANG["edit_history"].format(n=number)

    def pause_flow(self):
        """Перелив гаснет, чтобы цвет фона было удобно сравнить."""
        self.flow_paused = True
        self.flow_resume.stop()
        if QApplication.mouseButtons() & Qt.LeftButton:
            self.flow_waiting = True  # тянут ползунок: таймер запустится по отпусканию
        else:
            self.flow_resume.start()

    def cancel_pause(self):
        self.flow_paused = self.flow_waiting = False
        self.flow_resume.stop()

    def resume_flow(self):
        self.flow_paused = False
        if bg_animated() and (PREFS["animate_bg"] or self.editing_bg()):
            self._fade_bg_flow(1.0, 1050)

    def snap_background(self):
        """Ставит цвет фона сразу. Перелив при этом идёт дальше в новых оттенках."""
        target = tuple(self.bg_color or self.color)
        self.bg_color_anim.stop()
        if target != tuple(self._display_bg_color):
            self._display_bg_color, self._bg_cache, self._bg_cache_key = target, None, None
            self.update_background()

    def update_target_indicator(self):
        """Плавно показывает перелив только пока фон выбран для редактирования."""
        flowing = self.active_swatch is not None and self.active_swatch.kind == "bg"
        if not bg_animated():
            self.flow.stop()
            self.flow_anim.stop()
            self.flow_opacity = 0.0
        elif flowing or PREFS["animate_bg"]:
            if not self.editing_bg():
                self.cancel_pause()
            # уже идущий переход не перезапускается
            self._fade_bg_flow(0.0, 260) if self.flow_paused else self._fade_bg_flow(1.0, 850)
        else:
            self.cancel_pause()
            self._fade_bg_flow(0.0, 260)

        self.update()
        self.editing_target.setText(self.active_target_text())
        self.sync_sticker()
        for item in self.findChildren(Swatch):
            item.sync_active_state()
        self.picker.sync()
        if self.toolbox:
            self.toolbox.sync()

    def _fade_bg_flow(self, target, duration):
        if target > 0 or self.flow_opacity > 0.001:
            self.flow.start()
        if (bg_animated() and self.flow_anim.state() == QVariantAnimation.Running
                and self.flow_anim.endValue() == float(target)):
            return  # повторное обновление не перезапускает плавный переход
        self.flow_anim.stop()
        if not bg_animated():
            self.flow_opacity = float(target)
            if target <= 0:
                self.flow.stop()
            self.update()
            return
        self.flow_anim.setDuration(duration)
        self.flow_anim.setStartValue(self.flow_opacity)
        self.flow_anim.setEndValue(float(target))
        self.flow_anim.start()

    def _set_flow_opacity(self, value):
        self.flow_opacity = float(value)
        if self.flow_opacity <= 0.001:
            self.flow_opacity = 0.0
            if self.flow_anim.endValue() <= 0:  # гасим таймер только в конце затухания
                self.flow.stop()
        self.update_background()

    def _set_bg_surface_color(self, color):
        self._display_bg_color = (color.red(), color.green(), color.blue())
        self._bg_cache = None
        self._bg_cache_key = None
        self.update_background()  # панели перекрашиваются сами

    def animate_bg_surface(self, target):
        """Анимирует именно цвет основы фонового изображения."""
        target = tuple(target)
        if not bg_animated():
            self.bg_color_anim.stop()
            self._display_bg_color = target
            self._bg_cache = None
            self._bg_cache_key = None
            self.update()
            return
        anim = self.bg_color_anim
        if anim.state() == QVariantAnimation.Running and anim.endValue() == QColor(*target):
            return
        anim.stop()
        start = tuple(self._display_bg_color)
        if start == target:
            return
        self.bg_color_anim.setDuration(320)
        self.bg_color_anim.setStartValue(QColor(*start))
        self.bg_color_anim.setEndValue(QColor(*target))
        self.bg_color_anim.start()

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
            self.fader.run(lambda: self.put_color(new_col, smooth=True))
            return
        now = time.monotonic()
        rapid, self._last_press = now - self._last_press < 0.45, now
        if rapid and PREFS["animations"]:
            self.quick_color(new_col)
        else:
            self.settle.stop()
            self.start_wave(new_col, origin)

    def quick_color(self, color):
        """Дешёвое обновление при частых нажатиях: только стикер, HEX и история."""
        self.fader.finish()
        self.set_base_color(color)
        self.history = [color] + [c for c in self.history if c != color][:29]
        self.big.setColor(color)
        self.hex.setText(to_hex(color))
        self.rgb.setText("RGB {}, {}, {}".format(*color))
        self.settle.start()

    def press_new(self):
        if PREFS["extras"]:
            self.hold.start()

    def release_new(self):
        if self.hold.isActive() or not PREFS["extras"]:
            self.hold.stop()
            if self.new.underMouse():
                self.generate(self.mapFromGlobal(QCursor.pos()))

    def start_wave(self, color, origin=None):
        self.fader.run(lambda: self.apply(color))

    def set_base_color(self, color):
        """Меняет только основной цвет: палитры пересоздаются отдельной кнопкой."""
        self.color = self.selected = color
        self.active_swatch = None
        if not self.bg_lock.isChecked():
            self.bg_color = None
        self.ui_colors = None

    def toggle_bg_lock(self, checked):
        """Закрепляет текущий видимый фон или возвращает фону связь с основным цветом."""
        if checked:
            # Если фон уже редактировался, сохраняем его; иначе фиксируем основной цвет.
            self.bg_color = tuple(self.bg_color or self.color)
        else:
            self.bg_color = None
        self._bg_cache = None
        self._bg_cache_key = None
        self.animate_bg_surface(self.bg_color or self.color)
        self.update()

    def apply(self, color):
        self.set_base_color(color)
        # Финал большой волны (или мгновенное применение при отключённых
        # анимациях) фиксирует точный итоговый цвет поверхности.
        self._display_bg_color = tuple(self.bg_color or self.color)
        self._bg_cache = None
        self._bg_cache_key = None
        self.history = [color] + [c for c in self.history if c != color][:29]
        self.refresh(force_qss=True)

    def update_hex_counter(self, text=None):
        """Правка текста снимает признак ошибки."""
        if self._hex_invalid_text is not None and self.hex.text() != self._hex_invalid_text:
            self.hex_blink_timer.stop()
            self._hex_invalid_text = None
            self.set_hex_red(False)
        if self.hex.text().lower() == "bubble":
            QTimer.singleShot(0, self.launch_bubbles)

    def launch_bubbles(self):
        """Секретное слово: пузыри, а в поле возвращается текущий цвет."""
        if self.hex.text().lower() != "bubble":
            return
        self.hex_blink_timer.stop()
        self._hex_invalid_text = None
        self.set_hex_red(False)
        self.hex.clearFocus()
        self.setFocus()
        self.refresh()
        if PREFS["extras"] and PREFS["animations"]:
            Bubbles(self)
            if self.winter:
                self.winter.raise_()

    @staticmethod
    def normalize_hex_text(text):
        text = text.strip().replace("#", "").replace(" ", "")
        if not text or len(text) > 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
            return None
        if len(text) == 1:
            text = text * 6
        elif len(text) == 2:
            text = text * 3
        elif len(text) == 3:
            text = "".join(ch * 2 for ch in text)
        else:
            text = text.ljust(6, "0")
        return text.upper()

    def paste_hex(self):
        raw = QApplication.clipboard().text()
        # Решётка в буфере не является частью значения: её рисует само поле.
        cleaned = raw.strip().replace("#", "").replace(" ", "")
        if not cleaned or len(cleaned) > 6 or any(ch not in "0123456789abcdefABCDEF" for ch in cleaned):
            self.hex.setText(cleaned[:6])
            self.hex.setFocus()  # введённое остаётся, его можно поправить
            self.show_invalid_hex()
            return
        self.hex.setText(cleaned.upper())
        self.hex.setFocus()
        self.hex.setCursorPosition(len(cleaned))
        self.enter_hex()

    def set_hex_red(self, red):
        self.hex.setProperty("hexInvalid", red)
        self.hex.style().unpolish(self.hex)
        self.hex.style().polish(self.hex)
        self.hex.update()

    def show_invalid_hex(self):
        """Текст мерцает красным и остаётся в поле."""
        self._hex_invalid_text = self.hex.text()
        self._hex_blinks = 0
        self.set_hex_red(True)
        self.hex_blink_timer.start()

    def _blink_hex_error(self):
        self._hex_blinks += 1
        self.set_hex_red(self._hex_blinks % 2 == 0)
        if self._hex_blinks >= 7:  # заканчиваем обычным цветом
            self.hex_blink_timer.stop()

    def enter_hex(self):
        text = self.normalize_hex_text(self.hex.text())
        if text is None or self.wave:
            if text is None:
                self.show_invalid_hex()
            return
        color = QColor("#" + text)
        if not color.isValid():
            self.show_invalid_hex()
            return
        self.hex_blink_timer.stop()
        self._hex_invalid_text = None
        self.hex_blink_timer.stop()
        self.set_hex_red(False)
        self.hex.clearFocus()
        # Применяем RGB напрямую к выбранному объекту: не прогоняем HEX через
        # округление каналов редактора RGB/HSV/LCH.
        self.put_color(rgb_of(color))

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
        """Движения ползунка копятся и применяются раз за кадр."""
        if not self.edit_timer.isActive():
            self.edit_timer.start()

    def apply_edit(self):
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

        self.live_edit = True
        self.put_color(color, editor=False)
        self.live_edit = False
        self.gamut.setText(LANG["gamut_clipped"] if clipped else "")

    def put_color(self, color, editor=True, smooth=False):
        """Записывает цвет туда, что сейчас выбрано."""
        if self.wave:
            return
        color = tuple(color)
        if self.active_swatch is None:
            self.set_base_color(color)
            self.snap_background()
            # палитры строятся от закреплённого цвета, их пересчитывать незачем
            self.refresh(editor=editor, tools=False, force_qss=False)
            return

        swatch = self.active_swatch
        if swatch.kind == "history":
            self.selected = tuple(swatch.color)
            self.toast(LANG["history_readonly"], "lock")
            self.refresh()
            return
        self.selected = color
        if swatch.kind == "bg":
            self.bg_color = color
            self.pause_flow()
            if smooth:
                self.animate_bg_surface(color)
            else:
                self.snap_background()
        elif swatch.kind == "harmony":
            # Редактирование любого цвета обычной гармонии переводит её в
            # Custom. Сохраняем всю текущую группу и переносим точку именно
            # в тон нового цвета, независимо от способа редактирования.
            if self.harmony.currentIndex() != 7:
                self.start_custom()
                self.harmony.group.button(7).setChecked(True)
            if swatch.index < len(self.custom):
                self.custom[swatch.index] = color
                points = [(self.hue_angle(c), tuple(c)) for c in self.custom]
                self.wheel.points = points
                self.wheel.update()
                self.sync_tools()
        swatch.set(color)
        if swatch.kind == "ui":
            self.ui_overrides[swatch.index] = color
            if swatch.index in self.locked:
                self.locked[swatch.index] = color
            self.ui_colors[swatch.index] = color
            self.ui.colors = list(self.ui_colors)
            self.ui.update()
            self.update_ui_labels()
        elif swatch.kind == "shade":
            self.shade_overrides[swatch.index] = color

        self.refresh(editor=editor, tools=False, force_qss=False)

    def open_image(self, image=None):
        self.picker.hide()
        dialog = ImageDialog(self)
        dialog.show()
        if image is not None:
            dialog.view.set_image(image)
            dialog.extract()
        dialog.exec()
        dialog.deleteLater()

    # ---------- инструменты ----------
    def ui_palette(self):
        panel, ink, muted, track = self.theme(self.seed)
        hue, s, v = colorsys.rgb_to_hsv(*(n / 255 for n in self.seed))
        accent = from_hsv(hue * 360 + 180, max(s, 0.5), max(v, 0.6))
        defaults = (self.seed, panel, ink, muted, track, accent)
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
            self.toolbox.open_at(self.picker)
            self.raise_menu(self.toolbox)
            self.toolbox.sync()



    def fix_ui_contrast(self, target=4.5):
        """Подгоняет «Текст» и «Вторичный» под AA или AAA на «Поверхности»."""
        colors = self.ui_palette()
        passed = True
        for i in (2, 3):
            if i not in self.locked:
                self.ui_overrides[i] = colors[i] = fix_contrast(colors[i], colors[1], target)
            passed = passed and contrast(colors[i], colors[1]) >= target
        if self.active_swatch is not None and self.active_swatch.kind == "ui":
            self.selected = colors[self.active_swatch.index]
        self.refresh()
        level = "AAA" if target >= 7 else "AA"
        self.toast(LANG["ui_fixed" if passed else "ui_locked"].format(level=level),
                   "check" if passed else "warn")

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
                dict(self.harmony_overrides), dict(self.shade_overrides),
                self.seed, self.bg_color, tuple(self.custom), self.harmony_anchor)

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

    def save_to_history(self):
        self.apply(self.color)
        self.toast(LANG["toast_saved"], "save")

    def step_history(self, source, target):
        undo = source is self.undo_stack
        self.record()
        if not source:
            self.toast(LANG["nothing_undo" if undo else "nothing_redo"], "info")
            return
        target.append(self.last_state)
        color, history, ui, harmony, shades, seed, bg, custom, anchor = self.last_state = source.pop()
        self.set_base_color(color)
        self.history = list(history)
        for current, saved in ((self.ui_overrides, ui), (self.harmony_overrides, harmony),
                               (self.shade_overrides, shades)):
            current.clear()
            current.update(saved)
        self.seed, self.bg_color, self.custom = seed, bg, list(custom)
        self.harmony_anchor = anchor
        self.refresh(force_qss=True)
        self.toast(LANG["toast_undo" if undo else "toast_redo"], "undo" if undo else "redo")

    def save_state(self):
        data = {"color": self.color, "history": self.history, "ui": self.ui_overrides,
                "locked": self.locked, "favorites": self.favorites,
                "seed": self.seed, "bg": self.bg_color, "bg_lock": self.bg_lock.isChecked(),
                "custom": self.custom, "spread": self.spread.value(),
                "random": self.randomize.isChecked(),
                "right_open": not self.right.isHidden(),
                "shades": self.shade_overrides,
                "harmony": [[k[0], k[1], v] for k, v in self.harmony_overrides.items()]}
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
        self.seed = tuple(data.get("seed") or color)
        self.bg_lock.setChecked(bool(data.get("bg_lock")))
        self.bg_color = tuple(data["bg"]) if data.get("bg") else None
        self.custom = [tuple(c) for c in data.get("custom", [])][:8]
        self.custom_start = list(self.custom)
        self.spread.setValue(int(data.get("spread", 128)))
        self.randomize.setChecked(bool(data.get("random")))
        self.shade_overrides.update({int(k): tuple(v) for k, v in data.get("shades", {}).items()})
        self.harmony_overrides.update({(k, i): tuple(v) for k, i, v in data.get("harmony", [])})
        if data.get("right_open") is False:
            self.right.hide()

    def closeEvent(self, e):
        self.record()
        self.save_state()
        super().closeEvent(e)

    # ---------- палитры ----------
    def create_palette(self, color):
        self.fader.run(lambda: self._create_palette(color))
        self.toast(LANG["toast_applied"])

    def _create_palette(self, color):
        """Делает цвет основным и сразу обновляет все отображаемые палитры."""
        color = tuple(color)
        # Цвет из показанной гармонии не переставляет цвета внутри неё.
        keep = self.tabs.currentIndex() == 0 and any(
            not s.isHidden() and tuple(s.color) == color for s in self.chord)
        custom_active = self.tabs.currentIndex() == 0 and self.harmony.currentIndex() == 7
        anchor = self.harmony_anchor or self.seed
        harmony = dict(self.harmony_overrides)

        # Кастомная гармония хранит угловые отношения между цветами.
        # При применении нового основного цвета переносим всю группу на
        # новую тональность, вместо того чтобы оставлять старые swatch-цвета
        # до следующего переключения вкладки.
        if custom_active and self.custom:
            old_hue = colorsys.rgb_to_hsv(*(n / 255 for n in anchor))[0]
            new_hue = colorsys.rgb_to_hsv(*(n / 255 for n in color))[0]
            shift = (new_hue - old_hue) % 1.0
            shifted = []
            for item in self.custom:
                h, sat, val = colorsys.rgb_to_hsv(*(n / 255 for n in item))
                shifted.append(tuple(from_hsv(((h + shift) % 1.0) * 360, sat, val)))
            shifted[0] = color
            self.custom = shifted
            self.custom_start = list(shifted)

        self.set_base_color(color)  # незакреплённый фон следует за цветом
        self.history = [color] + [c for c in self.history if c != color][:29]
        self.seed = color
        self.reset_overrides()
        if keep:
            self.harmony_anchor = color if custom_active else anchor
            self.harmony_overrides.update(harmony)
        # reset_overrides() restores custom_start; restore the translated
        # custom set after it and explicitly repaint the custom wheel/swatches.
        if custom_active:
            self.custom = list(self.custom_start)
        self.refresh(force_qss=True)
        if custom_active:
            self.show_custom()

    def reset_overrides(self):
        self.ui_overrides.clear()
        self.ui_overrides.update(self.locked)
        self.harmony_overrides.clear()
        self.shade_overrides.clear()
        self.harmony_anchor = self.ui_colors = None
        self.custom = list(self.custom_start)

    def reset_tab(self):
        tab = self.tabs.currentIndex()
        if tab == 0:
            self.harmony_overrides.clear()
            self.custom = list(self.custom_start)
        elif tab == 1:
            self.shade_overrides.clear()
        else:
            self.ui_overrides.clear()
            self.ui_overrides.update(self.locked)
            self.ui_colors = None
        self.active_swatch = None
        self.selected = self.color
        self.refresh(force_qss=True)

    def start_custom(self):
        """Переносит показанную гармонию в кастомную."""
        self.custom = [tuple(s.color) for s in self.chord if not s.isHidden()]
        self.custom_start = list(self.custom)

    def hue_angle(self, color):
        return interp(colorsys.rgb_to_hsv(*(n / 255 for n in color))[0] * 360, RGB_HUE, RYB)

    def show_custom(self):
        if not self.custom:
            self.custom = [tuple(self.seed)]
        self.wheel.points = [(self.hue_angle(c), c) for c in self.custom]
        self.wheel.update()
        for i, swatch in enumerate(self.chord):
            swatch.setVisible(i < len(self.custom))
            if i < len(self.custom):
                swatch.kind, swatch.index = "harmony", i
                swatch.set(self.custom[i])

    def grab_wheel(self, index):
        if self.harmony.currentIndex() != 7:
            self.start_custom()
            self.harmony.group.button(7).setChecked(True)
            self.sync_tools()
        self.select(self.custom[index], self.chord[index])

    def drag_wheel(self, index, angle):
        _, s, v = colorsys.rgb_to_hsv(*(n / 255 for n in self.custom[index]))
        color = tuple(from_hsv(interp(angle, RYB, RGB_HUE), max(s, 0.15), max(v, 0.15)))
        self.custom[index] = self.selected = color
        # Обновляем угол по фактическому получившемуся цвету, чтобы маркер
        # оставался на своём месте после округления RGB.
        self.wheel.points[index] = (self.hue_angle(color), color)
        self.wheel.update()
        self.sync_tools()
        self.sync_editor()
        self.hex.setText(to_hex(self.selected))
        self.show_selected()
        if self.picker:
            self.picker.sync(force=True)

    def add_hue(self):
        if len(self.custom) < 8:
            _, s, v = colorsys.rgb_to_hsv(*(n / 255 for n in self.custom[-1]))
            angle = (self.hue_angle(self.custom[-1]) + 45) % 360
            self.custom.append(tuple(from_hsv(interp(angle, RYB, RGB_HUE), s, v)))
            self.sync_tools()

    def remove_hue(self):
        if len(self.custom) > 1:
            swatch = self.active_swatch
            chosen = swatch is not None and swatch.kind == "harmony"
            self.custom.pop(swatch.index if chosen and swatch.index < len(self.custom) else -1)
            self.active_swatch, self.selected = None, self.color
            self.refresh()

    def palette_of(self, kind):
        if kind == "ui":
            return self.palette_list()
        if kind == "history":
            return [(f"history_{i}", c) for i, c in enumerate(self.history)]
        self.sync_tools(0 if kind == "harmony" else 1)
        swatches = ([s for s in self.chord if not s.isHidden()] if kind == "harmony"
                    else [item[0] for item in self.shades])
        return [(f"{kind}_{i}", tuple(s.color)) for i, s in enumerate(swatches)]

    def export_flow(self, palette, parent=None):
        parent = parent or self
        if not PreviewDialog(parent, palette, LANG["export"]).exec():
            return
        path, _ = QFileDialog.getSaveFileName(
            parent, LANG["export"], "palette.json",
            "JSON (*.json);;CSS (*.css);;GIMP (*.gpl);;PNG (*.png)")
        if path:
            try:
                export(path, palette)
                self.toast(LANG["exported"], "export")
            except OSError:
                self.toast(LANG["export_error"], "warn")

    def import_flow(self):
        path, _ = QFileDialog.getOpenFileName(self, LANG["import"], "",
                                              "Palette (*.json *.gpl *.css)")
        if not path:
            return
        try:
            palette = load(path)[:60]
        except (OSError, ValueError, AttributeError):
            palette = []
        if not palette:
            self.toast(LANG["import_error"], "warn")
        elif PreviewDialog(self, palette, LANG["import"]).exec():
            self.apply_palette(palette)

    def apply_palette(self, palette):
        self.fader.run(lambda: self._apply_palette(palette))

    def _apply_palette(self, palette):
        custom, other = [], []
        for name, color in palette:
            kind, _, number = name.rpartition("_")
            if name == "main":
                self.set_base_color(color)
                self.seed = color
            elif name in NAMES:
                self.ui_overrides[NAMES.index(name) - 1] = color
            elif kind == "harmony":
                custom.append(color)
            elif kind == "shade" and number.isdigit() and int(number) < len(self.shades):
                self.shade_overrides[int(number)] = color
            else:
                other.append(color)
        if custom:
            self.custom, self.custom_start = custom[:8], custom[:8]
            self.harmony.group.button(7).setChecked(True)
        self.history = (other + [c for c in self.history if c not in other])[:30]
        self.ui_colors, self.active_swatch, self.selected = None, None, self.color
        self.refresh(force_qss=True)

    def open_settings(self):
        dialog = SettingsDialog(self)
        if dialog.exec():
            self.apply_settings(dialog.values())
        dialog.deleteLater()

    def apply_settings(self, values):
        """Применяет настройки прямо в открытом окне."""
        old = copy.deepcopy(LANG)
        save_prefs(values)
        self.retranslate(old)
        if PREFS["extras"] and is_winter_holiday() and not self.winter:
            self.winter = WinterOverlay(self)
            self.winter.setGeometry(self.rect())
            self.winter.show()
        elif not PREFS["extras"] and self.winter:
            self.winter.timer.stop()
            self.winter.hide()
            self.winter.deleteLater()
            self.winter = None
        if self.winter:
            if PREFS["animations"]:
                self.winter.timer.start()
            else:
                self.winter.timer.stop()
        if not bg_animated():
            self.flow.stop()
            self.flow_anim.stop()
            self.flow_opacity = 0.0
        if not PREFS["animations"]:
            self.dock_anim.stop()
            self.set_dock(self._dock_goal)
        self.spread.valueChanged.emit(self.spread.value())  # подпись на новом языке
        if self.winter:
            self.winter.update()
        self.update_hex_counter()
        self.refresh(force_qss=True)

    def retranslate(self, old):
        """Заменяет тексты уже созданных виджетов: прежний язык -> новый."""
        words = {}
        for key, was in old.items():
            now = LANG.get(key)
            if isinstance(was, str):
                words[was] = now
            elif isinstance(was, list):
                words.update(zip(was, now))
        for w in [self] + self.findChildren(QWidget):
            if isinstance(w, (QLabel, QAbstractButton)) and w.text() in words:
                w.setText(words[w.text()])
            if isinstance(w, QLineEdit) and w.placeholderText() in words:
                w.setPlaceholderText(words[w.placeholderText()])
            if w.toolTip() in words:
                w.setToolTip(words[w.toolTip()])
            if w.windowTitle() in words:
                w.setWindowTitle(words[w.windowTitle()])
            if isinstance(w, QTabWidget):
                for i in range(w.count()):
                    w.setTabText(i, words.get(w.tabText(i), w.tabText(i)))
            w.update()
        self.roles = [(s, label, LANG["ui_roles"][i]) for i, (s, label, _) in enumerate(self.roles)]
        self.status.clear()

    def toggle_picker(self):
        self.picker.setVisible(self.picker.isHidden())
        if self.picker.isVisible():
            self.picker.open_at(self.toolbox)
            self.raise_menu(self.picker)
            self.picker.current = None
            self.picker.sync()

    def raise_menu(self, menu):
        menu.raise_()
        if self.winter:
            self.winter.raise_()

    def place_menus(self):
        """После изменения окна возвращает меню в допустимую зону."""
        for menu in (self.picker, self.toolbox, self.history_menu):
            if menu and not menu.isHidden():
                menu.fit()
                menu.keep_reachable()

    def copy(self, text):
        QApplication.clipboard().setText(text)
        self.toast(LANG["toast_copied"].format(text=text), "copy")

    def toast(self, text, icon="check"):
        self.toaster.show_message(text, icon)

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
        if PREFS["animations"]:  # раскладка сдвинет место стикера: он доедет сам
            self.sticker_from, self.sticker_t = self.big.geometry(), 0.0
            self.bar_from = self.picked_card.geometry()
            self.sticker_anim.stop()
            self.sticker_anim.start()
        self.right.setVisible(self.right.isHidden())
        if self.winter:
            self.winter.raise_()
        QTimer.singleShot(0, self.place_menus)
        self.save_state()

    def slide_sticker(self, value):
        self.sticker_t = float(value)
        self.move_sticker()

    def escape(self):
        if self.mosaic and self.mosaic.isVisible():
            self.mosaic.hide()

    def show_mosaic(self):
        log.info("Активирована пасхалка: Мозаика")
        self.mosaic = Mosaic(self)
        self.mosaic.show()

    def theme(self, base=None):
        base = base or self.color
        white, black = (255, 255, 255), (0, 0, 0)
        light = luminance(base) > 0.18
        panel = mix(base, white if light else black, 0.84 if light else 0.62)
        ink = mix(base, black if light else white, 0.84 if light else 0.93)
        return panel, ink, mix(panel, ink, 0.68), mix(panel, ink, 0.18)

    def _apply_fast_theme(self, panel_rgb, ink_rgb, muted_rgb, track_rgb, force_qss=False):
        self.left.setBgColor(panel_rgb)
        self.right.setBgColor(panel_rgb)
        self.picked_card.setBgColor(panel_rgb)
        self.picker.setBgColor(panel_rgb)
        if self.toolbox:
            self.toolbox.setBgColor(panel_rgb)
            self.history_menu.setBgColor(panel_rgb)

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
        throttled = self.live_edit and time.monotonic() - self._qss_time < 0.12
        if throttled:
            self.edit_done.start()
        if force_qss or (theme_key != self._last_qss_theme and not throttled):
            self._qss_time = time.monotonic()
            self._last_qss_theme = theme_key
            self.qss_colors = (tuple(panel_rgb), tuple(ink_rgb))
            self.qss_track = tuple(track_rgb)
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
                #hex {{ font-size:28px; font-weight:bold;
                    font-family:"Consolas", "DejaVu Sans Mono", "Courier New", monospace }}
                #hex[hexInvalid="true"] {{ color:#D83A4E; }}
                QToolTip {{ background:{panel}; color:{ink}; border:1px solid {muted}; padding:4px }}
                QLineEdit, QDoubleSpinBox, QPushButton {{
                    background:{track}; border:0; border-radius:5px; padding:7px }}
                QPushButton {{ border:1px solid transparent; padding:6px }}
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
        self.show_history()
        if editor:
            self.sync_editor()
        else:
            self.sync_code()
            self.sync_oklch()
        if tools:
            self.sync_tools()
        if not self.wave:
            self.animate_bg_surface(self.bg_color or self.color)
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

    def sync_tools(self, tab=None):
        """Обновляет открытую вкладку, сохраняя пользовательские цвета элементов."""
        tab = self.tabs.currentIndex() if tab is None else tab
        source = self.harmony_anchor if tab == 0 and self.harmony_anchor else self.seed
        hue, s, v = colorsys.rgb_to_hsv(*(n / 255 for n in source))
        if tab == 0:
            custom = self.harmony.currentIndex() == 7
            self.custom_row.setVisible(custom)
            if custom:
                self.show_custom()
                return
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
                swatch.set(self.shade_overrides.get(i, mix(self.seed, target, t)))
        else:
            panel, ink, muted, track = self.theme(self.seed)
            accent = from_hsv(hue * 360 + 180, max(s, 0.5), max(v, 0.6))
            defaults = [self.seed, panel, ink, muted, track, accent]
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
        under = tuple(self._display_bg_color)
        key = (self.width(), self.height(), under)
        if self._bg_cache is not None and self._bg_cache_key == key:
            return self._bg_cache

        pix = QPixmap(max(1, self.width() // 4), max(1, self.height() // 4))
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(pix.width() / self.width(), pix.height() / self.height())
        base = QColor(*under)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor(*mix(under, (255, 255, 255), 0.42)))
        gradient.setColorAt(0.26, QColor(*mix(under, (255, 255, 255), 0.14)))
        gradient.setColorAt(0.55, base)
        gradient.setColorAt(0.80, QColor(*mix(under, (0, 0, 0), 0.30)))
        gradient.setColorAt(1.0, QColor(*mix(under, (0, 0, 0), 0.46)))
        p.fillRect(self.rect(), gradient)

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
            tint = QColor(*mix(under, target, strength))
            edge = QColor(tint)
            edge.setAlpha(0)
            glow.setColorAt(0, tint)
            glow.setColorAt(1, edge)
            p.fillRect(self.rect(), glow)

        p.end()
        pix = pix.scaled(self.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self._bg_cache = pix
        self._bg_cache_key = key
        return pix

    def paintEvent(self, _):
        p = QPainter(self)
        if self.flow_opacity > 0.001:
            self.paint_flow(p)
        else:
            p.drawPixmap(0, 0, self._get_bg_pixmap())


    def editing_bg(self):
        return self.active_swatch is not None and self.active_swatch.kind == "bg"

    def sync_sticker(self):
        """Выбран фон: стикер снимается в угол. Иначе возвращается и приклеивается."""
        goal = 1.0 if self.editing_bg() else 0.0
        if goal != self._dock_goal:
            self._dock_goal = goal
            self.big.setLifted(True)  # летит всегда отклеенным
            self.dock_anim.stop()
            if PREFS["animations"]:
                self.dock_anim.setStartValue(self.dock)
                self.dock_anim.setEndValue(goal)
                self.dock_anim.start()
                return
            self.set_dock(goal)
        if self.dock_anim.state() != QVariantAnimation.Running:
            self.dock_finished()

    def set_dock(self, value):
        self.dock = float(value)
        self.move_sticker()

    def dock_finished(self):
        # на месте основной цвет остаётся приподнятым, при другом цвете стикер приклеен
        self.big.setLifted(self.editing_bg() or self.active_swatch is None)

    def move_sticker(self):
        home = self.spot.geometry()
        side = round(home.width() / 1.5)
        x = self.left.geometry().right() + 13
        hint = self.picked_card.sizeHint()
        if self.bar_spot.size() != hint:
            self.bar_spot.setFixedSize(hint)
        bar = self.bar_spot.geometry()
        if self.bar_from is not None and self.sticker_t < 1.0:
            was, k = self.bar_from, self.sticker_t
            bar = QRect(round(was.x() + (bar.x() - was.x()) * k), bar.y(), bar.width(), bar.height())
        self.picked_card.setGeometry(bar)
        if getattr(self, "toaster", None):
            self.toaster.place()
        y = self.bar_spot.y() - 8 - side  # не ниже нижней плашки
        t = self.dock
        goal = QRect(round(home.x() + (x - home.x()) * t),
                             round(home.y() + (y - home.y()) * t),
                             round(home.width() + (side - home.width()) * t),
                             round(home.height() + (side - home.height()) * t))
        if self.sticker_from is not None and self.sticker_t < 1.0:
            was, k = self.sticker_from, self.sticker_t
            goal = QRect(*(round(p + (q - p) * k) for p, q in zip(
                (was.x(), was.y(), was.width(), was.height()),
                (goal.x(), goal.y(), goal.width(), goal.height()))))
        old = self.big.geometry()
        self.big.setGeometry(goal)
        if old != goal:  # с запасом: при масштабе Windows по краям оставались следы
            self.update(old.united(goal).adjusted(-4, -4, 4, 4))


    def toggle_history(self):
        menu = self.history_menu
        if menu.isHidden():
            if menu.user_pos is None:
                menu.reset_to_default()
            else:
                menu.show()
                menu.fit()
                menu.keep_reachable(menu.user_pos)
            self.raise_menu(menu)
        else:
            menu.hide()

    def show_history(self):
        panel = self.history_menu.cells if self.history_menu else []
        for cells in (self.cells, panel):
            for i, cell in enumerate(cells):
                cell.setVisible(i < len(self.history))
                if i < len(self.history):
                    cell.set(self.history[i])
        self.history_button.setVisible(len(self.history) > 10)
        self.history_button.setText(LANG["history_more"].format(n=len(self.history)))

    def paint_flow(self, target):
        size = (max(1, self.width() // 4), max(1, self.height() // 4))
        if self._flow_image is None or (self._flow_image.width(), self._flow_image.height()) != size:
            self._flow_image = QImage(*size, QImage.Format_RGB32)
        source = self._get_bg_pixmap()
        if self._flow_base_key != (source.cacheKey(), size):
            self._flow_base_key = (source.cacheKey(), size)
            self._flow_base = source.scaled(*size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p = QPainter(self._flow_image)
        p.drawPixmap(0, 0, self._flow_base)
        p.scale(size[0] / self.width(), size[1] / self.height())
        """Переливающиеся оттенки: видно, что редактируется фон."""
        t = self.flow_time if bg_animated() else 0.0
        base = tuple(self._display_bg_color)
        tones = (mix(base, (255, 255, 255), 0.55), mix(base, (0, 0, 0), 0.45))
        hue, sat, val, _ = QColor(*base).getHsv()
        tones += tuple(QColor.fromHsv((max(hue, 0) + d) % 360, max(sat, 90), max(val, 140))
                       .getRgb()[:3] for d in (45, -45))
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        radius = max(self.width(), self.height()) * 0.38
        for i in range(8):
            speed = 0.35 + 0.07 * i
            center = QPointF(self.width() * (0.5 + 0.48 * math.sin(t * speed + i * 2.4)),
                             self.height() * (0.5 + 0.48 * math.cos(t * speed * 0.8 + i * 1.7)))
            color = QColor(*tones[i % 4])
            glow = QRadialGradient(center, radius)
            color.setAlpha(int(150 * self.flow_opacity))
            glow.setColorAt(0, color)
            color.setAlpha(0)
            glow.setColorAt(1, color)
            p.setBrush(glow)
            p.drawEllipse(center, radius, radius)
        p.end()
        # без сглаживания: вдесятеро дешевле, а на мягких градиентах блоки не видны
        target.drawImage(self.rect(), self._flow_image)

    def update_background(self):
        """Перерисовывает только видимый фон: непрозрачные панели не трогаются."""
        self.flow_time = time.monotonic()
        region = QRegion(self.rect())
        for panel in (self.left, self.right, self.picked_card, self.picker, self.toolbox,
                      self.history_menu):
            if panel is not None and not panel.isHidden():
                region -= QRegion(panel.geometry().adjusted(6, 6, -6, -6))
        self.update(region)

    def mousePressEvent(self, e):
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QDoubleSpinBox)):
            focus.clearFocus()
            self.setFocus()
        # только пустое место: клики по панелям сюда не считаются
        if e.button() == Qt.LeftButton and self.childAt(e.position().toPoint()) is None:
            self.select(tuple(self.bg_color or self.color), self.bg_swatch)
        super().mousePressEvent(e)

    def select(self, color, swatch=None):
        if self.edit_timer.isActive():
            self.edit_timer.stop()
            self.apply_edit()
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
        """Клавиши и контекстные действия ловим на уровне приложения."""
        if e.type() == QEvent.MouseButtonRelease and getattr(self, "flow_waiting", False):
            self.flow_waiting = False
            self.flow_resume.start()
        if e.type() == QEvent.MouseButtonPress and e.button() == Qt.RightButton and self.toolbox:
            if obj is self.history_button:
                self.history_menu.reset_to_default()
                self.raise_menu(self.history_menu)
                return True
            if obj is self.picker_button:
                self.picker.reset_to_default()
                self.raise_menu(self.picker)
                return True
            if obj is self.tools_button:
                self.toolbox.reset_to_default()
                self.raise_menu(self.toolbox)
                return True
        if (e.type() in (QEvent.Move, QEvent.Resize) and self.toolbox
                and obj in (self.spot, self.bar_spot)):
            self.move_sticker()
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
            self.history_menu.hide()
            self.escape()
        elif isinstance(focus, (QLineEdit, QDoubleSpinBox)):
            return False
        elif key == Qt.Key_Space:
            if not e.isAutoRepeat():
                self.generate()
        elif key == Qt.Key_C or native == 67:
            self.copy(to_hex(self.color))
        elif key == Qt.Key_S or native == 83:
            self.save_to_history()
        elif e.modifiers() & Qt.ControlModifier and (key == Qt.Key_Z or native == 90):
            if e.modifiers() & Qt.ShiftModifier:  # Ctrl+Shift+Z возвращает отменённое
                self.step_history(self.redo_stack, self.undo_stack)
            else:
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
        if FIRST_RUN:
            dialog = LanguageDialog()
            dialog.exec()
            save_prefs({"lang": dialog.code})
        dialogs = DialogFader(app)
        app.installEventFilter(dialogs)
        window = Main()
        window.show()
        sys.exit(app.exec())
    except Exception as exc:
        log.exception(f"Критическая ошибка при работе приложения: {exc}")
        raise


if __name__ == "__main__":
    main()
