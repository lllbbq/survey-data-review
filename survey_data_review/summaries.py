"""Describe items. Nothing that only one respondent wrote is shown."""

from __future__ import annotations

import pandas as pd

from .answers import CONTACT_DETAIL, Answers, split_choices, value_labels
from .codebook import CATEGORIES, listed, shown
from .i18n import Message
from .reading import is_numeric

HIDDEN_CONTACT = Message("（類似電話、電子郵件或編號的答案，內容未顯示）")
HIDDEN_ONCE = Message("（只出現一次的答案，內容未顯示）")
HIDDEN_UNLISTED = Message("（不在選項清單的答案，內容未顯示）")
PROFILE_COLUMNS = ["題目欄位", "已回答", "缺失", "缺失比例 (%)", "不同非缺失答案數", "最常見答案比例 (%)"]
SUMMARY_COLUMNS = [
    "題目欄位", "型態", "已回答", "缺失", "缺失比例 (%)", "平均數", "標準差", "中位數", "最小值", "最大值",
]
FREQUENCY_COLUMNS = ["題目欄位", "答案類別", "次數", "比例 (%)"]
Counts = list[tuple[object, int]]


def percent(part: float, whole: float, digits: int = 2) -> float:
    return round(float(part / whole * 100), digits) if whole else 0.0


def is_open_text(series: pd.Series) -> bool:
    """Treat undeclared text as open-ended unless answers clearly repeat."""
    text = series.astype("string").str.strip()
    if text.empty:
        return False
    distinct = text.nunique()
    return bool(distinct > 20 or text.str.len().max() > 50 or (distinct > 3 and distinct / len(text) > 0.5))


def profile(prepared: pd.DataFrame, items: list[str]) -> pd.DataFrame:
    """How complete each item is, without showing an answer."""
    rows = []
    for item in items:
        counts = prepared[item].value_counts(dropna=True)
        answered, missing = int(counts.sum()), int(prepared[item].isna().sum())
        rows.append((
            item, answered, missing, percent(missing, len(prepared), 1), len(counts),
            percent(counts.iloc[0], answered, 1) if answered else 0.0,
        ))
    return pd.DataFrame(rows, columns=PROFILE_COLUMNS)


def describe(answers: Answers, items: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Descriptive statistics and answer counts of the prepared answers."""
    labels = {**answers.survey.value_labels, **value_labels(answers.specs)}
    summary, frequencies = [], []
    for item in items:
        series, spec = answers.prepared[item], answers.specs.get(item)
        row, counts = describe_item(series, spec, labels.get(item, {}))
        summary.append((item, *row))
        answered = int(series.notna().sum())
        frequencies += [(item, answer, count, percent(count, answered)) for answer, count in counts]
    # Hidden answers are messages, which pandas would otherwise turn into text.
    return (
        pd.DataFrame(summary, columns=SUMMARY_COLUMNS),
        pd.DataFrame(frequencies, columns=FREQUENCY_COLUMNS).astype({"答案類別": object}),
    )


def describe_item(
    series: pd.Series, spec: dict[str, object] | None = None, labels: dict[object, str] | None = None
) -> tuple[tuple, Counts]:
    answered = series.dropna()
    basic = (len(answered), len(series) - len(answered), percent(len(series) - len(answered), len(series)))
    if not is_numeric(series):
        return ("文字／類別", *basic, *[None] * 5), text_counts(answered, spec)
    counts = _number_counts(answered, labels or {})
    # The mean of category codes such as 1 = male, 2 = female says nothing.
    if spec and spec["question_type"] in CATEGORIES:
        return ("文字／類別", *basic, *[None] * 5), counts
    if answered.empty:
        return ("數值", *basic, *[None] * 5), counts
    spread = float(answered.std(ddof=1)) if len(answered) > 1 else None
    figures = (answered.mean(), spread, answered.median(), answered.min(), answered.max())
    return ("數值", *basic, *(None if value is None else float(value) for value in figures)), counts


def _number_counts(answered: pd.Series, labels: dict[object, str]) -> Counts:
    # Very large values are more likely phone or ID numbers than categories.
    if answered.nunique() > 30 or answered.abs().ge(1e7).any():
        return []
    return [
        (f"{shown(float(value))}（{labels[value]}）" if labels.get(value) else str(value), int(count))
        for value, count in answered.value_counts().sort_index().items()
    ]


def reveals_answers(series: pd.Series, spec: dict[str, object] | None = None) -> bool:
    """Whether a plain frequency table would show an answer that the report keeps back."""
    answered = series.dropna()
    if is_numeric(series):
        return bool(answered.abs().ge(1e7).any())
    if spec and spec["question_type"] == "multi_select" and spec["multi_select_separator"]:
        return True
    counts = text_counts(answered, spec)
    return not counts or any(isinstance(answer, Message) for answer, _ in counts)


def text_counts(answered: pd.Series, spec: dict[str, object] | None = None) -> Counts:
    """Count categories without showing open-ended or one-off answers."""
    kind = spec["question_type"] if spec else ""
    if kind in {"text", "date", "numeric"} or (not kind and is_open_text(answered)):
        return []
    text = answered.astype("string").str.strip()
    allowed = set(listed(spec["allowed_values"])) if spec else set()
    if kind == "multi_select" and (separator := str(spec["multi_select_separator"])):
        choices = [part for value in text for part in split_choices(value, separator, allowed)]
        text = pd.Series(choices, dtype="string")
    listing: Counts = []
    hidden = {HIDDEN_UNLISTED if allowed else HIDDEN_ONCE: 0, HIDDEN_CONTACT: 0}
    for value, count in text.value_counts().items():
        if value in allowed or (not allowed and count > 1 and not CONTACT_DETAIL.search(value)):
            listing.append((str(value), int(count)))
        else:
            hidden[HIDDEN_CONTACT if CONTACT_DETAIL.search(value) else [*hidden][0]] += int(count)
    return listing + [(message, count) for message, count in hidden.items() if count]
