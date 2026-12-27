"""Окна настроек и пипетки по изображению."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget)

from scripts import tools
from scripts.color_math import to_hex
from scripts.settings import LANG, PREFS
from scripts.widgets.controls import CheckBox, Segmented, button, help_button

LANGUAGES = (("ru_ru", "Русский"), ("en_us", "English"))


class LanguageDialog(QDialog):
    """Первый запуск: выбор языка. Закрытие окна оставляет английский."""
    def __init__(self):
        super().__init__()
        self.code = "en_us"
        self.setWindowTitle("Language / Язык")
        box = QVBoxLayout(self)
        box.addWidget(QLabel("Choose your language\nВыберите язык", alignment=Qt.AlignCenter))
        for code, name in (("en_us", "English"), ("ru_ru", "Русский")):
            box.addWidget(button(name, lambda c=code: self.choose(c)))
        self.setMinimumWidth(280)

    def choose(self, code):
        self.code = code
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(LANG["settings_title"])
        self.setPalette(parent.palette())
        self.setMinimumWidth(320)
        box = QVBoxLayout(self)
        self.no_anim = CheckBox(LANG["opt_no_animations"])
        self.no_anim.setChecked(not PREFS["animations"])
        self.no_extras = CheckBox(LANG["opt_no_extras"])
        self.no_extras.setChecked(not PREFS["extras"])
        self.animate_bg = CheckBox(LANG["opt_animate_bg"])
        self.animate_bg.setChecked(PREFS["animate_bg"])
        self.intro = CheckBox(LANG["opt_intro"])
        self.intro.setChecked(PREFS["intro"])
        self.lang = Segmented([name for _, name in LANGUAGES], lambda: None, 2)
        codes = [code for code, _ in LANGUAGES]
        self.lang.group.button(codes.index(PREFS["lang"])).setChecked(True)
        for widget in (self.no_anim, self.animate_bg, self.intro, self.no_extras, QLabel(LANG["opt_language"]), self.lang):
            box.addWidget(widget)
        row = QHBoxLayout()
        row.addWidget(button(LANG["btn_cancel"], self.reject))
        row.addWidget(button(LANG["btn_save"], self.accept, True))
        box.addLayout(row)

    def values(self):
        return {
            "animations": not self.no_anim.isChecked(),
            "animate_bg": self.animate_bg.isChecked(),
            "intro": self.intro.isChecked(),
            "extras": not self.no_extras.isChecked(),
            "lang": LANGUAGES[self.lang.currentIndex()][0],
        }


class ImageView(QWidget):
    """Картинка с лупой; клик берёт цвет пикселя оригинала."""
    picked = Signal(tuple)

    def __init__(self):
        super().__init__()
        self.image = None
        self.cursor_pos = None
        self.setMinimumSize(720, 480)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def load(self, path):
        reader = QImageReader(path)
        reader.setAutoTransform(True)  # учитывает поворот фото из EXIF
        image = reader.read()
        if image.isNull():
            return False
        self.set_image(image)
        return True

    def set_image(self, image):
        self.image = image
        self.update()

    def area(self):
        """Прямоугольник картинки внутри виджета с сохранением пропорций."""
        zoom = min(self.width() / self.image.width(), self.height() / self.image.height())
        w, h = self.image.width() * zoom, self.image.height() * zoom
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def pixel_at(self, pos):
        if self.image is None or not self.area().contains(pos):
            return None
        area = self.area()
        x = int((pos.x() - area.left()) / area.width() * self.image.width())
        y = int((pos.y() - area.top()) / area.height() * self.image.height())
        return min(x, self.image.width() - 1), min(y, self.image.height() - 1)

    def paintEvent(self, _):
        p = QPainter(self)
        if self.image is None:
            p.drawText(self.rect(), Qt.AlignCenter, LANG["image_empty"])
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(self.area(), self.image)
        spot = self.cursor_pos and self.pixel_at(self.cursor_pos)
        if not spot:
            return
        # лупа: 11 на 11 пикселей вокруг курсора, не уезжает за край окна
        size = 110
        x = self.cursor_pos.x() + 20
        y = self.cursor_pos.y() + 20
        if x + size > self.width():
            x -= size + 40
        if y + size + 24 > self.height():
            y -= size + 64
        lens = QRectF(x, y, size, size)
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        p.fillRect(lens, QColor("#202020"))
        p.drawImage(lens, self.image, QRectF(spot[0] - 5, spot[1] - 5, 11, 11))
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.drawRect(lens)
        p.drawRect(QRectF(x + 50, y + 50, 10, 10))
        label = QRectF(x, y + size, size, 24)
        color = self.image.pixelColor(*spot)
        p.fillRect(label, color)
        p.setPen(QColor("#000000" if color.lightness() > 128 else "#FFFFFF"))
        p.drawText(label, Qt.AlignCenter, to_hex((color.red(), color.green(), color.blue())))

    def mouseMoveEvent(self, e):
        self.cursor_pos = QPointF(e.position())
        self.update()

    def leaveEvent(self, _):
        self.cursor_pos = None
        self.update()

    def mousePressEvent(self, e):
        spot = self.pixel_at(e.position())
        if spot and e.button() == Qt.LeftButton:
            color = self.image.pixelColor(*spot)
            if color.alpha():
                self.picked.emit((color.red(), color.green(), color.blue()))


class ImageDialog(QDialog):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle(LANG["image_title"])
        self.setPalette(app.palette())
        box = QVBoxLayout(self)
        self.view = ImageView()
        self.view.picked.connect(self.pick)
        box.addWidget(self.view, 1)
        self.colors = QHBoxLayout()
        box.addLayout(self.colors)
        row = QHBoxLayout()
        self.info = QLabel(LANG["image_hint"])
        row.addWidget(self.info, 1)
        row.addWidget(help_button("help_image"))
        row.addWidget(button(LANG["from_image"], self.extract))
        row.addWidget(button(LANG["btn_open_image"], self.open_file))
        row.addWidget(button(LANG["export"], self.export_photo))
        row.addWidget(button(LANG["btn_close"], self.accept, True))
        box.addLayout(row)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, LANG["btn_open_image"], "",
            LANG["image_filter"] + " (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if not path:
            return
        if self.view.load(path):
            self.extract()  # палитра картинки сразу попадает в историю
        else:
            self.info.setText(LANG["image_error"])

    def export_photo(self):
        if self.view.image is not None:
            colors = tools.dominant(self.view.image)
            self.app.export_flow([(f"photo_{i}", c) for i, c in enumerate(colors)], self)

    def extract(self):
        if self.view.image is None:
            return
        while self.colors.count():
            widget = self.colors.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        colors = tools.dominant(self.view.image)
        for color in colors:
            b = button(to_hex(color), lambda c=color: self.pick(c))
            ink = "#000" if sum(color) > 384 else "#fff"
            b.setStyleSheet(f"QPushButton {{ background:{to_hex(color)}; color:{ink} }}")
            self.colors.addWidget(b)
        rest = [c for c in self.app.history if c not in colors]
        self.app.history = (colors + rest)[:30]
        self.app.refresh(tools=False)
        self.app.save_state()

    def pick(self, color):
        self.app.put_color(color)
        self.info.setText(LANG["image_picked"].format(text=to_hex(color)))


class ScreenPicker(ImageView):
    """Пипетка по снимку экрана во весь монитор. Esc или правый клик: выход."""
    def __init__(self, app, screen):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app = app
        self.set_image(screen.grabWindow(0).toImage())
        self.setGeometry(screen.geometry())
        self.picked.connect(self.done_pick)

    def done_pick(self, color):
        self.finish()
        self.app.put_color(color)

    def finish(self):
        self.close()
        self.app.show()
        self.app.activateWindow()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.finish()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.finish()
        else:
            super().mousePressEvent(e)
