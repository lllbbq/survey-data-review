"""Check a finished package by reading it back and calculating everything again.

This module deliberately shares no conversion or scoring code with the export. It works
from the files alone, with plain Python, so that one mistake cannot hide in both places.
Results name variables and counts, never answers.
"""

from __future__ import annotations

import csv
import html
import io
import json
import math
import re
import tempfile
import unicodedata
from collections import Counter
from functools import cache
from pathlib import Path

import pandas as pd

VERSION = 1
TOLERANCE = 1e-6
DATA_FILES = ("R", "Python", "SPSS", "MATLAB")
# These hold the design of the study, which is no answer of a respondent.
BY_THE_RESEARCHER = ("question_sources.csv", "research_model.md", "research_model.json", "review_settings.json")
NOT_CHECKED = (
    "The scripts for R, Python, SPSS, and MATLAB were not run.",
    "Whether the codebook, scales, and scores are right for the study is the researcher's decision.",
)


class Failure(Exception):
    """One check found a difference."""


def _table(content: bytes) -> tuple[list[str], list[list[str]]]:
    table = list(csv.reader(io.StringIO(content.decode("utf-8-sig"), newline="")))
    # A one-column file writes a blank answer as an empty line.
    return (table[0], [row or [""] for row in table[1:]]) if table else ([], [])


def _number(text: object) -> float | None:
    plain = unicodedata.normalize("NFKC", str(text)).strip()
    # Arabic, Persian, or Hindi digits count; Python's own 1_000 does not.
    plain = "".join(f"{unicodedata.digit(mark)}" if mark.isdecimal() else mark for mark in plain)
    try:
        value = float(plain.replace("\u066b", ".").replace("_", "?"))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def _variance(values: list[float]) -> float:
    middle = _mean(values)
    return math.fsum((value - middle) ** 2 for value in values) / (len(values) - 1)


def _same(left: float | None, right: float | None) -> bool:
    if left is None or right is None:
        return left is right
    return math.isclose(left, right, rel_tol=TOLERANCE, abs_tol=TOLERANCE)


def _unguard(text: str) -> str:
    return text[1:] if len(text) > 2 and re.match(r"'+[=+\-@\t\r]", text) else text


def _word(text: object) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(text)).split()).strip(" .。!").casefold()


def _written_score(word: str) -> float | None:
    """The number an answer starts with, such as "5점" or "5. agree", or ends with: "agree (5)"."""
    start = re.match(r"(\d{1,2})(?!\d)(.*)$", word)
    if start:
        after = start[2].lstrip(" .):-~〜–—")
        separated = after != start[2] and after and not after[0].isdecimal()
        if start[2].strip() in {"", "점", "分", "點", "点", "point", "points"} or separated:
            return float(start[1]) if int(start[1]) <= 11 else None
    end = re.search(r"\D\((\d{1,2})\)$", word)
    return float(end[1]) if end and int(end[1]) <= 11 else None


def _need(condition: bool, detail: str) -> None:
    if not condition:
        raise Failure(detail)


