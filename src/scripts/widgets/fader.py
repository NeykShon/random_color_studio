"""Плавная смена цвета всего окна: прежний вид растворяется в новом."""
from PySide6.QtCore import QEasingCurve, Qt, QVariantAnimation
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from scripts.motion import busy
from scripts.settings import PREFS


class Fader(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.old, self.new, self.t = app, None, None, 0.0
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
        old = app.grab()  # вместе с незаконченным переходом, чтобы не было скачка
        self.anim.stop()
        self.hide()
        change()
        shown = shown or toast.isVisible()
        toast.hide()
        app.bg_color_anim.stop()
        app._display_bg_color = tuple(app.bg_color or app.color)
        app._bg_cache = None
        self.old, self.new, self.t = old, app.grab(), 0.0
        self.setGeometry(app.rect())
        self.show()
        self.raise_()
        if winter:
            winter.show()
            winter.raise_()
        if shown:
            toast.show()
            toast.raise_()
        busy(0.4)
        self.anim.start()

    def step(self, value):
        self.t = float(value)
        self.update()

    def finish(self):
        self.anim.stop()
        self.hide()
        self.old = self.new = None

    def paintEvent(self, _):
        if self.new is None:
            return
        p = QPainter(self)
        p.drawPixmap(0, 0, self.new)
        p.setOpacity(1.0 - self.t)
        p.drawPixmap(0, 0, self.old)
