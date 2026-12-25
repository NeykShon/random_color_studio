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


CONFIG = load_config()
LANG = load_lang(CONFIG.get("default_lang", "ru_ru"))