class _Package:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.tables: dict[bytes, tuple[list[str], list[list[str]]]] = {}
        self.ratings: dict[str, list[float | None]] = {}
        self.dictionary = self.records("variable_dictionary.csv")
        self.items = [row for row in self.dictionary if row["role"] == "item"]
        self.names = [row["analysis_variable"] for row in self.dictionary]
        self.numeric = {
            row["analysis_variable"] for row in self.dictionary if row["data_type"] == "numeric"
        }
        self.settings = json.loads(files["review_settings.json"])
        self.codebook = {
            _unguard(row["variable"]): {key: _unguard(text) for key, text in row.items()}
            for row in self.records("questionnaire_codebook.csv")
        }
        self.specs = {
            row["analysis_variable"]: self.codebook.get(_unguard(row["original_column_name"]))
            for row in self.items
        }
        self.imported = self.columns("analysis_data.csv")
        self.as_codes = {name for name, spec in self.specs.items() if spec and _holds_codes(spec, self.imported[name])}
        self.ready = self.columns("analysis_data_Python.csv")
        self.known: dict[tuple[str, str], tuple[str | float | None, bool]] = {}

    def rows(self, name: str) -> tuple[list[str], list[list[str]]]:
        """Header and rows of a CSV file. Several files hold the same bytes."""
        content = self.files[name]
        if content not in self.tables:
            self.tables[content] = _table(content)
        return self.tables[content]

    def records(self, name: str) -> list[dict[str, str]]:
        head, rows = self.rows(name)
        return [dict(zip(head, row)) for row in rows]

    def columns(self, name: str) -> dict[str, list[str]]:
        head, rows = self.rows(name)
        _need(all(len(row) == len(head) for row in rows), f"{name}: uneven rows")
        return {column: [row[place] for row in rows] for place, column in enumerate(head)}

    def expected(self, name: str, text: str) -> tuple[str | float | None, bool]:
        """What one imported answer should become, and whether it breaks a rule."""
        if (name, text) not in self.known:
            self.known[name, text] = self._expected(name, text)
        return self.known[name, text]

    def _expected(self, name: str, text: str) -> tuple[str | float | None, bool]:
        spec, text = self.specs[name], _unguard(text)
        numeric = name in self.numeric
        if not text.strip() or (spec and _means_no_answer(text, spec, numeric)):
            return None, False
        if spec is None or not (spec["question_type"] == "numeric" or spec["value_codes"]):
            return (_number(text) if numeric else text), False
        value = _coded(text, spec["value_codes"], name in self.as_codes)
        number = value if isinstance(value, float) else _number(value)
        if number is None:
            return None, True
        low, high = _number(spec["min_value"]), _number(spec["max_value"])
        allowed = {_number(part) for part in spec["allowed_values"].split("|") if part.strip()}
        too_low, too_high = low is not None and number < low, high is not None and number > high
        return number, too_low or too_high or bool(allowed and number not in allowed)


def _means_no_answer(text: str, spec: dict[str, str], numeric: bool) -> bool:
    by_value, number = numeric or spec["question_type"] == "numeric" or bool(spec["value_codes"]), _number(text)
    for blank in (part.strip() for part in spec["missing_codes"].split("|") if part.strip()):
        if text.strip() == blank or (spec["value_codes"] and _word(text) == _word(blank)):
            return True
        if by_value and number is not None and _number(blank) == number:
            return True
    return False


def _code_table(codes: str) -> dict[str, float]:
    pairs = [part.rpartition("=") for part in codes.split("|") if part.strip()]
    return {_word(label): float(code) for label, _, code in pairs}


def _holds_codes(spec: dict[str, str], texts: list[str]) -> bool:
    """Whether answers such as 1 are codes, although another option is worded "1".

    Some answer must be possible only as a code, and none only as a wording.
    """
    if spec["value_codes"] in {"", "#"}:
        return False
    table = _code_table(spec["value_codes"])
    known = {word: _number(word) in table.values() for word in table if word != "*"}
    if not any(fits and _number(word) != table[word] for word, fits in known.items()):
        return False
    given = {_word(_unguard(text)) for text in set(texts) if text.strip() and not _means_no_answer(_unguard(text), spec, True)}
    if any(not known.get(word, True) for word in given):
        return False
    return any(word not in known and _number(word) in table.values() for word in given)


def _coded(text: str, codes: str, as_codes: bool = False) -> str | float:
    """The score that the codebook gives this wording, or the text itself."""
    word, number = _word(text), _number(text)
    if not codes:
        return text
    if codes == "#":
        written = _written_score(word)
        return text if written is None else written
    table = _code_table(codes)
    is_code = number is not None and number in table.values()
    if word in table and word != "*" and not (as_codes and is_code):
        return table[word]
    if is_code:
        return number
    return table.get("*", text)


def _files_present(package: _Package, _source: pd.DataFrame | None) -> str:
    wanted = {f"analysis_data_{name}.csv" for name in DATA_FILES} | {
        "analysis_data.csv", "analysis_data.sav", "analysis_data_AMOS.csv",
        "transformation_log.csv", "scale_scores.csv", "survey_data_report.html",
    }
    missing = sorted(wanted - set(package.files))
    _need(not missing, "missing: " + ", ".join(missing))
    return f"{len(package.files)} files"


def _read_sav(content: bytes):
    import pyreadstat

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "data.sav"
        path.write_bytes(content)
        return pyreadstat.read_sav(str(path))


