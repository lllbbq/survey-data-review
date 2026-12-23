"""Read and check the codebook: what each item is and how its answers are coded."""

from __future__ import annotations

import io
import math
import re

import pandas as pd

from .answer_scales import plain
from .files import unmark
from .i18n import Problem

COLUMNS = (
    "variable", "question_text", "question_type", "required", "allowed_values", "multi_select_separator",
    "date_format", "min_value", "max_value", "missing_codes", "scale_name", "reverse_scored",
    "attention_answer", "value_codes", "short_name",
)
QUESTION_TYPES = {"numeric", "categorical", "single_select", "multi_select", "text", "date"}
# The numbers of these stand for categories, so their mean says nothing.
CATEGORIES = {"single_select", "categorical"}
TEMPLATE = (",".join(COLUMNS) + "\n").encode("utf-8-sig")
SHORT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,27}")
# Words that SPSS, R, Python, or MATLAB keep for themselves.
RESERVED = {
    "all", "and", "by", "eq", "ge", "gt", "le", "lt", "ne", "not", "or", "to", "with",
    "if", "else", "for", "while", "function", "next", "break", "in", "true", "false", "null",
    "na", "nan", "inf", "end", "case", "catch", "classdef", "continue", "elseif", "global",
    "otherwise", "parfor", "persistent", "return", "spmd", "switch", "try", "repeat", "none",
    "def", "class", "from", "import", "is", "lambda", "pass", "raise", "yield", "as", "del",
}
YES = {"true", "yes", "y", "1", "是", "需要", "必答"}
NO = {"", "false", "no", "n", "0", "否", "不需要", "選答"}


def usable_name(name: str) -> bool:
    return bool(SHORT_NAME.fullmatch(name)) and name.casefold() not in RESERVED


def shown(value: float) -> str:
    """A number as a person would write it, with every digit."""
    return f"{value:.15g}"


def listed(text: object) -> list[str]:
    """The parts of ``a|b|c``, each once."""
    return list(dict.fromkeys(part.strip() for part in str(text or "").split("|") if part.strip()))


def read_value_codes(text: object) -> dict[str, float]:
    """Read ``label=code|label=code``. ``*`` stands for any other answer."""
    codes: dict[str, float] = {}
    for part in str(text or "").split("|"):
        if part.strip():
            label, _, number = part.rpartition("=")
            codes[label.strip()] = float(number)
    return codes


def rows_of(codebook: pd.DataFrame | None) -> dict[str, dict[str, object]]:
    """The codebook as one plain record per variable."""
    return {} if codebook is None else {str(row["variable"]): row for row in codebook.to_dict("records")}


def parse_codebook(content: bytes, data_columns: list[str] | None = None) -> pd.DataFrame:
    """Read a CSV codebook with stable English field names, and check every row."""
    raw = _read(content, data_columns)
    if raw.empty:
        return raw
    names = raw["variable"]
    if repeated := names[names.duplicated()].drop_duplicates().tolist():
        raise Problem("題目字典有重複欄位：{columns}", columns=", ".join(repeated))
    if data_columns is not None:
        known = {str(column) for column in data_columns}
        if unknown := [name for name in names if name not in known]:
            raise Problem("題目字典欄位不存在於資料檔：{columns}", columns=", ".join(unknown))
    rows = [_check_row(row) for row in raw.to_dict("records")]
    short = [str(row["short_name"]).casefold() for row in rows if row["short_name"]]
    if len(set(short)) != len(short):
        raise Problem("題目字典的 short_name 不可重複（不分大小寫）。")
    book = pd.DataFrame(rows, columns=list(COLUMNS))
    for name in ("min_value", "max_value"):
        # Without this, pandas turns a missing bound into a number (NaN) as soon as another row has one.
        book[name] = pd.Series([row[name] for row in rows], dtype=object)
    return book


