"""Плавное появление и исчезновение панелей: анимируется снимок, а не сама панель."""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QDialog, QWidget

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