def _row_counts(package: _Package, source: pd.DataFrame | None) -> str:
    counts = {"analysis_data.csv": len(next(iter(package.imported.values()), []))}
    for name in DATA_FILES:
        counts[f"analysis_data_{name}.csv"] = len(package.rows(f"analysis_data_{name}.csv")[1])
    counts["analysis_data.sav"] = len(_read_sav(package.files["analysis_data.sav"])[0])
    counts["review_settings.json"] = int(package.settings["row_count"])
    if source is not None:
        counts["source"] = len(source)
    different = {name: count for name, count in counts.items() if count != counts["analysis_data.csv"]}
    _need(not different, f"analysis_data.csv has {counts['analysis_data.csv']} rows; {different}")
    return f"{counts['analysis_data.csv']} rows everywhere"


def _source_kept(package: _Package, source: pd.DataFrame | None) -> str:
    if source is None:
        return "skipped: no source file given"
    for row in package.items:
        name, column = row["analysis_variable"], _unguard(row["original_column_name"])
        _need(column in source.columns, f"{name}: column not in the source")
        numeric = pd.api.types.is_numeric_dtype(source[column].dtype)
        # Write through csv as well, so dates and decimals take the same form.
        shown = io.StringIO()
        source[[column]].to_csv(shown, index=False, header=False)
        original = [line[0] if line else "" for line in csv.reader(io.StringIO(shown.getvalue(), newline=""))]
        kept = [_unguard(text) for text in package.imported[name]]
        wrong = sum(
            count for (left, right), count in Counter(zip(original, kept)).items()
            if left != right and not (numeric and _same(_number(left), _number(right)))
        )
        _need(wrong == 0 and len(original) == len(kept), f"{name}: {wrong} answers differ from the source")
    return f"{len(package.items)} items equal the source"


def _values_converted(package: _Package, _source: pd.DataFrame | None) -> str:
    checked = 0
    for name in package.specs:
        wrong = 0
        pairs = Counter(zip(package.imported[name], package.ready[name], strict=True))
        for (text, result), count in pairs.items():
            value, _ = package.expected(name, text)
            if name in package.numeric:
                same = _same(value, _number(result) if result.strip() else None)
            else:
                same = (value or "") == _unguard(result) or not (value or result.strip())
            wrong += 0 if same else count
            checked += count
        _need(wrong == 0, f"{name}: {wrong} converted answers differ")
    return f"{checked} answers calculated again"


def _one_line(texts: list[str]) -> list[str]:
    return [re.sub(r"[\r\n]+", " ", text) for text in texts]


def _files_agree(package: _Package, _source: pd.DataFrame | None) -> str:
    reference = package.ready
    _need(list(reference) == package.names, "variables differ from variable_dictionary.csv")
    for software in DATA_FILES:
        columns = package.columns(f"analysis_data_{software}.csv")
        _need(list(columns) == package.names, f"analysis_data_{software}.csv: variables differ")
        for name in package.names:
            _need(reference[name] == columns[name] or _one_line(reference[name]) == _one_line(columns[name]), f"analysis_data_{software}.csv: {name} differs")
    amos = package.rows("analysis_data_AMOS.csv")
    _need(amos[0] == [name for name in package.names if name in package.numeric], "analysis_data_AMOS.csv: variables differ")
    for place, name in enumerate(amos[0]):
        _need([row[place] for row in amos[1]] == reference[name], f"analysis_data_AMOS.csv: {name} differs")
    return f"{len(package.names)} variables equal in {len(DATA_FILES) + 1} CSV files"


def _sav_agrees(package: _Package, _source: pd.DataFrame | None) -> str:
    frame, metadata = _read_sav(package.files["analysis_data.sav"])
    _need(list(frame.columns) == package.names, "analysis_data.sav: variables differ")
    _need(all(metadata.column_labels), "analysis_data.sav: a variable label is missing")
    for name in package.names:
        values = [None if pd.isna(value) else value for value in frame[name]]
        for text, value in Counter(zip(package.ready[name], values, strict=True)):
            if name in package.numeric:
                same = _same(_number(text) if text.strip() else None, value)
            else:
                # SPSS drops trailing blanks from text.
                same = _unguard(text).rstrip() == str(value or "").rstrip()
            _need(same, f"analysis_data.sav: {name} differs from the CSV")
    labels = metadata.variable_value_labels
    for name, spec in package.specs.items():
        if spec and spec["value_codes"] not in {"", "#"} and name in package.numeric:
            codes = {float(part.rpartition("=")[2]) for part in spec["value_codes"].split("|") if part.strip()}
            _need(set(labels.get(name, {})) == codes, f"analysis_data.sav: value labels of {name} differ")
    return f"{len(package.names)} variables equal the CSV files"


