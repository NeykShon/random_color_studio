"""Пока идёт анимация интерфейса, снег и перелив фона замирают и не отнимают кадры."""
import time

_until = 0.0


def busy(seconds):
    global _until
    _until = max(_until, time.monotonic() + seconds)


def is_busy():
    return time.monotonic() < _until
