"""Scale scores, reliability, and what kept a scale from being scored."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from .answers import Answers
from .codebook import read_value_codes
from .i18n import Listing, Message

SCALE_COLUMNS = ["量表", "題目數", "完整作答數", "Cronbach's alpha"]
ITEM_COLUMNS = ["量表", "題目欄位", "反向計分", "修正題目－總分相關", "刪除此題後 alpha"]
NOTE_COLUMNS = ["量表", "說明"]
Notes = list[tuple[str, Message]]


@dataclass
class Scales:
    """Everything calculated for the scales in a codebook."""

    scores: dict[str, pd.Series] = field(default_factory=dict)
    # Reverse-scored items after turning, for scales that were scored
    turned: dict[str, pd.Series] = field(default_factory=dict)
    members: dict[str, list[str]] = field(default_factory=dict)
    reliability: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=SCALE_COLUMNS))
    items: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=ITEM_COLUMNS))
    notes: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=NOTE_COLUMNS))


def work_out(answers: Answers, selected: list[str], method: str = "mean", min_answered: float = 100) -> Scales:
    result = Scales()
    for item, spec in answers.specs.items():
        if spec["scale_name"]:
            result.members.setdefault(str(spec["scale_name"]), []).append(item)
    reliability, items = [], []
    about_alpha: Notes = []
    about_scores: Notes = []
    for scale, members in result.members.items():
        active = [item for item in members if item in selected]
        about_alpha += _alpha_notes(answers, scale, members, active)
        if _usable(answers, active):
            summary, rows = _reliability(answers, scale, active)
            reliability.append(summary)
            items += rows
        if _usable(answers, members):
            score, notes = _score(answers, scale, members, len(active) == len(members), method, min_answered)
            about_scores += notes
            if score is not None:
                result.scores[scale] = score
                result.turned |= {item: answers.rating(item) for item in members if answers.specs[item]["reverse_scored"]}
    result.reliability = pd.DataFrame(reliability, columns=SCALE_COLUMNS)
    result.items = pd.DataFrame(items, columns=ITEM_COLUMNS)
    result.notes = pd.DataFrame(about_alpha + about_scores, columns=NOTE_COLUMNS, dtype=object)
    return result


def _usable(answers: Answers, items: list[str]) -> bool:
    return len(items) >= 2 and all(answers.specs[item]["question_type"] == "numeric" for item in items)


def _ratings(answers: Answers, items: list[str]) -> pd.DataFrame:
    return pd.DataFrame({item: answers.rating(item) for item in items})


# Scores


def _score(
    answers: Answers, scale: str, members: list[str], all_selected: bool, method: str, min_answered: float
) -> tuple[pd.Series | None, Notes]:
    """A mean needs ``min_answered`` percent of the items. A sum always needs all of them,
    because a missing answer would silently lower it."""
    if not all_selected:
        return None, [(scale, Message("未計分：量表有題目未選入分析。"))]
    ranges = {_range(answers.specs[item]) for item in members}
    if len(ranges) > 1:
        return None, [(scale, Message("未計分：各題的 min_value/max_value 不同，不能直接平均或加總。"))]
    notes: Notes = []
    if ranges == {(None, None)}:
        notes.append((scale, Message("題目字典沒有 min_value/max_value，無法確認各題的量尺相同。")))
    ratings = _ratings(answers, members)
    needed = len(members)
    if method == "mean":
        needed = max(1, math.ceil(len(members) * min_answered / 100 - 1e-9))
    score = (ratings.mean(axis=1) if method == "mean" else ratings.sum(axis=1)).where(ratings.notna().sum(axis=1) >= needed)
    if lacking := int(score.isna().sum()):
        notes.append((scale, Message("有 {count} 列因有效作答不足，沒有量表分數。", count=lacking)))
    return score.astype(float), notes


def _range(spec: dict[str, object]) -> tuple[float | None, float | None]:
    """The ends of an item's scale, from its bounds or else from its answer codes."""
    low, high = spec["min_value"], spec["max_value"]
    if (low is None or high is None) and spec["value_codes"] not in {"", "#"}:
        codes = read_value_codes(spec["value_codes"]).values()
        low = min(codes) if low is None else low
        high = max(codes) if high is None else high
    return low, high


# Reliability


def _alpha(frame: pd.DataFrame) -> float | None:
    count = frame.shape[1]
    if count < 2 or len(frame) < 2:
        return None
    total = float(frame.sum(axis=1).var(ddof=1))
    if not math.isfinite(total) or total <= 0:
        return None
    value = count / (count - 1) * (1 - float(frame.var(axis=0, ddof=1).sum()) / total)
    return value if math.isfinite(value) else None


def _reliability(answers: Answers, scale: str, items: list[str]) -> tuple[tuple, list[tuple]]:
    complete = _ratings(answers, items).dropna()
    rows = []
    for item in items:
        others = complete.drop(columns=item)
        related = complete[item].corr(others.sum(axis=1)) if len(complete) >= 2 else math.nan
        rows.append((
            scale, item, bool(answers.specs[item]["reverse_scored"]),
            float(related) if math.isfinite(related) else None,
            _alpha(others) if len(items) >= 3 else None,
        ))
    return (scale, len(items), len(complete), _alpha(complete)), rows


def _alpha_notes(answers: Answers, scale: str, members: list[str], active: list[str]) -> Notes:
    """Say why a scale was skipped or which answers its alpha leaves out."""
    notes: Notes = []

    def add(text: str, **values: object) -> None:
        notes.append((scale, Message(text, **values)))

    if left_out := [item for item in members if item not in active]:
        add("未選入分析，因此不計入量表的題目：{items}", items=Listing(left_out))
    if wrong := [item for item in active if answers.specs[item]["question_type"] != "numeric"]:
        add("未計算：以下題目的 question_type 不是 numeric：{items}", items=Listing(wrong))
        return notes
    if len(active) < 2:
        add("未計算：至少需要選取兩題。")
        return notes
    if excluded := sum(int(answers.invalid(item).sum()) for item in active):
        add("有 {count} 個不符規格的答案未納入計算；位置列在題目字典檢查明細。", count=excluded)
    complete = _ratings(answers, active).notna().all(axis=1)
    if not complete.all():
        add("有 {count} 列因缺失或不符規格的答案，未納入完整作答計算。", count=int((~complete).sum()))
    if complete.sum() < 2:
        add("無法計算 alpha：完整作答少於兩列。")
    return notes
