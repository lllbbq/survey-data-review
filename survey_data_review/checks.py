"""Response-pattern and completion-time checks. They prompt review, never exclude."""

from __future__ import annotations

import math
import re

import pandas as pd

from .answers import each
from .reading import is_numeric

OTHER_ITEMS = "其他量尺題"
LONG_SCALE = 6

_UNITS = (
    (86400, r"天|日|일|days?|d"),
    (3600, r"小時|小时|時間|시간|時|时|hours?|hrs?|h"),
    (60, r"分鐘|分钟|分|분|minutes?|mins?|m"),
    (1, r"秒鐘|秒钟|秒|초|seconds?|secs?|s"),
)
_DURATION = re.compile(
    r"\s*".join(rf"(?:(\d+(?:\.\d+)?)\s*(?:{names}))?" for _, names in _UNITS),
    re.IGNORECASE,
)


def _answer_text(series: pd.Series) -> pd.Series:
    """Comparable answers: 5 and 5.0 match, blanks are missing."""
    if pd.api.types.is_numeric_dtype(series.dtype):
        return each(series, lambda value: None if value is None else f"{float(value):.15g}")
    return each(series, lambda value: None if value is None else str(value).strip() or None)


def suggest_rating_items(data: pd.DataFrame, items: list[str]) -> list[str]:
    """Suggest items that share a rating format, leaving out most demographics."""
    chosen: set[str] = set()
    vocabularies: dict[str, set[str]] = {}
    for item in items:
        if is_numeric(data[item]):
            numbers = data[item].dropna().astype(float)
            if numbers.nunique() >= 3 and numbers.between(0, 11).all() and numbers.mod(1).eq(0).all():
                chosen.add(item)
        elif 2 <= len(words := set(_answer_text(data[item]).dropna())) <= 11:
            vocabularies[item] = words
    for item, words in vocabularies.items():
        others = (other for name, other in vocabularies.items() if name != item)
        if any(len(words & other) >= max(2, math.ceil(min(len(words), len(other)) / 2)) for other in others):
            chosen.add(item)
    return [item for item in items if item in chosen]


def straightline_groups(
    items: list[str], rating: list[str], specs: dict[str, dict[str, object]] | None = None, asked_for: bool = False
) -> dict[str, list[str]]:
    """Items that are checked together for one repeated answer.

    A long scale is checked by itself. Shorter scales are joined with the other rating
    items: in six public data sets 1-11% of real respondents answered all items of a
    four-item scale alike, against at most 6% for six items and 0.4% for fifteen.
    Fewer than six items are checked only when a person chose them (``asked_for``).
    """
    scales: dict[str, list[str]] = {}
    attention: set[str] = set()
    for item, spec in (specs or {}).items():
        if item not in items:
            continue
        if spec["attention_answer"]:
            attention.add(item)
        elif spec["scale_name"]:
            scales.setdefault(str(spec["scale_name"]), []).append(item)
    groups = {name: members for name, members in scales.items() if len(members) >= LONG_SCALE}
    grouped = {item for members in groups.values() for item in members}
    short = {item for members in scales.values() for item in members} - grouped
    rest = [item for item in items if item in short or (item in rating and item not in grouped | attention)]
    if rest:
        groups[OTHER_ITEMS if groups else ""] = rest
    named = set(rating) if asked_for else set()
    return {
        name: members for name, members in groups.items()
        if len(members) >= (3 if set(members) <= named else LONG_SCALE)
    }


def same_answer_mask(data: pd.DataFrame, columns: list[str], minimum: int) -> pd.Series:
    first = pd.Series(None, index=data.index, dtype=object)
    same = pd.Series(True, index=data.index)
    answered = pd.Series(0, index=data.index)
    for column in columns:
        answers = _answer_text(data[column])
        present = answers.notna()
        answered += present
        first = first.where(first.notna() | ~present, answers)
        same &= ~present | answers.eq(first)
    return same & (answered >= max(1, minimum))


def longest_run(data: pd.DataFrame, columns: list[str]) -> pd.Series:
    """Longest streak of one answer in column order; a blank ends the streak."""
    best = pd.Series(0, index=data.index)
    current = best.copy()
    previous: pd.Series | None = None
    for column in columns:
        answers = _answer_text(data[column])
        present = answers.notna()
        repeated = (
            present & answers.eq(previous).fillna(False).astype(bool)
            if previous is not None
            else pd.Series(False, index=data.index)
        )
        current = (current.where(repeated, 0) + 1).where(present, 0)
        best = best.where(best >= current, current)
        previous = answers
    return best.astype(int)


def _seconds(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, pd.Timedelta):
        return value.total_seconds()
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
        return number if math.isfinite(number) and number >= 0 else None
    except ValueError:
        pass
    clock = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)", text)
    if clock:
        hours, minutes, seconds = clock.groups()
        return int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds)
    match = _DURATION.fullmatch(text)
    if match and any(match.groups()):
        return sum(
            float(amount) * size
            for amount, (size, _) in zip(match.groups(), _UNITS)
            if amount
        )
    try:
        delta = pd.Timedelta(text)
    except ValueError:
        return None
    return delta.total_seconds() if delta >= pd.Timedelta(0) else None


def parse_durations(series: pd.Series) -> pd.Series:
    """Read seconds, 123秒, 2分5秒, 3분 10초, mm:ss and hh:mm:ss."""
    return each(series, _seconds).astype(float)


def timestamps(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return series.dt.tz_localize("UTC") if series.dt.tz is None else series
    return pd.to_datetime(each(series, _plain_time), errors="coerce", format="mixed", utc=True)


def _plain_time(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    for words, mark in (("上午|오전|午前", "AM"), ("下午|오후|午後", "PM")):
        text = re.sub(rf"(?:{words})\s*(\d[\d:]*)", rf"\1 {mark}", text)
        text = re.sub(rf"(\d[\d:]*)\s*(?:{words})", rf"\1 {mark}", text)
    # Google Forms adds its time zone. Within one export it is the same for everybody.
    return re.sub(r"\s*\[?(?:GMT|UTC)[+\-]?\d*(?::\d+)?\]?$", "", text)


def durations_between(start: pd.Series, end: pd.Series) -> pd.Series:
    seconds = (timestamps(end) - timestamps(start)).dt.total_seconds()
    return seconds.where(seconds >= 0).astype(float)
