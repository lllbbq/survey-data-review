"""The variables of the analysis files: the items, and what is calculated from them."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .answers import value_labels
from .codebook import CATEGORIES
from .i18n import translate
from .reading import is_numeric
from .review import Review
from .summaries import reveals_answers

SCORE_COLUMNS = [
    "量表", "變數名稱", "題目數", "反向題數", "計分方式", "最少作答比例 (%)",
    "有分數列數", "無分數列數", "平均數", "標準差", "最小值", "最大值",
]
WAYS = {"mean": "平均", "sum": "總分"}


@dataclass
class Variable:
    name: str
    label: str
    values: pd.Series
    # nominal, ordinal, scale, or text
    measure: str
    # item, choice, reversed_item, or scale_score
    role: str = "item"
    # The item or scale this comes from, as the researcher calls it
    source: str = ""
    derived_from: str = ""
    option: str = ""
    value_labels: dict[object, str] = field(default_factory=dict)
    # A frequency table would show what one respondent wrote
    private: bool = False

    @property
    def numeric(self) -> bool:
        return self.measure != "text"

    @property
    def fitting_labels(self) -> dict[object, str]:
        """Value labels of the same kind as the values; a source file may declare others."""
        numbers = all(isinstance(value, (int, float)) for value in self.value_labels)
        return self.value_labels if numbers == self.numeric else {}

    @property
    def measured(self) -> bool:
        """Whether a mean makes sense."""
        return self.measure in {"ordinal", "scale"}

    @property
    def counted(self) -> bool:
        """Whether a frequency table makes sense."""
        if self.role != "item":
            return self.role != "scale_score"
        return not self.private and (not self.numeric or self.values.nunique() <= 30)


def variables_of(review: Review, lang: str = "zh") -> list[Variable]:
    """Items first, then options, reversed items, and scale scores."""
    items = _items(review)
    names = {variable.source: variable for variable in items}
    taken = {variable.name.casefold() for variable in items}

    def free(wanted: str) -> str:
        name, number = wanted, 1
        while name.casefold() in taken:
            number += 1
            name = f"{wanted}{number}"
        taken.add(name.casefold())
        return name

    return [*items, *_choices(review, names, free, lang), *_reversed(review, names, free, lang),
            *_scores(review, names, free, lang)]


def _items(review: Review) -> list[Variable]:
    labels = {**review.survey.value_labels, **value_labels(review.answers.specs)}
    found = []
    for item, name in _item_names(review).items():
        series, spec = review.answers.prepared[item], review.answers.specs.get(item)
        if not is_numeric(series):
            measure = "text"
        elif spec and spec["question_type"] in CATEGORIES:
            measure = "nominal"
        else:
            measure = "ordinal" if spec and spec["scale_name"] else "scale"
        found.append(Variable(
            name, review.survey.labels.get(item) or item, series, measure, source=item,
            value_labels=labels.get(item, {}), private=reveals_answers(series, spec),
        ))
    return found


def _item_names(review: Review) -> dict[str, str]:
    """Use the short names from the codebook; other items get v0001, v0002, and so on."""
    specs = review.answers.specs
    names = {item: str(specs[item]["short_name"]) if item in specs else "" for item in review.options.items}
    taken = {name.casefold() for name in names.values() if name}
    for place, (item, name) in enumerate(names.items(), start=1):
        if not name:
            name = f"v{place:04d}"
            while name in taken:
                name += "x"
            taken.add(name)
            names[item] = name
    return names


def _choices(review: Review, names: dict[str, Variable], free, lang: str) -> list[Variable]:
    marks = {0.0: translate("未選", lang), 1.0: translate("已選", lang)}
    return [
        Variable(
            free(f"{names[item].name}_{number if option else 'other'}"),
            f"{names[item].label}: {option or translate('其他答案', lang)}", series, "nominal", "choice", item,
            names[item].name, option or "*", marks,
        )
        for item, parts in review.answers.choices.items() if item in names
        for number, (option, series) in enumerate(parts, start=1)
    ]


def _reversed(review: Review, names: dict[str, Variable], free, lang: str) -> list[Variable]:
    found = []
    for item, series in review.scales.turned.items():
        spec, origin = review.answers.specs[item], names[item]
        ends = float(spec["min_value"]) + float(spec["max_value"])
        # After turning, 5 means what 1 meant before.
        labels = {ends - float(code): text for code, text in sorted(origin.fitting_labels.items(), reverse=True)}
        found.append(Variable(
            free(f"{origin.name}_r"), translate("{item}（反向計分後）", lang, item=origin.label), series,
            "ordinal", "reversed_item", item, origin.name, value_labels=labels,
        ))
    return found


def _scores(review: Review, names: dict[str, Variable], free, lang: str) -> list[Variable]:
    way = translate(WAYS[review.options.score_method], lang)
    return [
        Variable(
            free(f"S{number:02d}"), translate("{item}（{way}）", lang, item=scale, way=way), series, "scale",
            "scale_score", scale, " ".join(names[item].name for item in review.scales.members[scale]),
        )
        for number, (scale, series) in enumerate(review.scales.scores.items(), start=1)
    ]


def score_table(review: Review, lang: str = "zh") -> pd.DataFrame:
    """How each scale was scored, with summary figures."""
    options, rows = review.options, []
    for variable in variables_of(review, lang):
        if variable.role != "scale_score":
            continue
        valid, members = variable.values.dropna(), review.scales.members[variable.source]
        rows.append((
            variable.source, variable.name, len(members),
            sum(bool(review.answers.specs[item]["reverse_scored"]) for item in members),
            translate(WAYS[options.score_method], lang), 100 if options.score_method == "sum" else options.score_min_answered,
            len(valid), len(variable.values) - len(valid),
            *((valid.mean(), valid.std(ddof=1) if len(valid) > 1 else None, valid.min(), valid.max()) if len(valid) else [None] * 4),
        ))
    return pd.DataFrame(rows, columns=SCORE_COLUMNS)
