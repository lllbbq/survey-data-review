"""The answers of a survey as its codebook reads them. The imported answers stay as they are."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from datetime import datetime
from functools import cached_property

import pandas as pd

from .answer_scales import number_in, plain
from .codebook import listed, read_value_codes, rows_of
from .i18n import Message
from .reading import Survey

CONTACT_DETAIL = re.compile(r"\S@\S+\.\S|\d(?:[\s().-]*\d){7,}")
MOST_OPTIONS = 60
FINDING_COLUMNS = ["資料列位置", "題目欄位", "檢查項目", "待複核原因"]
NOTICE_COLUMNS = ["題目欄位", "說明"]
# code for programs: (name of the check, what is wrong)
RULES = {
    "required_missing": ("必答欄位缺漏", "必答欄位沒有有效答案"),
    "option_or_range": ("選項／數值規格", "答案不符合題目字典設定的選項或數值範圍"),
    "attention_failed": ("注意力檢測題未通過", "答案與題目字典指定的注意力檢測答案不同，或未作答"),
}


def each(series: pd.Series, convert) -> pd.Series:
    """Apply a function once per distinct answer; surveys repeat few of them."""
    codes, uniques = pd.factorize(series.astype(object))
    results = [convert(value) for value in uniques]
    # The extra last entry is what code -1 (missing) points to.
    results.append(convert(None))
    lookup = pd.Series(results, dtype=object).to_numpy()
    return pd.Series(lookup[codes], index=series.index, dtype=object)


def to_number(series: pd.Series) -> pd.Series:
    """Parse numbers, including full-width digits; anything else becomes missing."""
    if pd.api.types.is_numeric_dtype(series.dtype):
        return pd.to_numeric(series, errors="coerce")
    text = each(series, lambda value: None if value is None else unicodedata.normalize("NFKC", str(value)).strip())
    numbers = pd.to_numeric(text, errors="coerce").astype(float)
    numbers = numbers.where(numbers.abs() != math.inf)
    present = numbers.dropna()
    if present.mod(1).eq(0).all() and present.abs().lt(2**53).all():
        return numbers.astype("Int64")
    return numbers


def token(value: object, numeric: bool = False) -> tuple[str, object]:
    """Compare numeric answer codes numerically and other answers as text."""
    text = "" if pd.isna(value) else str(value).strip()
    if not text:
        return ("missing", "")
    if numeric:
        text = unicodedata.normalize("NFKC", text)
    if numeric or isinstance(value, (int, float)):
        try:
            number = float(text)
            if math.isfinite(number):
                return ("number", number)
        except ValueError:
            pass
    return ("text", text)


def split_choices(value: object, separator: str, allowed: set[str] | None = None) -> list[str]:
    """Split one multi-select answer. A listed option may itself contain the separator."""
    pieces = str(value).split(separator)
    chosen: list[str] = []
    start = 0
    while start < len(pieces):
        end = start + 1
        for stop in range(len(pieces), start + 1, -1):
            if allowed and separator.join(pieces[start:stop]).strip() in allowed:
                end = stop
                break
        chosen.append(separator.join(pieces[start:end]).strip())
        start = end
    return list(dict.fromkeys(part for part in chosen if part))


class Answers:
    """One survey under one codebook. Every step is calculated once and then shared."""

    def __init__(self, survey: Survey, codebook: pd.DataFrame | None = None) -> None:
        self.survey, self.codebook = survey, codebook
        self.specs = rows_of(codebook)
        self._done: dict[tuple[str, str], pd.Series] = {}

    def _once(self, step: str, item: str, make) -> pd.Series:
        if (step, item) not in self._done:
            self._done[step, item] = make(item)
        return self._done[step, item]

    # From imported answers to values

    @cached_property
    def coded(self) -> pd.DataFrame:
        """Answer wording replaced by its confirmed code; anything unknown stays as it is."""
        frame = self.survey.frame.copy()
        for item, spec in self.specs.items():
            if spec["value_codes"]:
                frame[item] = each(frame[item], _coder(spec))
        return frame

    @cached_property
    def prepared(self) -> pd.DataFrame:
        """Ready for analysis: missing codes are blank and declared numbers are numbers.

        Answers in a declared numeric item that are not numbers become missing here.
        They are still listed by ``findings``.
        """
        frame = self.coded.copy()
        for item, spec in self.specs.items():
            frame[item] = frame[item].mask(self.missing(item))
            if self.counts_as_number(spec):
                frame[item] = to_number(frame[item])
        return frame

    @staticmethod
    def counts_as_number(spec: dict[str, object] | None) -> bool:
        """Coded answers are numbers too, so 99 and 99.0 are the same missing code."""
        return bool(spec) and (spec["question_type"] == "numeric" or bool(spec["value_codes"]))

    def missing(self, item: str) -> pd.Series:
        """Blank answers and declared missing codes."""
        return self._once("missing", item, self._missing)

    def invalid(self, item: str) -> pd.Series:
        """Answers outside the options or the range that the codebook allows."""
        return self._once("invalid", item, self._invalid)

    def rating(self, item: str) -> pd.Series:
        """A rating item as valid numbers, turned around if it is reverse scored."""
        return self._once("rating", item, self._rating)

    def _missing(self, item: str) -> pd.Series:
        spec, series = self.specs.get(item), self.coded[item]
        blank = series.isna() | series.astype("string").str.strip().eq("").fillna(False).astype(bool)
        codes = listed(spec["missing_codes"]) if spec else []
        if not codes:
            return blank
        numeric = self.counts_as_number(spec) or pd.api.types.is_numeric_dtype(series.dtype)
        known = {token(code, numeric) for code in codes}
        return blank | each(series, lambda value: token(value, numeric) in known).astype(bool)

    def _invalid(self, item: str) -> pd.Series:
        spec, series = self.specs[item], self.coded[item]
        kind, present = spec["question_type"], ~self.missing(item)
        numeric = self.counts_as_number(spec) or pd.api.types.is_numeric_dtype(series.dtype)
        wrong = pd.Series(False, index=series.index)
        if self.counts_as_number(spec):
            wrong |= to_number(series).isna()
        if allowed := listed(spec["allowed_values"]):
            known, separator = {token(value, numeric) for value in allowed}, str(spec["multi_select_separator"])

            def fits(value: object) -> bool:
                if kind != "multi_select":
                    return token(value, numeric) in known
                chosen = split_choices(value, separator, set(allowed))
                return bool(chosen) and all(token(part, numeric) in known for part in chosen)

            wrong |= ~each(series, fits).astype(bool)
        if kind == "numeric":
            numbers = to_number(series).astype(float)
            wrong |= numbers.lt(-math.inf if spec["min_value"] is None else spec["min_value"])
            wrong |= numbers.gt(math.inf if spec["max_value"] is None else spec["max_value"])
        elif kind == "date" and spec["date_format"]:
            wrong |= ~each(series, lambda value: _is_date(value, str(spec["date_format"]))).astype(bool)
        return present & wrong

    def _rating(self, item: str) -> pd.Series:
        spec = self.specs[item]
        values = to_number(self.coded[item]).astype(float).mask(self.missing(item) | self.invalid(item))
        if spec["reverse_scored"]:
            values = float(spec["min_value"]) + float(spec["max_value"]) - values
        return values

    # Several choices in one answer

    @cached_property
    def choices(self) -> dict[str, list[tuple[str, pd.Series]]]:
        """Each multi-select item as 0/1 variables, one per option.

        Options come from ``allowed_values``, or else from answers that occur more than once,
        so that no single respondent's own words become a variable. Everything else is counted
        in one last variable whose option is an empty string. A blank answer stays blank: the
        file cannot show whether the respondent skipped the item or chose nothing.
        """
        found = {}
        for item, spec in self.specs.items():
            split = spec["question_type"] == "multi_select" and spec["multi_select_separator"]
            if split and (columns := self._split(item, spec)):
                found[item] = columns
        return found

    def _split(self, item: str, spec: dict[str, object]) -> list[tuple[str, pd.Series]]:
        options, separator = listed(spec["allowed_values"]), str(spec["multi_select_separator"])
        given = self.survey.frame[item][~self.missing(item)]
        chosen = each(given, lambda value: set(split_choices(value, separator, set(options)))) if len(given) else given
        if not options:
            options = _shared_options(Counter(part for parts in chosen for part in parts))
        if not options:
            return []
        known = set(options)

        def marks(test) -> pd.Series:
            return chosen.map(lambda parts: int(test(parts))).reindex(self.survey.frame.index).astype("Int64")

        columns = [(option, marks(lambda parts, option=option: option in parts)) for option in options]
        rest = marks(lambda parts: bool(parts - known))
        return [*columns, ("", rest)] if rest.eq(1).any() else columns

    # What to tell the researcher

    @cached_property
    def findings(self) -> pd.DataFrame:
        """Rows and rule names, without copying any answer. The last column is for programs."""
        rows, numbers = [], self.survey.row_numbers
        for item, spec in self.specs.items():
            broken = {"option_or_range": self.invalid(item)}
            if spec["required"]:
                broken = {"required_missing": self.missing(item), **broken}
            if expected := listed(spec["attention_answer"]):
                series = self.coded[item]
                numeric = spec["question_type"] == "numeric" or pd.api.types.is_numeric_dtype(series.dtype)
                known = {token(value, numeric) for value in expected}
                passed = each(series, lambda value: token(value, numeric) in known).astype(bool)
                broken["attention_failed"] = self.missing(item) | ~passed
            for code, mask in broken.items():
                rows += [(row, item, *RULES[code], code) for row, hit in zip(numbers, mask) if hit]
        return pd.DataFrame(rows, columns=[*FINDING_COLUMNS, "rule"])

    def notices(self, items: list[str]) -> pd.DataFrame:
        """Explain items whose stray text changes how they are analyzed."""
        rows = []
        for item in items:
            series, spec = self.coded[item], self.specs.get(item)
            if pd.api.types.is_numeric_dtype(series.dtype) or (spec and spec["question_type"] != "numeric"):
                continue
            present = series[~self.missing(item)]
            if present.empty:
                continue
            numbers = int(to_number(present).notna().sum())
            if note := _notice(present, numbers, len(present) - numbers, declared=spec is not None):
                rows.append((item, note))
        return pd.DataFrame(rows, columns=NOTICE_COLUMNS, dtype=object)


def _notice(present: pd.Series, numbers: int, other: int, declared: bool) -> Message | None:
    if declared:
        return Message(
            "有 {count} 個答案無法轉成數字，統計時視為缺失；位置列在題目字典檢查明細。", count=other
        ) if other else None
    if other:
        return Message(
            "{total} 個答案中有 {numbers} 個是數字、{other} 個不是，因此整題以文字處理，沒有平均數，也不會進入 AMOS 檔。"
            "若這是數值題，請在題目字典設 question_type=numeric，並把非數字代碼填入 missing_codes。",
            total=len(present), numbers=numbers, other=other,
        ) if numbers / len(present) >= 0.5 else None
    if present.astype(str).str.strip().str.match(r"^[+-]?(0\d|\d{16})").any():
        return None
    return Message(
        "答案都是數字，但以文字格式儲存（例如全形數字），因此整題以文字處理。若這是數值題，請在題目字典設 question_type=numeric。"
    )


def _coder(spec: dict[str, object]):
    """Turn one answer into its code. Answers that already are codes are accepted too."""
    from_number = spec["value_codes"] == "#"
    codes = {} if from_number else read_value_codes(spec["value_codes"])
    lookup = {plain(label): code for label, code in codes.items() if label != "*"}
    numbers = set(codes.values())
    missing = {plain(part) for part in listed(spec["missing_codes"])}
    missing_numbers = {token(part, True) for part in missing}

    def convert(value: object) -> object:
        word = "" if value is None else plain(value)
        if not word or word in missing:
            return value
        if token(value, True) in missing_numbers and token(value, True)[0] == "number":
            return value
        if word in lookup:
            return lookup[word]
        if from_number:
            written = number_in(value)
            return value if written is None else float(written)
        kind, number = token(word, True)
        return number if kind == "number" and number in numbers else codes.get("*", value)

    return convert


def _is_date(value: object, layout: str) -> bool:
    try:
        datetime.strptime(str(value).strip(), layout)
    except ValueError:
        return False
    return True


def _shared_options(counts: Counter) -> list[str]:
    """Options that occur more than once: codes in numeric order, words by frequency."""
    shared = [part for part, count in counts.items() if count > 1 and not CONTACT_DETAIL.search(part)]
    if len(shared) > MOST_OPTIONS:
        return []
    codes = {part: token(part, True) for part in shared}
    numeric = all(kind == "number" for kind, _ in codes.values())
    return sorted(shared, key=lambda part: (codes[part][1] if numeric else -counts[part], part))


def value_labels(specs: dict[str, dict[str, object]]) -> dict[str, dict[object, str]]:
    """Labels for coded items. The first wording listed for a code names it."""
    found: dict[str, dict[object, str]] = {}
    for item, spec in specs.items():
        if spec["value_codes"] and spec["value_codes"] != "#":
            labels: dict[object, str] = {}
            for label, code in read_value_codes(spec["value_codes"]).items():
                labels.setdefault(code, "…" if label == "*" else label)
            found[item] = dict(sorted(labels.items()))
    return found
