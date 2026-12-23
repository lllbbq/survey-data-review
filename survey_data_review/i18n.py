"""Interface text. Traditional Chinese is the source; other languages are looked up.

Each file in ``locales`` maps the source text to one language. Item names, answers, and
anything else from the researcher's file are never translated.
"""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

import pandas as pd

LANGUAGES = {
    "en": "English", "zh": "繁體中文", "zh-CN": "简体中文", "ko": "한국어", "ja": "日本語",
    "es": "Español", "fr": "Français", "de": "Deutsch", "pt": "Português", "ar": "العربية",
}
# For the lang attribute of web pages; browsers choose the shape of characters by it.
HTML_LANGUAGE = {code: code for code in LANGUAGES} | {"zh": "zh-Hant", "zh-CN": "zh-Hans"}
RIGHT_TO_LEFT = {"ar"}
LOCALES = Path(__file__).parent / "locales"
# Between sentences, between names, and around a remark
PUNCTUATION = {
    "zh": ("；", "、", "（{}）"), "zh-CN": ("；", "、", "（{}）"), "ja": ("；", "、", "（{}）"),
    "ar": ("؛ ", "، ", " ({})"),
}
# Columns whose cells hold nothing but this program's own words.
FIXED_COLUMNS = {"型態", "檢查項目", "待複核原因"}


@cache
def texts(lang: str) -> dict[str, str]:
    """All translations for a language; the source language needs none."""
    if lang == "zh":
        return {}
    english = json.loads((LOCALES / "en.json").read_text(encoding="utf-8"))
    # Rare messages about codebook files exist in Chinese and English only.
    return english | json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


def translate(text: str, lang: str, **values: object) -> str:
    text = texts(lang).get(text, text)
    return text.format(**values) if values else text


def punctuation(lang: str) -> tuple[str, str, str]:
    return PUNCTUATION.get(lang, ("; ", ", ", " ({})"))


class Message:
    """A text of this program and its values, put into words once the language is known."""

    def __init__(self, text: str, **values: object) -> None:
        self.text, self.values = text, values

    def told(self, lang: str) -> str:
        return translate(self.text, lang, **{name: told(value, lang) for name, value in self.values.items()})

    def __str__(self) -> str:
        return self.told("zh")


class Listing(Message):
    """Several messages or names in a row."""

    def __init__(self, parts: list[object], sentences: bool = False) -> None:
        self.parts, self.sentences = parts, sentences

    def told(self, lang: str) -> str:
        return punctuation(lang)[0 if self.sentences else 1].join(told(part, lang) for part in self.parts)


class Remark(Message):
    """A name, followed by a word about it in brackets."""

    def __init__(self, name: str, remark: str) -> None:
        self.name, self.remark = name, remark

    def told(self, lang: str) -> str:
        return self.name + punctuation(lang)[2].format(translate(self.remark, lang))


class Problem(ValueError):
    """An error that the researcher can repair. Its text never quotes an answer."""

    def __init__(self, text: str, **values: object) -> None:
        self.message = Message(text, **values)
        super().__init__(str(self.message))


def told(value: object, lang: str) -> str:
    return value.told(lang) if isinstance(value, Message) else str(value)


def pick(pair: tuple[str, str], lang: str) -> str:
    """Texts for agents and reports exist in Chinese and English only."""
    return pair[0 if lang.startswith("zh") else 1]


def match_language(tag: str | None) -> str:
    """Pick an interface language for a browser setting such as ``ko-KR`` or ``zh-Hans-CN``."""
    tag = (tag or "").replace("_", "-").casefold()
    if tag.startswith("zh"):
        return "zh-CN" if re.search(r"hans|-cn|-sg", tag) or tag == "zh" else "zh"
    return next((code for code in LANGUAGES if tag.split("-")[0] == code), "en")


def localize_frame(frame: pd.DataFrame, lang: str) -> pd.DataFrame:
    """Translate the column names, the messages, and the fixed words of a result table."""
    known = texts(lang)
    localized = frame.copy()
    for column in localized.columns:
        if column in FIXED_COLUMNS:
            localized[column] = localized[column].map(lambda value: known.get(value, value))
        elif pd.api.types.is_object_dtype(localized[column].dtype):
            localized[column] = localized[column].map(
                lambda value: value.told(lang) if isinstance(value, Message) else value
            )
    return localized.rename(columns=known)