def _rules_reported(package: _Package, _source: pd.DataFrame | None) -> str:
    # The other columns are in the language of the report.
    found = Counter((_unguard(row[1]), row[-1]) for row in package.rows("codebook_findings.csv")[1])
    total = 0
    for row in package.items:
        name, spec = row["analysis_variable"], package.specs[row["analysis_variable"]]
        if spec is None:
            continue
        column, answers = _unguard(row["original_column_name"]), Counter(package.imported[name])
        if spec["attention_answer"]:
            failed, reported = sum(answers.values()) - _passed(package, name, answers), found[column, "attention_failed"]
            _need(failed == reported, f"{name}: {failed} attention checks failed, {reported} are reported")
        if not (spec["question_type"] == "numeric" or spec["value_codes"]):
            continue
        broken = sum(count for text, count in answers.items() if package.expected(name, text)[1])
        reported = found[column, "option_or_range"]
        _need(broken == reported, f"{name}: {broken} answers break a rule, {reported} are reported")
        total += broken
    return f"{total} rule-breaking answers, all reported"


def _passed(package: _Package, name: str, answers: Counter) -> int:
    """How many gave an answer that the attention check asks for, as a code or in its wording."""
    spec = package.specs[name]
    numeric = name in package.numeric

    def comparable(text: str) -> str | float:
        value = _coded(text, spec["value_codes"], name in package.as_codes)
        number = value if isinstance(value, float) else _number(value) if numeric else None
        return value.strip() if number is None else number

    wanted = {
        comparable(part.strip()) for part in spec["attention_answer"].split("|")
        if part.strip() and not _means_no_answer(part.strip(), spec, numeric)
    }
    return sum(
        count for text, count in answers.items()
        if text.strip() and not _means_no_answer(_unguard(text), spec, numeric) and comparable(_unguard(text)) in wanted
    )


def _valid(package: _Package, name: str) -> list[float | None]:
    """Answers that count for a scale: inside the declared range and options."""
    known = {}
    for text in set(package.imported[name]):
        value, broken = package.expected(name, text)
        known[text] = None if broken or not isinstance(value, float) else value
    return [known[text] for text in package.imported[name]]


def _turned(package: _Package, name: str) -> list[float | None]:
    if name not in package.ratings:
        spec, values = package.specs[name], _valid(package, name)
        if spec["reverse_scored"] == "True":
            ends = float(spec["min_value"]) + float(spec["max_value"])
            values = [None if value is None else ends - value for value in values]
        package.ratings[name] = values
    return package.ratings[name]


def _reversed_items(package: _Package, _source: pd.DataFrame | None) -> str:
    rows = [row for row in package.dictionary if row["role"] == "reversed_item"]
    for row in rows:
        wanted = _turned(package, row["derived_from"])
        given = [_number(text) if text.strip() else None for text in package.ready[row["analysis_variable"]]]
        _need(all(map(_same, wanted, given)), f"{row['analysis_variable']}: reversed values differ")
    return f"{len(rows)} reversed items calculated again"


def _parts(text: str, spec: dict[str, str]) -> set[str]:
    """Options in one multi-select answer, found with a pattern instead of by splitting."""
    mark = re.escape(spec["multi_select_separator"])
    allowed = sorted((part.strip() for part in spec["allowed_values"].split("|") if part.strip()), key=len, reverse=True)
    known = "|".join(map(re.escape, allowed))
    piece = rf"\s*(?P<known>{known})\s*(?={mark}|$)|(?P<other>(?:(?!{mark}).)*)(?={mark}|$)" if known else rf"(?P<other>(?:(?!{mark}).)*)(?={mark}|$)"
    found, place = set(), 0
    while place <= len(text):
        match = re.compile(piece, re.DOTALL).match(text, place)
        found.add((match.groupdict().get("known") or match["other"] or "").strip())
        place = match.end() + len(spec["multi_select_separator"])
    return found - {""}


