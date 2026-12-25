"""Расчёты для инструментов: экспорт, палитра из фото, контраст, зрение."""
import json
import math
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from scripts.color_math import contrast, from_oklch, luminance, to_hex, to_oklch

NAMES = ("main", "background", "surface", "text", "secondary", "border", "accent")


def export(path, palette):
    """palette: [(имя, rgb)]. Формат определяется расширением файла."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind == ".png":
        image = QImage(140 * len(palette), 180, QImage.Format_RGB32)
        p = QPainter(image)
        for i, (name, color) in enumerate(palette):
            p.fillRect(i * 140, 0, 140, 180, QColor(*color))
            p.setPen(QColor("#000" if luminance(color) > .18 else "#fff"))
            p.drawText(i * 140, 120, 140, 50, Qt.AlignCenter, f"{name}\n{to_hex(color)}")
        p.end()
        if not image.save(str(path)):
            raise OSError(path)
        return
    if kind == ".json":
        text = json.dumps({n: to_hex(c) for n, c in palette}, indent=2)
    elif kind == ".gpl":
        rows = "\n".join("{} {} {} {}".format(*c, n) for n, c in palette)
        text = f"GIMP Palette\nName: {path.stem}\n#\n{rows}\n"
    else:
        rows = "".join(f"  --color-{n}: {to_hex(c)};\n" for n, c in palette)
        text = f":root {{\n{rows}}}\n"
    path.write_text(text, encoding="utf-8")


def dominant(image, count=6):
    """Главные цвета картинки: частые корзины, не слишком похожие друг на друга."""
    small = image.scaled(120, 120, Qt.KeepAspectRatio)
    bins = {}
    for y in range(small.height()):
        for x in range(small.width()):
            c = small.pixelColor(x, y)
            if c.alpha() > 127:
                rgb = (c.red(), c.green(), c.blue())
                bins.setdefault(tuple(v // 24 for v in rgb), []).append(rgb)
    result = []
    for group in sorted(bins.values(), key=len, reverse=True):
        color = tuple(sum(v) // len(group) for v in zip(*group))
        if all(sum((a - b) ** 2 for a, b in zip(color, other)) > 2000 for other in result):
            result.append(color)
        if len(result) == count:
            break
    return result


def fix_contrast(fg, bg, target=4.5):
    """Ближайший по светлоте вариант fg с контрастом не ниже target."""
    if contrast(fg, bg) >= target:
        return fg
    L, C, H = to_oklch(fg)
    for step in range(1, 101):
        for light in (L + step / 100, L - step / 100):
            if 0 <= light <= 1:
                color = from_oklch(light, C, H)[0]
                if contrast(color, bg) >= target:
                    return color
    return max(((0, 0, 0), (255, 255, 255)), key=lambda c: contrast(c, bg))


# матрицы Machado и др. (2009), полная степень нарушения, линейный RGB
VISION = {
    "normal": None,
    "protanopia": ((.152, 1.053, -.205), (.115, .786, .099), (-.004, -.048, 1.052)),
    "deuteranopia": ((.367, .861, -.228), (.280, .673, .047), (-.012, .043, .969)),
    "tritanopia": ((1.256, -.077, -.179), (-.078, .931, .148), (.005, .691, .304)),
}


def simulate(rgb, matrix):
    if not matrix:
        return rgb
    lin = [v / 3294.6 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4 for v in rgb]
    out = (min(1, max(0, sum(m * v for m, v in zip(row, lin)))) for row in matrix)
    return tuple(round(255 * (v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))
                 for v in out)
