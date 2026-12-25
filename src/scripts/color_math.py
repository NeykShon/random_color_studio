import colorsys
import math
import random

RYB = list(range(0, 361, 30))
RGB_HUE = [0, 20, 33, 45, 60, 75, 120, 195, 240, 260, 300, 340, 360]

HARMONY_OFFSETS = [
    (0, 180),
    (0, 150, 210),
    (0, -30, 30),
    (0, 120, 240),
    (0, 60, 180, 240),
    (0, 90, 180, 270),
    (),
]


def to_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def mix(a, b, t):
    """Смешивает цвет a с цветом b (t = доля b)."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def luminance(rgb):
    """Воспринимаемая яркость по формуле WCAG, от 0 до 1."""
    def linear(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def random_color(max_spread):
    """Цвет, у которого max(R,G,B) - min(R,G,B) не больше max_spread."""
    low = random.randint(0, 255 - max_spread)
    return tuple(random.randint(low, low + max_spread) for _ in range(3))


def interp(x, xs, ys):
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            return ys[i] + (x - xs[i]) / (xs[i + 1] - xs[i]) * (ys[i + 1] - ys[i])
    return ys[-1]


def from_hsv(h, s, v):
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h % 360 / 360, s, v))


def to_oklch(rgb):
    r, g, b = (c / 3294.6 if c <= 10 else ((c / 255 + .055) / 1.055) ** 2.4
               for c in rgb)
    l = (.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3)
    m = (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3)
    n = (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3)
    L = .2104542553 * l + .7936177850 * m - .0040720468 * n
    a = 1.9779984951 * l - 2.4285922050 * m + .4505937099 * n
    bb = .0259040371 * l + .7827717662 * m - .8086757660 * n
    return [L, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360]


def from_oklch(L, C, H):
    """Возвращает (rgb, урезана ли насыщенность под экран)."""
    def linear(chroma):
        a = chroma * math.cos(math.radians(H))
        b = chroma * math.sin(math.radians(H))
        l = (L + .3963377774 * a + .2158037573 * b) ** 3
        m = (L - .1055613458 * a - .0638541728 * b) ** 3
        n = (L - .0894841775 * a - 1.2914855480 * b) ** 3
        return (4.0767416621 * l - 3.3077115913 * m + .2309699292 * n,
                -1.2684380046 * l + 2.6097574011 * m - .3413193965 * n,
                -.0041960863 * l - .7034186147 * m + 1.7076147010 * n)

    lo, hi, clipped = 0.0, C, False
    if not all(-.001 <= v <= 1.001 for v in linear(C)):
        clipped = True
        for _ in range(16):
            mid = (lo + hi) / 2
            if all(-.001 <= v <= 1.001 for v in linear(mid)):
                lo = mid
            else:
                hi = mid
        C = lo

    def gamma(v):
        v = min(1, max(0, v))
        v = v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055
        return round(v * 255)

    return tuple(map(gamma, linear(C))), clipped


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def rgb_of(q):
    return (q.red(), q.green(), q.blue())
