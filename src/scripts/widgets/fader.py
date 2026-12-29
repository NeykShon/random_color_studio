"""Плавная смена цвета всего окна: прежний вид растворяется в новом."""
from PySide6.QtCore import QEasingCurve, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QRegion
from PySide6.QtWidgets import QWidget

from scripts.color_math import mix
from scripts.settings import PREFS


class Fader(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.old, self.new, self.t = app, None, None, 0.0
        self.colors = None  # прежний и новый цвет стикера
        # непрозрачный слой: пока идёт переход, виджеты под ним не перерисовываются
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.anim = QVariantAnimation(self, duration=350, startValue=0.0, endValue=1.0,
                                      easingCurve=QEasingCurve.InOutSine)
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(self.finish)
        self.hide()

    def run(self, change):
        """Выполняет change() и плавно показывает результат."""
        app = self.app
        if not PREFS["animations"] or not app.isVisible():
            change()
            return
        winter = app.winter if app.winter and app.winter.isVisible() else None
        if winter:
            winter.hide()  # снег не должен застыть на снимках
        toast = app.toaster
        shown = toast.isVisible()
        toast.hide()  # иначе старое сообщение застынет на снимке и задвоится
        sticker = app.big
        start = tuple(sticker.color)  # при незаконченном переходе это промежуточный цвет
        sticker.hide()  # стикер не попадает на снимки: он движется вживую
        old = app.grab()  # вместе с незаконченным переходом, чтобы не было скачка
        self.anim.stop()
        self.hide()
        change()
        shown = shown or toast.isVisible()
        toast.hide()
        live = app.flow_opacity > 0.001  # идёт перелив: фон под переходом остаётся живым
        if not live:
            app.bg_color_anim.stop()
            app._display_bg_color = tuple(app.bg_color or app.color)
            app._bg_cache = None
        self.old, self.new, self.t = old, app.grab(), 0.0
        sticker.show()
        self.colors = (start, tuple(sticker.color))
        sticker.setColor(start)
        self.setGeometry(app.rect())
        if live:  # растворяются только панели, перелив не замирает и не прыгает
            region = QRegion()
            for panel in (app.left, app.right, app.picked_card, app.picker, app.toolbox,
                          app.history_menu):
                if panel and not panel.isHidden():
                    region += QRegion(panel.geometry())
            self.setMask(region)
        else:
            self.clearMask()
        self.show()
        self.raise_()
        sticker.raise_()  # над переходом, а открытые меню остаются над стикером
        for menu in (app.picker, app.toolbox, app.history_menu):
            if menu and not menu.isHidden():
                menu.raise_()
        if winter:
            winter.show()
            winter.raise_()
        if shown:
            toast.show()
            toast.raise_()
        self.anim.start()

    def step(self, value):
        self.t = float(value)
        if self.colors:
            start, goal = self.colors
            if tuple(self.app.color) != goal:  # цвет успели сменить: переход устарел
                self.finish()
                return
            self.app.big.setColor(mix(start, goal, self.t))
        self.update()

    def finish(self):
        self.anim.stop()
        self.hide()
        self.old = self.new = None
        if self.colors:
            self.colors = None
            self.app.big.setColor(tuple(self.app.color))
            self.app.big.lower()
    def paintEvent(self, _):
        if self.new is None:
            return
        p = QPainter(self)
        p.drawPixmap(0, 0, self.new)
        p.setOpacity(1.0 - self.t)
        p.drawPixmap(0, 0, self.old)
