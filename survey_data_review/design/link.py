"""Match collected data to the questionnaire design it came from."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

import pandas as pd

from .. import guides
from ..codebook import shown
from ..reading import Survey
from . import output
from .draft import questions_of
from .text import RESPONDENT

CONSENT = output.CONSENT_CODE
SEPARATORS = ("┋", ";", ",")


def _plain(text: object) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text))).strip().casefold()


def match_columns(spec: dict, columns: list[str]) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Find each question by its code, then by its exact wording. Never guess."""
    wanted = {CONSENT: RESPONDENT[spec["language"]]["consent_question"]}
    wanted.update({q["code"]: q["text"] for q in questions_of(spec)})
    plain = {column: _plain(column) for column in columns}
    found: dict[str, str] = {}
    unclear: dict[str, list[str]] = {}
    for code, text in wanted.items():
        # A code such as AGE is also a word, so it needs a mark after it; TR1 does not.
        after = r"(?:$|[\s.:)\]\-、。])" if re.search(r"\d", code) else r"\s*(?:$|[.:)\]\-、。])"
        start = re.compile(re.escape(_plain(code)) + after)
        candidates = [column for column in columns if start.match(plain[column])]
        if not candidates:
            wording = _plain(text)
            candidates = [
                column for column in columns
                # Platforms add numbers in front or put the item in brackets.
                if re.fullmatch(r"(?:.*[\[\-]\s*|q?\d+\s*[.、:)]\s*)?" + re.escape(wording) + r"\]?", plain[column])
            ]
        if len(candidates) == 1:
            found[code] = candidates[0]
        elif candidates:
            unclear[code] = candidates
    return found, unclear


def _values(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series.dtype):
        return series.dropna().map(lambda value: shown(float(value)))
    return series.dropna().astype(str).str.strip()


def answer_style(question: dict, series: pd.Series) -> tuple[bool, str | None]:
    """Say whether answers are labels rather than codes, and how multi-selects are joined."""
    values, separator = _values(series), None
    if question["type"] == "multi":
        # A label may itself hold a mark, so prefer the one that yields known answers.
        known = {option["label"] for option in question["options"]}
        known |= {str(option["code"]) for option in question["options"]}

        def recognized(mark: str) -> float:
            parts = values.str.split(mark, regex=False).explode().str.strip()
            return float(parts.isin(known).mean()) if len(parts) else 0.0

        separator = max(SEPARATORS, key=recognized)
        values = values.str.split(separator, regex=False).explode().str.strip()
    labels = values.isin([option["label"] for option in question["options"]]).sum()
    codes = values.isin([str(option["code"]) for option in question["options"]]).sum()
    return bool(labels > codes), separator


def link(spec: dict, survey: Survey) -> dict[str, object]:
    frame = survey.frame
    columns, unclear = match_columns(spec, list(frame.columns))
    labelled: set[str] = set()
    separators: dict[str, str] = {}
    for question in questions_of(spec):
        code = question["code"]
        if question["options"] and code in columns:
            words, separator = answer_style(question, frame[columns[code]])
            if words:
                labelled.add(code)
            if separator:
                separators[columns[code]] = separator
    codebook = output.codebook_rows(spec, columns, labelled)
    for column, separator in separators.items():
        codebook.loc[codebook["variable"] == column, "multi_select_separator"] = separator

    refused: list[int] = []
    if CONSENT in columns:
        words = RESPONDENT[spec["language"]]
        answers = _values(frame[columns[CONSENT]]).reindex(frame.index)
        agreed = answers.isin([words["agree"], "1"]).fillna(False)
        numbers = survey.row_numbers
        refused = [row for row, yes in zip(numbers, agreed) if not yes]
    return {
        "columns": columns,
        "codebook": codebook,
        "missing": [q["code"] for q in questions_of(spec) if q["code"] not in columns],
        "unclear": unclear,
        "extra_columns": [column for column in frame.columns if column not in columns.values()],
        "consent_found": CONSENT in columns,
        "not_consented": refused,
    }


def settle_guides(record: dict, spec: dict, columns: dict[str, str]) -> list[str]:
    """Carry over what the researcher already approved; never replace an answer."""
    today, settled = date.today().isoformat(), []
    if guides.source_status(record) == "not_asked":
        record["question_source"] = {
            "choice": "check", "answered_on": today, "checked_on": today, "origin": "design",
            "sources": output.source_rows(spec, columns),
        }
        settled.append("question_source")
    model = spec["model"]
    if model and guides.model_status(record) == "not_proposed":
        items = [item for entry in model["constructs"] for item in entry["items"]]
        if all(item in columns for item in items):
            mapped = {
                **model,
                "constructs": [
                    {**entry, "items": [columns[item] for item in entry["items"]]}
                    for entry in model["constructs"]
                ],
            }
            record["research_model"] = {
                "proposal": mapped, "proposed_on": today, "origin": "design",
                "answer": "confirmed", "answered_on": today, "model": mapped,
            }
            settled.append("research_model")
    return settled
