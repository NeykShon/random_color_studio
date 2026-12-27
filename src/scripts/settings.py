import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def load_config() -> dict:
    with open(DATA_DIR / "config.json", "r", encoding="utf-8") as f:
        return json.load(f)


def load_lang(lang_code: str) -> dict:
    lang_file = DATA_DIR / "lang" / f"{lang_code}.json"
    with open(lang_file, "r", encoding="utf-8") as f:
        return json.load(f)


PREFS_FILE = DATA_DIR / "user_settings.json"


def load_prefs(default_lang: str) -> dict:
    prefs = {"animations": True, "extras": True, "animate_bg": False, "intro": True, "lang": default_lang}
    try:
        with open(PREFS_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        prefs.update({k: v for k, v in saved.items() if k in prefs})
    except (OSError, ValueError, AttributeError):
        pass  # файла нет или он повреждён: берём значения по умолчанию
    return prefs


def save_prefs(values: dict) -> None:
    """Обновляет настройки и язык на месте: другие модули держат те же словари."""
    PREFS.update(values)
    LANG.clear()
    LANG.update(load_lang(PREFS["lang"]))
    with open(PREFS_FILE, "w", encoding="utf-8") as f:
        json.dump(PREFS, f, indent=2)


def bg_animated() -> bool:
    """Фон движется, если анимации включены или отмечено «всегда анимировать фон»."""
    return PREFS["animations"] or PREFS["animate_bg"]


FIRST_RUN = not PREFS_FILE.exists()  # настроек ещё нет: спросим язык
CONFIG = load_config()
PREFS = load_prefs(CONFIG.get("default_lang", "en_us"))
LANG = load_lang(PREFS["lang"])