def _read(content: bytes, data_columns: list[str] | None) -> pd.DataFrame:
    if not content:
        raise Problem("題目字典檔是空的。")
    try:
        raw = pd.read_csv(io.StringIO(_decode(content, data_columns)), dtype="string", keep_default_na=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise Problem("題目字典必須是內容完整的 UTF-8 CSV 檔。") from exc
    raw.columns = [str(column).strip() for column in raw.columns]
    if "variable" not in raw.columns:
        raise Problem("題目字典缺少必要欄位：variable。請保留英文欄名。")
    if unknown := [column for column in raw.columns if column not in COLUMNS]:
        raise Problem("題目字典含有不支援的欄位：{columns}", columns=", ".join(unknown))
    raw = raw.reindex(columns=list(COLUMNS), fill_value="").fillna("")
    raw = raw.apply(lambda column: column.str.strip().map(unmark).astype("string"))
    # Fully empty lines are ignored, and a header alone is an empty codebook.
    named = raw["variable"].ne("")
    if raw.loc[~named].ne("").any().any():
        raise Problem("題目字典有資料列未填 variable，請補上欄位名稱或刪除該列。")
    return raw.loc[named].reset_index(drop=True)


def _decode(content: bytes, data_columns: list[str] | None) -> str:
    """UTF-8, or an older East Asian encoding if its item names then match the data."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    names = {str(column) for column in data_columns or [] if not str(column).isascii()}
    for encoding in ("utf-16", "cp949", "cp950", "gb18030", "shift_jis"):
        try:
            text = content.decode(encoding)
            first = pd.read_csv(io.StringIO(text), dtype="string", keep_default_na=False)
        except (UnicodeError, ValueError):
            continue
        if "variable" in first and names & set(first["variable"].str.strip().map(unmark)):
            return text
    raise Problem("題目字典必須是 UTF-8 編碼的 CSV 檔。在 Excel 另存時請選「CSV UTF-8」。")


def _check_row(row: dict[str, object]) -> dict[str, object]:
    variable = str(row["variable"])

    def need(condition: object, text: str, **values: object) -> None:
        if not condition:
            raise Problem(text, variable=variable, **values)

    kind = str(row["question_type"]).casefold() or "text"
    need(
        kind in QUESTION_TYPES,
        "{variable} 的 question_type 不支援：{kind}。請使用 numeric、categorical、single_select、multi_select、text 或 date。",
        kind=row["question_type"],
    )
    row["question_type"] = kind
    for field in ("required", "reverse_scored"):
        word = str(row[field]).casefold()
        need(word in YES | NO, "{variable} 的 {field} 欄位只接受 true/false、yes/no、1/0 或 是/否。", field=field)
        row[field] = word in YES
    need(
        kind != "multi_select" or row["multi_select_separator"] or not row["allowed_values"],
        "{variable} 是多選題且設定了 allowed_values，請在 multi_select_separator 填入原始匯出資料使用的分隔符號。",
    )
    for field in ("min_value", "max_value"):
        try:
            row[field] = float(str(row[field])) if row[field] else None
        except ValueError:
            need(False, "{variable} 的 {field} 必須是使用句點小數的數字。", field=field)
        need(row[field] is None or math.isfinite(row[field]), "{variable} 的 {field} 必須是有限數字。", field=field)
    bounds = [row["min_value"], row["max_value"]]
    need(None in bounds or bounds[0] <= bounds[1], "{variable} 的 min_value 不可大於 max_value。")
    need(bounds == [None, None] or kind == "numeric", "{variable} 設定數值範圍時，question_type 必須是 numeric。")
    need(
        not row["reverse_scored"] or (row["scale_name"] and None not in bounds and kind == "numeric"),
        "{variable} 設定 reverse_scored 時，需同時提供量表名稱、數值型態及 min_value/max_value。",
    )
    if row["value_codes"]:
        _check_value_codes(row, need)
    need(
        not row["short_name"] or usable_name(str(row["short_name"])),
        "{variable} 的 short_name 只能用英文字母開頭的英數字和底線，最多 28 個字元，且不可是軟體保留字。",
    )
    return row


def _check_value_codes(row: dict[str, object], need) -> None:
    text, kind = str(row["value_codes"]), row["question_type"]
    need(
        kind == "numeric" or kind in CATEGORIES,
        "{variable} 設定 value_codes 時，question_type 必須是 numeric、single_select 或 categorical。",
    )
    if text == "#":
        return
    try:
        codes = read_value_codes(text)
    except ValueError:
        codes = {}
    lookup = {plain(label): code for label, code in codes.items()}
    need(
        codes and all(codes) and all(map(math.isfinite, codes.values()))
        and len(lookup) == sum(bool(part.strip()) for part in text.split("|"))
        and not ("*" in codes and kind == "numeric"),
        "{variable} 的 value_codes 格式應為「選項文字=數字|選項文字=數字」，且選項不可重複。",
    )
    low = -math.inf if row["min_value"] is None else row["min_value"]
    high = math.inf if row["max_value"] is None else row["max_value"]
    need(
        all(low <= code <= high for code in codes.values()),
        "{variable} 的 value_codes 有數字超出 min_value/max_value。",
    )
    # Allowed options may be given as wording; from here on they are codes.
    row["allowed_values"] = "|".join(dict.fromkeys(
        shown(lookup[plain(part)]) if plain(part) in lookup else part for part in listed(row["allowed_values"])
    ))
