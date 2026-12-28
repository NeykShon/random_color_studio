"""Плавное появление и исчезновение панелей: анимируется снимок, а не сама панель."""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QDialog, QWidget

from scripts.motion import busy
from scripts.settings import PREFS


class Ghost(QWidget):
    def __init__(self, panel, pix, appear, done):
        super().__init__(panel.parentWidget())
        self.pix, self.t = pix, 0.0 if appear else 1.0
        self.appear, self.done = appear, done
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.base = panel.geometry()
        self.setGeometry(self.base.adjusted(0, 0, 0, 16))
        self.anim = QVariantAnimation(self, duration=190, startValue=self.t,
                                      endValue=1.0 - self.t, easingCurve=QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(self.stop)
        self.show()
        self.raise_()
        winter = getattr(panel.window(), "winter", None)
        if winter:
            winter.raise_()
        busy(0.25)
        self.anim.start()

    def step(self, value):
        self.t = float(value)
        self.update()

    def stop(self):
        self.anim.stop()
        self.hide()
        self.deleteLater()
        self.done()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(self.t)
        p.drawPixmap(0, round(14 * (1.0 - self.t)), self.pix)


def snapshot(panel):
    ratio = panel.devicePixelRatioF()
    pix = QPixmap(panel.size() * ratio)
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.transparent)
    panel.render(pix, QPoint(), QRegion(), QWidget.DrawChildren)  # без квадратных углов
    return pix


def set_visible(panel, visible, apply):
    """apply(bool) меняет видимость сразу, снимок лишь доигрывает переход."""
    window = panel.window()
    changed = visible == panel.isHidden()
    ghost = getattr(panel, "_ghost", None)
    if ghost is not None and changed:
        panel._ghost = None
        ghost.done = lambda: None
        ghost.stop()
        panel.clearMask()
    if not (changed and PREFS["animations"] and window.isVisible() and window is not panel):
        apply(visible)
        return

    def done():
        panel._ghost = None
        panel.clearMask()

    if not visible:
        panel.clearMask()
        pix = snapshot(panel)
        apply(False)
        panel._ghost = Ghost(panel, pix, False, done)
        return
    panel.setMask(QRegion(-2, -2, 1, 1))  # показана и участвует в раскладке, но не видна
    apply(True)

    def start():  # после того как панель получит место и размер
        if panel.isHidden():
            panel.clearMask()
            return
        panel.clearMask()
        pix = snapshot(panel)
        panel.setMask(QRegion(-2, -2, 1, 1))
        panel._ghost = Ghost(panel, pix, True, done)

    QTimer.singleShot(0, start)


class DialogFader(QObject):
    """Диалоговые окна мягко проявляются."""
    def eventFilter(self, obj, e):
        if e.type() == QEvent.Show and isinstance(obj, QDialog) and PREFS["animations"]:
            obj.setWindowOpacity(0.0)
            anim = QVariantAnimation(obj, duration=160, startValue=0.0, endValue=1.0)
            anim.valueChanged.connect(lambda v: obj.setWindowOpacity(float(v)))
            anim.start(QVariantAnimation.DeleteWhenStopped)
        return False


class Roll(QWidget):
    """Свёртывание меню: снимок плавно меняет высоту, пока само меню скрыто маской."""
    def __init__(self, panel, pix, start, end, done):
        super().__init__(panel.parentWidget())
        self.pix, self.h, self.done = pix, float(start), done
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(panel.x(), panel.y(), panel.width(), max(start, end))
        self.anim = QVariantAnimation(self, duration=200, startValue=float(start),
                                      endValue=float(end), easingCurve=QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self.step)
        self.anim.finished.connect(self.stop)
        self.show()
        self.raise_()
        busy(0.25)
        self.anim.start()

    def step(self, value):
        self.h = float(value)
        self.update()

    def stop(self):
        self.anim.stop()
        self.hide()
        self.deleteLater()
        self.done()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setClipRect(0, 0, self.width(), round(self.h))
        p.drawPixmap(0, 0, self.pix)


def roll(panel, toggle):
    """toggle() сворачивает или разворачивает меню сразу, переход доигрывает снимок."""
    if getattr(panel, "_roll", None) is not None:
        panel._roll.stop()
    if not PREFS["animations"] or not panel.isVisible():
        toggle()
        return
    before, old_h = snapshot(panel), panel.height()
    toggle()
    new_h = panel.height()
    pix = before if new_h < old_h else snapshot(panel)
    shadow = getattr(panel, "shadow", None)

    def done():
        panel._roll = None
        panel.clearMask()
        if shadow:
            shadow.follow()

    panel.setMask(QRegion(-2, -2, 1, 1))
    if shadow:
        shadow.hide()
    panel._roll = Roll(panel, pix, old_h, new_h, done)