def _choices(package: _Package, _source: pd.DataFrame | None) -> str:
    rows = [row for row in package.dictionary if row["role"] == "choice"]
    options: dict[str, set[str]] = {}
    for row in rows:
        options.setdefault(row["derived_from"], set()).add(_unguard(row["option"]))
    for row in rows:
        name, origin, option = row["analysis_variable"], row["derived_from"], _unguard(row["option"])
        spec = package.specs[origin]
        for text, given in Counter(zip(package.imported[origin], package.ready[name], strict=True)):
            if package.expected(origin, text)[0] is None:
                wanted = ""
            else:
                parts = _parts(_unguard(text), spec)
                chosen = bool(parts - options[origin]) if option == "*" else option in parts
                wanted = str(int(chosen))
            _need(given == wanted, f"{name}: 0/1 values differ from the answers")
    return f"{len(rows)} option variables calculated again"


def _scale_scores(package: _Package, _source: pd.DataFrame | None) -> str:
    method = package.settings.get("score_method", "mean")
    share = float(package.settings.get("score_min_answered_percent", 100))
    rows = [row for row in package.dictionary if row["role"] == "scale_score"]
    table = {row[1]: row for row in package.rows("scale_scores.csv")[1]}
    for row in rows:
        name = row["analysis_variable"]
        members = [_turned(package, item) for item in row["derived_from"].split()]
        scores = []
        for answers in zip(*members):
            valid = [value for value in answers if value is not None]
            if method == "sum":
                scores.append(sum(valid) if len(valid) == len(answers) else None)
            else:
                enough = len(valid) and len(valid) * 100 >= share * len(answers) - 1e-6
                scores.append(sum(valid) / len(valid) if enough else None)
        given = [_number(text) if text.strip() else None for text in package.ready[name]]
        _need(all(map(_same, scores, given)), f"{name}: scores differ")
        valid = [score for score in scores if score is not None]
        listed = table[name]
        _need(int(listed[6]) == len(valid), f"scale_scores.csv: count of {name} differs")
        if valid:
            _need(_same(_number(listed[8]), _mean(valid)), f"scale_scores.csv: mean of {name} differs")
    _need(len(table) == len(rows), "scale_scores.csv: number of scales differs")
    return f"{len(rows)} scale scores calculated again"


def _statistics(package: _Package, _source: pd.DataFrame | None) -> str:
    rows = package.rows("descriptive_summary.csv")[1]
    _need(len(rows) == len(package.items), "descriptive_summary.csv: number of items differs")
    checked = 0
    for item, row in zip(package.items, rows):
        name = item["analysis_variable"]
        answered = [text for text in package.ready[name] if text.strip()]
        _need(int(row[2]) == len(answered), f"descriptive_summary.csv: count of {name} differs")
        if row[5]:
            values = list(map(float, answered))
            _need(_same(_number(row[5]), _mean(values)), f"descriptive_summary.csv: mean of {name} differs")
            if len(values) > 1:
                _need(_same(_number(row[6]), math.sqrt(_variance(values))), f"descriptive_summary.csv: SD of {name} differs")
            checked += 1
    return f"{len(rows)} counts and {checked} means calculated again"


def _reliability(package: _Package, _source: pd.DataFrame | None) -> str:
    rows = package.rows("scale_reliability.csv")[1]
    for scale, count, complete, alpha in (row[:4] for row in rows):
        members = [name for name, spec in package.specs.items() if spec and spec["scale_name"] == _unguard(scale)]
        _need(len(members) == int(count), "scale_reliability.csv: number of items differs")
        answers = [row for row in zip(*(_turned(package, name) for name in members)) if None not in row]
        _need(len(answers) == int(complete), "scale_reliability.csv: number of complete rows differs")
        expected = None
        if len(answers) >= 2:
            total = _variance([math.fsum(row) for row in answers])
            if total > 0:
                parts = math.fsum(_variance(list(column)) for column in zip(*answers))
                expected = len(members) / (len(members) - 1) * (1 - parts / total)
        _need(_same(_number(alpha) if alpha else None, expected), "scale_reliability.csv: alpha differs")
    return f"{len(rows)} alphas calculated again"


