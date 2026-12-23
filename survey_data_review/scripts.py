"""Ready-to-run scripts for R, Python, MATLAB, and SPSS. The templates are files of their own."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"
LABEL_BYTES = 240
# SPSS 31 reads long lines, but short ones are safe in every version.
LINE_BYTES = 200


@cache
def template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def _filled(name: str, measured: str, counted: str) -> bytes:
    text = template(name).replace("__NUMERIC_NAMES__", measured).replace("__COUNTED_NAMES__", counted)
    return text.encode("utf-8")


def python(measured: list[str], counted: list[str]) -> bytes:
    return _filled("analysis_python.py.txt", repr(measured), repr(counted))


def r(measured: list[str], counted: list[str]) -> bytes:
    return _filled("analysis_R.R.txt", *(
        "c(" + ", ".join(map(json.dumps, names)) + ")" for names in (measured, counted)
    ))


def matlab(measured: list[str], counted: list[str]) -> bytes:
    return _filled("analysis_matlab.m.txt", *(
        "{" + ", ".join(f"'{name}'" for name in names) + "}" for names in (measured, counted)
    ))


def cut(text: str, size: int = LABEL_BYTES) -> str:
    """SPSS counts bytes; cut on a character boundary."""
    return str(text).encode("utf-8")[:size].decode("utf-8", errors="ignore")


def quoted(text: object) -> str:
    """A string for SPSS; a long one is joined from two lines."""
    rest = cut(re.sub(r"[\r\n\t]+", " ", str(text)))
    parts = []
    while rest or not parts:
        parts.append(cut(rest, LINE_BYTES // 2))
        rest = rest[len(parts[-1]):]
    return " +\n  ".join("'" + part.replace("'", "''") + "'" for part in parts)


def _wrapped(words: list[str]) -> list[str]:
    """Put many words on lines that SPSS reads completely."""
    lines = [""]
    for word in words:
        if len((lines[-1] + word).encode("utf-8")) > LINE_BYTES:
            lines.append("")
        lines[-1] += " " + word
    return lines


def spss(
    formats: list[tuple[str, str]], labels: list[tuple[str, str]], value_labels: list[tuple[str, dict[str, str]]],
    display: dict[str, tuple[str, str]], measured: list[str], counted: list[str],
) -> bytes:
    """Syntax that imports the CSV, labels it, and describes it."""
    parts = [
        "* You can simply open analysis_data.sav; it holds the same data and labels.",
        "* To run this file, first enter the folder that holds it in the next line and remove the asterisk.",
        "* CD 'C:\\folder\\of\\this\\package'.",
        "SET DECIMAL DOT.", "GET DATA", " /TYPE=TXT", " /FILE='analysis_data_SPSS.csv'", " /ENCODING='UTF8'",
        " /DELCASE=LINE", ' /DELIMITERS=","', " /QUALIFIER='\"'", " /ARRANGEMENT=DELIMITED", " /FIRSTCASE=2",
        " /VARIABLES=", *(f"  {name} {kind}" for name, kind in formats), ".", "CACHE.", "EXECUTE.",
        "VARIABLE LABELS", *(f" {name} {quoted(label)}" for name, label in labels), ".",
    ]
    if value_labels:
        parts.append("VALUE LABELS")
        for name, pairs in value_labels:
            parts += [f" /{name}", *(f"  {value} {quoted(text)}" for value, text in pairs.items())]
        parts.append(".")
    if display:
        parts += ["FORMATS", *(f" {name} ({shown})" for name, (shown, _) in display.items()), "."]
        parts += ["VARIABLE LEVEL", *(f" {name} ({level.upper()})" for name, (_, level) in display.items()), "."]
    if measured:
        parts += ["DESCRIPTIVES VARIABLES=", *_wrapped(measured), " /STATISTICS=MEAN STDDEV MIN MAX."]
    if counted:
        parts += [
            "* Open-ended items are left out, because the table would show single answers.",
            "FREQUENCIES VARIABLES=", *_wrapped(counted), " /ORDER=ANALYSIS.",
        ]
    parts += ["SAVE OUTFILE='analysis_data_from_syntax.sav' /COMPRESSED.", ""]
    return "\n".join(parts).encode("utf-8-sig")
