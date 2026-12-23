"""Read questionnaire exports from memory. The source file is never changed."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from charset_normalizer import from_bytes

from .i18n import Problem

SOURCE_ROW = "source_row"
TEXT_FILES = {".csv", ".tsv", ".txt"}
SHEET_ENGINES = {
    ".xlsx": "openpyxl", ".xlsm": "openpyxl", ".xls": "xlrd", ".xlsb": "pyxlsb", ".ods": "odf",
}
JSON_FILES = {".json", ".jsonl"}
STATISTICS_READERS = {
    ".sav": "read_sav", ".zsav": "read_sav", ".por": "read_por", ".dta": "read_dta",
    ".sas7bdat": "read_sas7bdat", ".xpt": "read_xport",
}
EXTENSIONS = [
    name.lstrip(".") for name in
    (".csv", ".tsv", ".txt", *SHEET_ENGINES, *STATISTICS_READERS, *JSON_FILES)
]
# Import settings are spelled the same on the page, on the command line, and in run_config.json.
ENCODINGS = (
    "auto", "utf-8", "utf-8-sig", "utf-16", "cp949", "euc-kr", "gb18030", "big5", "shift-jis",
    "windows-1252", "latin-1",
)
DELIMITERS = {"auto": None, "comma": ",", "tab": "\t", "semicolon": ";", "pipe": "|"}
THOUSANDS = {"none": None, "comma": ",", "period": ".", "space": " "}
UNREADABLE = "無法讀取這個檔案。請確認檔案未損壞、沒有密碼，且副檔名正確。"
GENERIC_SUBHEADERS = {"response", "open-ended response"}

# An answer can be long, such as a signature stored as text.
csv.field_size_limit(10_000_000)


@dataclass
class ImportOptions:
    sheet: str | None = None
    encoding: str = "auto"
    delimiter: str = "auto"
    header_row: int = 1
    header_rows: int = 1
    decimal_mark: str = "."
    thousands_mark: str = "none"


@dataclass
class Survey:
    name: str
    frame: pd.DataFrame
    options: ImportOptions = field(default_factory=ImportOptions)
    encoding: str | None = None
    labels: dict[str, str] = field(default_factory=dict)
    value_labels: dict[str, dict[object, str]] = field(default_factory=dict)
    second_header_likely: bool = False
    # The text of columns whose numbers were read with a decimal comma or a thousands mark. An item
    # that turns out to be no number, such as "1,3" for two choices, gets its text back.
    written: dict[str, pd.Series] = field(default_factory=dict)

    @property
    def extension(self) -> str:
        return extension_of(self.name)

    @property
    def is_sheet(self) -> bool:
        """Row numbers refer to spreadsheet rows, not record numbers."""
        return self.extension in TEXT_FILES or self.extension in SHEET_ENGINES

    @property
    def row_numbers(self) -> list[int]:
        """Row numbers as shown when the source is opened in a spreadsheet."""
        return [int(value) for value in self.frame.index]


def extension_of(name: str) -> str:
    return Path(name).suffix.lower()


def is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(series.dtype)


def read_survey(name: str, content: bytes, options: ImportOptions | None = None) -> Survey:
    """Read any supported file. The index of the frame holds the row numbers of the source."""
    options, extension = options or ImportOptions(), extension_of(name)
    survey = Survey(Path(name).name, pd.DataFrame(), options)
    if extension in TEXT_FILES:
        rows, survey.encoding = _text_rows(content, extension, options)
        marks = options.decimal_mark, THOUSANDS[options.thousands_mark]
        _fill(survey, rows, lambda frame: _numbers_in_text(frame.astype("string"), *marks, survey.written))
    elif extension in SHEET_ENGINES:
        rows = _sheet_rows(content, extension, options.sheet)
        _fill(survey, rows, lambda frame: _tidy(_numbers_in_text(frame.infer_objects())))
    elif extension in JSON_FILES:
        survey.frame, survey.encoding = _json_frame(content, extension), "utf-8"
    elif extension in STATISTICS_READERS:
        survey.frame, survey.labels, survey.value_labels = _statistics_frame(content, extension)
    else:
        raise Problem("尚未支援 {extension} 格式。", extension=extension or "無副檔名")
    if not survey.is_sheet:
        survey.frame.index = pd.RangeIndex(1, len(survey.frame) + 1)
    survey.frame.index.name = SOURCE_ROW
    survey.frame = _without_blanks(survey.frame)
    return survey


def list_sheets(name: str, content: bytes) -> list[str]:
    engine = SHEET_ENGINES.get(extension_of(name))
    if not engine:
        return []
    try:
        return pd.ExcelFile(io.BytesIO(content), engine=engine).sheet_names
    except Exception as exc:
        raise Problem(UNREADABLE) from exc


# Tables made of rows


Rows = list[tuple[int, list[object]]]


def _text_rows(content: bytes, extension: str, options: ImportOptions) -> tuple[Rows, str]:
    text, encoding = _decode(content, options.encoding)
    mark = DELIMITERS[options.delimiter] or ("\t" if extension == ".tsv" else _delimiter(text, options))
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=mark)
        rows = [(number, list(values)) for number, values in enumerate(reader, start=1) if values]
    except csv.Error as exc:
        raise Problem("文字檔欄位格式不一致。請在匯入設定確認欄位分隔符號。") from exc
    return rows, encoding


def _decode(content: bytes, chosen: str) -> tuple[str, str]:
    if chosen != "auto":
        candidates = [chosen]
    elif b"\x00" not in content and _decodes(content, "utf_8"):
        # Text that decodes as UTF-8 is UTF-8; guessing first can garble short files.
        candidates = ["utf_8"]
    else:
        guess = from_bytes(content).best()
        candidates = [guess.encoding] if guess and guess.encoding else []
        candidates += ["utf_8", "utf_16", "cp949", "euc_kr", "gb18030", "big5", "shift_jis", "cp1252"]
    for encoding in candidates:
        if _decodes(content, encoding):
            return content.decode(encoding).lstrip("\ufeff"), encoding
    raise Problem("無法解碼這個文字檔。請在匯入設定選擇正確編碼，或先另存為 UTF-8。")


def _decodes(content: bytes, encoding: str) -> bool:
    try:
        content.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return False
    return True


def _delimiter(text: str, options: ImportOptions) -> str:
    """The mark that splits the records most evenly, and none of them wider than the header."""
    best, score = ",", (0.0, 0)
    for mark in ",\t;|":
        try:
            rows = list(csv.reader(io.StringIO(text[:200_000], newline=""), delimiter=mark))
        except csv.Error:
            continue
        if len(text) > 200_000:
            # The last record may be cut off.
            rows.pop()
        start = options.header_row - 1 + options.header_rows
        width = max(map(len, rows[options.header_row - 1:start]), default=0)
        body = [row for row in rows[start:] if row]
        if width < 2 or any(any(map(str.strip, row[width:])) for row in body):
            continue
        found = (sum(len(row) == width for row in body) / max(1, len(body)), width)
        if found > score:
            best, score = mark, found
    return best


def _sheet_rows(content: bytes, extension: str, sheet: str | None) -> Rows:
    try:
        raw = pd.read_excel(
            io.BytesIO(content), sheet_name=0 if sheet is None else sheet, engine=SHEET_ENGINES[extension],
            header=None, dtype=object, keep_default_na=False, na_values=[""],
        )
    except ImportError as exc:
        raise Problem("讀取 {extension} 需要額外套件；請依 requirements.txt 安裝相依套件。", extension=extension) from exc
    except Exception as exc:
        raise Problem(UNREADABLE) from exc
    return [(number, list(values)) for number, values in enumerate(raw.itertuples(index=False, name=None), start=1)]


def _fill(survey: Survey, rows: Rows, convert) -> None:
    """Find the header, name the columns, and put the records into the survey."""
    options, by_number = survey.options, dict(rows)
    first = by_number.get(options.header_row, [])
    if all(map(_is_blank, first)):
        raise Problem("第 {row} 列是空白或不存在，請重新指定欄位名稱所在列。", row=options.header_row)
    # Qualtrics writes names, then the question text, then {"ImportId": ...}.
    qualtrics = any("ImportId" in str(value) for value in by_number.get(options.header_row + 2, []))
    header_rows = 3 if qualtrics else options.header_rows
    last = options.header_row + header_rows - 1
    second = by_number.get(last, []) if header_rows == 2 else []
    body = [(number, values) for number, values in rows if number > last]
    width = max(len(first), len(second))
    for number, values in body:
        if len(values) > width and not all(map(_is_blank, values[width:])):
            raise Problem("第 {row} 列的欄位比欄名列多。請確認分隔符號與欄位名稱所在列是否正確。", row=number)

    first, second = _even(first, width), _even(second, width)
    table = [_even(values, width) for _, values in body]
    columns = list(zip(*table)) if table else [()] * width
    # A column without a name and without answers is only a trailing separator.
    keep = [
        place for place in range(width)
        if first[place] is not None or second[place] is not None or any(value is not None for value in columns[place])
    ]
    names = dict(zip(_names([first[place] for place in keep], [second[place] for place in keep]), keep))
    index = pd.Index([number for number, _ in body], dtype="int64")
    survey.frame = convert(pd.DataFrame(
        {name: pd.Series(columns[place], index=index, dtype=object) for name, place in names.items()}, index=index,
    ))
    if qualtrics:
        questions = _even(by_number.get(options.header_row + 1, []), width)
        survey.labels = {
            name: clean_name(questions[place]) for name, place in names.items() if questions[place] is not None
        }
    if header_rows == 1 and table:
        survey.second_header_likely = _looks_like_a_header(first, table[0], keep)


def _even(values: list[object], width: int) -> list[object]:
    """The first cells, with blanks as None, filled up to the width of the table."""
    return [None if _is_blank(value) else value for value in values[:width]] + [None] * (width - len(values))


def _looks_like_a_header(header: list[object], record: list[object], keep: list[int]) -> bool:
    """The first record names what the header leaves open, and has nothing in the first column."""
    unnamed = [place for place in keep if header[place] is None]
    filled = sum(record[place] is not None for place in unnamed)
    return bool(unnamed) and record[keep[0]] is None and filled >= len(unnamed) / 2


def _is_blank(value: object) -> bool:
    if isinstance(value, str):
        return not value.strip()
    return value is None or bool(pd.isna(value))


def clean_name(value: object) -> str:
    """Drop blanks and invisible marks around a name; a codebook could never match them."""
    return str(value).strip(" \t\r\n\u00a0\u3000\u200b\ufeff")


def _names(header: list[object], subheader: list[object] = ()) -> list[str]:
    """Build unique names; a second header row is joined to the question above it."""
    subheader = subheader if any(not _is_blank(value) for value in subheader) else ()
    names: list[str] = []
    question = ""
    for place, value in enumerate(header):
        name = "" if _is_blank(value) else clean_name(value)
        if subheader:
            question = name or question
            detail = "" if _is_blank(subheader[place]) else str(subheader[place]).strip()
            if not detail or detail.casefold() in GENERIC_SUBHEADERS:
                name = question
            else:
                name = f"{question} - {detail}" if question else detail
        names.append(name or f"Unnamed: {place}")
    used: set[str] = set()
    unique: list[str] = []
    for name in names:
        candidate, suffix = name, 0
        while candidate in used:
            suffix += 1
            candidate = f"{name}.{suffix}"
        used.add(candidate)
        unique.append(candidate)
    return unique


# Values


def _numbers_in_text(
    frame: pd.DataFrame, decimal_mark: str = ".", thousands_mark: str | None = None,
    written: dict[str, pd.Series] | None = None,
) -> pd.DataFrame:
    """Turn text columns into numbers where nothing is lost, such as the zero in 007."""
    converted = frame.copy()
    marks = decimal_mark, None if thousands_mark == decimal_mark else thousands_mark
    for column in converted.columns:
        series = converted[column]
        if not (pd.api.types.is_object_dtype(series.dtype) or isinstance(series.dtype, pd.StringDtype)):
            continue
        raw = series.astype("string").str.strip()
        tokens = raw[raw.notna() & raw.ne("")]
        plain, usable = _plain_numbers(tokens, *marks)
        if usable.empty or not usable.any():
            continue
        if usable.all():
            converted[column] = pd.to_numeric(plain.reindex(raw.index), errors="coerce")
        elif marks != (".", None) and usable.mean() >= 0.5:
            # Keep stray text, but give numeric answers a mark that every tool reads.
            converted.loc[usable[usable].index, column] = plain[usable]
        else:
            continue
        if written is not None and plain[usable].ne(tokens[usable]).any():
            written[column] = series
    return converted


def _plain_numbers(tokens: pd.Series, decimal_mark: str, thousands_mark: str | None) -> tuple[pd.Series, pd.Series]:
    """The answers with a decimal point only, and which of them are quantities."""
    plain = tokens
    if thousands_mark:
        plain = plain.str.replace(thousands_mark, "", regex=False)
    if decimal_mark != ".":
        plain = plain.str.replace(decimal_mark, ".", regex=False)
        # Three numbers in one answer are several choices, so none in this column is a decimal number.
        if tokens.str.fullmatch(rf"\d+(?:{re.escape(decimal_mark)}\s?\d+){{2,}}").any():
            return tokens, pd.Series(False, index=tokens.index)
    numbers = pd.to_numeric(plain, errors="coerce")
    if thousands_mark or decimal_mark != ".":
        numbers = numbers.where(tokens.str.fullmatch(_number_pattern(decimal_mark, thousands_mark)))
    # Neither 007, a class called 1E2, nor a long ID is a quantity, and "inf" is a word.
    named = tokens.str.match(r"^(?:[+-]?0\d+|\d+[eE]\d+|[+-]?\d{16,})$")
    return plain, numbers.notna() & ~named & numbers.astype(float).abs().ne(math.inf)


def _number_pattern(decimal_mark: str, thousands_mark: str | None) -> str:
    """Numbers with these marks. A thousands mark needs groups, so 1,3 is not thirteen."""
    whole, point = r"\d+", re.escape(decimal_mark)
    if thousands_mark:
        group = re.escape(thousands_mark)
        whole = rf"(?:\d{{1,3}}(?:{group}\d{{2,3}})*{group}\d{{3}}|\d+)"
    if thousands_mark != "." and decimal_mark != ".":
        # Some columns of the same file may use a point.
        point = rf"[{point}.]"
    return rf"[+-]?(?:{whole}(?:{point}\d*)?|{point}\d+)(?:[eE][+-]?\d+)?"


def _tidy(frame: pd.DataFrame) -> pd.DataFrame:
    """Store whole numbers as integers and true/false as words, as a CSV import would."""
    for column in frame.columns:
        series = frame[column]
        if pd.api.types.is_bool_dtype(series.dtype):
            frame[column] = series.map(str).astype("string")
        elif pd.api.types.is_float_dtype(series.dtype):
            present = series.dropna()
            if len(present) and present.mod(1).eq(0).all() and present.abs().lt(2**53).all():
                frame[column] = series.astype("Int64")
        elif pd.api.types.is_object_dtype(series.dtype):
            frame[column] = series.map(lambda value: str(value) if isinstance(value, bool) else value)
    return frame


def _without_blanks(frame: pd.DataFrame) -> pd.DataFrame:
    """Treat cells containing only whitespace as missing without changing answers."""
    for column in frame.columns:
        series = frame[column]
        if isinstance(series.dtype, pd.StringDtype):
            blank = series.str.strip().eq("").fillna(False).astype(bool)
        elif pd.api.types.is_object_dtype(series.dtype):
            blank = series.map(lambda value: isinstance(value, str) and not value.strip()).astype(bool)
        else:
            continue
        if blank.any():
            frame[column] = series.mask(blank, pd.NA)
    return frame


# Files that are not tables of text


def _json_frame(content: bytes, extension: str) -> pd.DataFrame:
    def flat(value: object) -> object:
        """A list is several choices; other nested values are kept as text."""
        if isinstance(value, list) and not any(isinstance(item, (list, dict)) for item in value):
            return ";".join(str(item) for item in value if item is not None) or None
        return json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value

    try:
        frame = pd.read_json(
            io.BytesIO(content), lines=extension == ".jsonl", encoding="utf-8", dtype=False, convert_dates=False,
        )
    except (ValueError, UnicodeDecodeError) as exc:
        raise Problem("無法讀取 JSON。請使用 UTF-8 編碼，並確認內容是表格列或 JSON Lines。") from exc
    frame.columns = _names(list(frame.columns))
    for column in frame.columns:
        frame[column] = frame[column].map(flat)
    return _tidy(_numbers_in_text(frame))


def _statistics_frame(content: bytes, extension: str) -> tuple[pd.DataFrame, dict, dict]:
    try:
        import pyreadstat
    except ImportError as exc:
        raise Problem("讀取 SPSS、Stata 或 SAS 檔需要 pyreadstat；請依 requirements.txt 安裝。") from exc
    try:
        frame, metadata = getattr(pyreadstat, STATISTICS_READERS[extension])(io.BytesIO(content))
    except Exception as exc:
        raise Problem(UNREADABLE) from exc
    labels = {
        str(name): str(label) for name, label in (metadata.column_names_to_labels or {}).items()
        if label is not None and str(label).strip()
    }
    value_labels = {
        str(name): {value: str(label) for value, label in pairs.items()}
        for name, pairs in (metadata.variable_value_labels or {}).items()
    }
    return _tidy(frame), labels, value_labels
