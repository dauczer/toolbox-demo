"""i18n minimal : dictionnaires plats fr/en, t() et résolution de la langue."""
import json
import logging
from contextvars import ContextVar
from datetime import date, datetime
from pathlib import Path

from babel.dates import format_date as _format_date
from babel.numbers import format_decimal
from starlette.requests import Request

from app import config

logger = logging.getLogger(__name__)
_DIR = Path(__file__).parent

TRANSLATIONS: dict[str, dict[str, str]] = {
    lang: json.loads((_DIR / f"{lang}.json").read_text(encoding="utf-8")) for lang in config.LANGS
}

_current_lang: ContextVar[str] = ContextVar("lang", default=config.DEFAULT_LANG)


def set_lang(lang: str) -> None:
    _current_lang.set(lang if lang in config.LANGS else config.DEFAULT_LANG)


def get_lang() -> str:
    return _current_lang.get()


def _is_one(n, lang: str) -> bool:
    return n in (0, 1) if lang == "fr" else n == 1


def t(key: str, **kwargs) -> str:
    """Traduit `key` dans la langue courante. Clé manquante : on affiche la clé.

    Pluriel : avec un paramètre `n` qui vaut 1 (0 ou 1 en français), la clé `<key>_one` est
    préférée si elle existe."""
    lang = get_lang()
    n = kwargs.get("n")
    if isinstance(n, int) and _is_one(n, lang) and f"{key}_one" in TRANSLATIONS[lang]:
        key = f"{key}_one"
    text = TRANSLATIONS[lang].get(key)
    if text is None:
        logger.warning("i18n: clé manquante '%s' (%s)", key, get_lang())
        return key
    return text.format(**kwargs) if kwargs else text


def resolve_lang(request: Request) -> str:
    """?lang= → cookie → Accept-Language → défaut."""
    for candidate in (request.query_params.get("lang"), request.cookies.get("lang")):
        if candidate in config.LANGS:
            return candidate
    for part in request.headers.get("accept-language", "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in config.LANGS:
            return code
    return config.DEFAULT_LANG


def localized(value):
    """Donnée bilingue ({"fr": …, "en": …}) → texte dans la langue courante."""
    if isinstance(value, dict):
        return value.get(get_lang()) or value.get(config.DEFAULT_LANG, "")
    return value


def fmt_date(value: date | datetime, fmt: str = "long") -> str:
    return _format_date(value, format=fmt, locale=get_lang())


def fmt_number(value: float, decimals: int = 0) -> str:
    pattern = "#,##0" + ("." + "0" * decimals if decimals else "")
    return format_decimal(value, format=pattern, locale=get_lang())


def fmt_money(value: float, decimals: int = 0) -> str:
    return f"{fmt_number(value, decimals)} €"