def _left_out(package: _Package, _source: pd.DataFrame | None) -> str:
    items = {_unguard(row["original_column_name"]) for row in package.items}
    _need(items == set(map(str, package.settings["item_columns"])), "exported items differ from the settings")
    identifier = package.settings.get("id_column")
    _need(identifier is None or identifier not in items, "the ID column was exported")
    return "only the selected items are exported"


def _text_private(package: _Package, _source: pd.DataFrame | None) -> str:
    """Long answers that one person wrote must appear in the data files only."""
    counts = []
    for name in package.imported:
        if name in package.numeric:
            continue
        texts = [_unguard(text).strip() for text in package.imported[name]]
        spec = package.specs[name]
        if spec and spec["question_type"] == "multi_select" and spec["multi_select_separator"]:
            # An answer built from options that several people chose is not one person's text.
            texts = [part for text in texts if text for part in _parts(text, spec)]
        counts.append(Counter(texts))
    # Items often share their options: what is rare in one item can be common in the next.
    shared = {text for count in counts for text, times in count.items() if times > 1}
    private = {
        text for count in counts for text in count
        if text not in shared and len(text) >= 12
    }
    others = {
        path: html.unescape(content.decode("utf-8", errors="ignore"))
        for path, content in package.files.items() if not path.startswith("analysis_data") and path not in BY_THE_RESEARCHER
    }
    together = "\0".join(others.values())
    leaked = [text for text in private if text in together]
    if leaked:
        # An ordinary phrase such as "customer service" may also be part of a question or of the report.
        known = _known_words(package)
        leaked = [text for text in leaked if _word(text) not in known]
    where = sorted(path for path, shown in others.items() if any(text in shown for text in leaked))
    _need(not leaked, f"{len(leaked)} individual answers are repeated in: {', '.join(where)}")
    return f"{len(private)} long individual answers stay in the data files"


def _strings(value: object) -> list[str]:
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    return [value] if isinstance(value, str) else []


def _known_words(package: _Package) -> str:
    """What the researcher and this program wrote. A phrase from here gives nobody away."""
    texts = [*_strings(package.settings), *_strings(list(package.codebook.values())), *_program_words()]
    texts += [row[key] for row in package.items for key in ("original_column_name", "variable_label")]
    items = {row["analysis_variable"] for row in package.items}
    if "value_labels.csv" in package.files:
        texts += [row["label"] for row in package.records("value_labels.csv") if row["analysis_variable"] in items]
    texts += [package.files[name].decode("utf-8", errors="ignore") for name in BY_THE_RESEARCHER if name in package.files]
    return "\0".join(map(_word, texts))


@cache
def _program_words() -> tuple[str, ...]:
    folder = Path(__file__).parent
    places = (*folder.glob("*.py"), *folder.glob("templates/*"), *folder.glob("locales/*.json"))
    return tuple(path.read_text(encoding="utf-8") for path in places if path.is_file())


CHECKS = (
    ("files_present", _files_present),
    ("row_counts", _row_counts),
    ("source_kept", _source_kept),
    ("only_selected_items", _left_out),
    ("answers_converted", _values_converted),
    ("rule_breaks_reported", _rules_reported),
    ("csv_files_agree", _files_agree),
    ("sav_agrees", _sav_agrees),
    ("choices_split", _choices),
    ("reversed_items", _reversed_items),
    ("scale_scores", _scale_scores),
    ("descriptive_statistics", _statistics),
    ("reliability", _reliability),
    ("individual_text_private", _text_private),
)


def verify(files: dict[str, bytes], source: pd.DataFrame | None = None) -> dict[str, object]:
    results = []
    try:
        package = _Package(files)
    except Exception as exc:
        return {
            "verification_version": VERSION, "passed": False,
            "checks": [{"id": "readable", "passed": False, "detail": type(exc).__name__}],
            "not_checked": list(NOT_CHECKED),
        }
    for name, check in CHECKS:
        try:
            results.append({"id": name, "passed": True, "detail": check(package, source)})
        except Failure as exc:
            results.append({"id": name, "passed": False, "detail": str(exc)})
        except Exception as exc:
            # The text of an unexpected error could quote an answer.
            results.append({"id": name, "passed": False, "detail": type(exc).__name__})
    return {
        "verification_version": VERSION,
        "passed": all(result["passed"] for result in results),
        "checks": results,
        "not_checked": list(NOT_CHECKED),
    }
