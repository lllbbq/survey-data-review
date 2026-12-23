"""Ready-to-run scripts for R, Python, MATLAB, and SPSS. The templates are files of their own."""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"
LABEL_BYTES = 240


@cache
def template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def _filled(name: str, names: str) -> bytes:
    return template(name).replace("__NUMERIC_NAMES__", names).encode("utf-8")


def python(names: list[str]) -> bytes:
    return _filled("analysis_python.py.txt", repr(names))


def r(names: list[str]) -> bytes:
    return _filled("analysis_R.R.txt", "c(" + ", ".join(map(json.dumps, names)) + ")")


def matlab(names: list[str]) -> bytes:
    return _filled("analysis_matlab.m.txt", "{" + ", ".join(f"'{name}'" for name in names) + "}")


def cut(text: str, size: int = LABEL_BYTES) -> str:
    """SPSS counts bytes; cut on a character boundary."""
    return str(text).encode("utf-8")[:size].decode("utf-8", errors="ignore")


def quoted(text: object) -> str:
    return "'" + cut(re.sub(r"[\r\n\t]+", " ", str(text))).replace("'", "''") + "'"


def spss(
    formats: list[tuple[str, str]], labels: list[tuple[str, str]], value_labels: list[tuple[str, dict[str, str]]],
    measured: list[str], counted: list[str],
) -> bytes:
    """Syntax that imports the CSV, labels it, and describes it."""
    parts = [
        "* Set the SPSS working directory to this extracted folder before running.",
        "SET DECIMAL DOT.", "GET DATA", " /TYPE=TXT", " /FILE='analysis_data_SPSS.csv'", " /ENCODING='UTF8'",
        " /DELCASE=LINE", ' /DELIMITERS=","', " /QUALIFIER='\"'", " /ARRANGEMENT=DELIMITED", " /FIRSTCASE=2",
        " /VARIABLES=", *(f"  {name} {kind}" for name, kind in formats), ".", "CACHE.", "EXECUTE.",
        "VARIABLE LABELS", *(f" {name} {quoted(label)}" for name, label in labels), ".",
    ]
    if value_labels:
        parts.append("VALUE LABELS")
        parts += [
            f" /{name} " + " ".join(f"{value} {quoted(text)}" for value, text in pairs.items())
            for name, pairs in value_labels
        ]
        parts.append(".")
    if measured:
        parts += ["DESCRIPTIVES VARIABLES=", " ".join(measured), " /STATISTICS=MEAN STDDEV MIN MAX."]
    if counted:
        parts += ["FREQUENCIES VARIABLES=", " ".join(counted), " /ORDER=ANALYSIS."]
    parts += ["SAVE OUTFILE='analysis_data_from_syntax.sav' /COMPRESSED.", ""]
    return "\n".join(parts).encode("utf-8-sig")
