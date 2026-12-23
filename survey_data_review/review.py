"""Review a survey: one entrance for the web page and the command line."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace

import numpy as np
import pandas as pd

from . import checks, scales, summaries
from .answers import Answers
from .i18n import Listing, Message, Remark
from .reading import Survey, THOUSANDS

SETTINGS_VERSION = 7


@dataclass
class ReviewOptions:
    items: list[str]
    id_column: str | None = None
    missing_threshold: int = 20
    # None means: use the suggested rating items.
    rating_items: list[str] | None = None
    answered_share: int = 80
    run_threshold: int = 0
    duration_column: str | None = None
    start_column: str | None = None
    end_column: str | None = None
    minimum_seconds: float = 0
    # "mean" or "sum"; a sum always needs every item.
    score_method: str = "mean"
    score_min_answered: float = 100

    @property
    def time_columns(self) -> list[str]:
        return [name for name in (self.duration_column, self.start_column, self.end_column) if name is not None]


@dataclass
class Review:
    survey: Survey
    options: ReviewOptions
    answers: Answers
    durations: pd.Series | None
    groups: dict[str, list[str]]
    scales: scales.Scales
    notices: pd.DataFrame
    flags: pd.DataFrame
    # One list of codes per flagged row, for programs; the reasons column is for people.
    flag_codes: list[list[str]]
    profile: pd.DataFrame
    descriptive: pd.DataFrame
    frequencies: pd.DataFrame
    settings: dict[str, object] = field(default_factory=dict)

    @property
    def codebook(self) -> pd.DataFrame | None:
        return self.answers.codebook

    @property
    def findings(self) -> pd.DataFrame:
        return self.answers.findings


def run_review(survey: Survey, options: ReviewOptions, codebook: pd.DataFrame | None = None) -> Review:
    return review_answers(Answers(survey, codebook), options)


def review_answers(answers: Answers, options: ReviewOptions) -> Review:
    # 100 and 100.0 must not make two different packages.
    options = replace(
        options, minimum_seconds=float(options.minimum_seconds), score_min_answered=float(options.score_min_answered)
    )
    survey, items = answers.survey, options.items
    rating = options.rating_items
    if rating is None:
        rating = checks.suggest_rating_items(answers.prepared, items)
    # A run of identical answers follows the questionnaire, not the order in which items were named.
    rating = [name for name in survey.frame.columns if name in set(rating)]
    groups = checks.straightline_groups(items, rating, answers.specs, asked_for=options.rating_items is not None)
    durations = completion_times(survey.frame, options)
    flags, codes = flag_rows(answers, options, groups, rating, durations)
    descriptive, frequencies = summaries.describe(answers, items)
    review = Review(
        survey=survey, options=options, answers=answers, durations=durations, groups=groups,
        scales=scales.work_out(answers, items, options.score_method, options.score_min_answered),
        notices=answers.notices(items), flags=flags, flag_codes=codes,
        profile=summaries.profile(answers.prepared, items), descriptive=descriptive, frequencies=frequencies,
    )
    review.settings = _settings(review, rating)
    return review


def completion_times(frame: pd.DataFrame, options: ReviewOptions) -> pd.Series | None:
    if options.duration_column is not None:
        return checks.parse_durations(frame[options.duration_column])
    if options.start_column is not None and options.end_column is not None:
        return checks.durations_between(frame[options.start_column], frame[options.end_column])
    return None


# Rows that deserve a look


Flag = tuple[str, np.ndarray, Callable[[int], object]]


def flag_rows(
    answers: Answers, options: ReviewOptions, groups: dict[str, list[str]], rating: list[str],
    durations: pd.Series | None,
) -> tuple[pd.DataFrame, list[list[str]]]:
    """Row numbers and reasons only, never answers."""
    items = answers.prepared[options.items]
    numbers = answers.survey.row_numbers
    answered = items.notna().sum(axis=1).to_numpy()
    missing = items.shape[1] - answered
    share = missing / items.shape[1] * 100
    checked: list[Flag] = [(
        "missing", (missing > 0) & (share >= options.missing_threshold),
        lambda row: Message("缺失比例達 {percent}%", percent=f"{share[row]:.0f}"),
    )]
    for name, columns in groups.items():
        minimum = max(3, math.ceil(len(columns) * (options.answered_share / 100)))
        reason = (
            Message("量表「{name}」已回答題目均為相同答案", name=Message(name) if name == checks.OTHER_ITEMS else name)
            if name else Message("已回答的量尺題均為相同答案")
        )
        mask = checks.same_answer_mask(answers.prepared, columns, minimum).to_numpy()
        checked.append(("same_answer", mask, lambda row, reason=reason: reason))
    more: dict[str, np.ndarray] = {}
    if rating and options.run_threshold > 0:
        runs = checks.longest_run(answers.prepared, rating).to_numpy()
        more["最長連續相同答案"] = runs
        checked.append((
            "long_run", runs >= options.run_threshold, lambda row: Message("連續 {count} 題答案相同", count=runs[row])
        ))
    if durations is not None:
        seconds = durations.to_numpy()
        more["作答時間（秒）"] = seconds
        checked.append((
            "fast", (seconds < options.minimum_seconds),
            lambda row: Message("作答時間 {seconds} 秒，低於門檻", seconds=f"{seconds[row]:g}"),
        ))
    checked.append((
        "duplicate_answers", (missing == 0) & items.duplicated(keep=False).to_numpy(),
        lambda row: Message("完整題目答案與其他列完全相同"),
    ))
    if options.id_column:
        given = answers.survey.frame[options.id_column].astype("string").str.strip()
        checked.append((
            "duplicate_id", (given.notna() & given.duplicated(keep=False)).to_numpy(),
            lambda row: Message("受試者 ID 重複"),
        ))
    rules = _broken_rules(answers)
    checked.append((
        "codebook_rule", np.array([number in rules for number in numbers], dtype=bool),
        lambda row: Message("題目規格待複核：{rules}", rules=Listing(rules[numbers[row]])),
    ))

    rows, codes = [], []
    for row in np.flatnonzero(np.logical_or.reduce([mask for _, mask, _ in checked])):
        hits = [(code, reason(row)) for code, mask, reason in checked if mask[row]]
        codes.append(list(dict.fromkeys(code for code, _ in hits)))
        rows.append((
            numbers[row], Listing([reason for _, reason in hits], sentences=True), round(float(share[row]), 1),
            int(missing[row]), int(answered[row]), *(values[row] for values in more.values()),
        ))
    columns = ["資料列位置", "待人工複核原因", "缺失比例 (%)", "未回答題數", "已回答題數", *more]
    return pd.DataFrame(rows, columns=columns), codes


def _broken_rules(answers: Answers) -> dict[int, list[Remark]]:
    found: dict[int, list[Remark]] = {}
    for row, item, check, _, _ in answers.findings.itertuples(index=False):
        found.setdefault(int(row), []).append(Remark(item, check))
    return found


# Settings, to repeat the same work


def _settings(review: Review, rating: list[str]) -> dict[str, object]:
    survey, options, source = review.survey, review.options, review.survey.options
    return {
        "schema_version": SETTINGS_VERSION,
        "input_name": survey.name,
        "input_format": survey.extension.lstrip("."),
        "worksheet": source.sheet,
        "header_row": source.header_row,
        "header_rows": source.header_rows,
        "decimal_mark": source.decimal_mark,
        "thousands_mark": THOUSANDS[source.thousands_mark],
        "text_encoding": survey.encoding,
        "row_count": len(survey.frame),
        "item_columns": options.items,
        "id_column": options.id_column,
        "missing_threshold_percent": options.missing_threshold,
        "same_answer_groups": review.groups,
        "same_answer_minimum_answered_percent": options.answered_share,
        "longest_run_items": rating if options.run_threshold else [],
        "longest_run_threshold": options.run_threshold,
        "duration_columns": options.time_columns,
        "minimum_seconds": options.minimum_seconds,
        "score_method": options.score_method,
        "score_min_answered_percent": options.score_min_answered,
        "flagged_row_count": len(review.flags),
        "codebook_enabled": review.codebook is not None,
        "codebook_variable_count": 0 if review.codebook is None else len(review.codebook),
        "codebook_findings_count": len(review.findings),
        "configured_scale_count": len(review.scales.reliability),
        "automatic_exclusions": False,
    }


def run_config(review: Review) -> dict[str, dict[str, object]]:
    """Settings for ``--config``: work begun on the web page can go on in the command line."""
    return {"import": asdict(review.survey.options), "review": asdict(review.options)}
