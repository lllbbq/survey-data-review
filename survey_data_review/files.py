"""Write tables that a spreadsheet can open without running an answer as a formula."""

from __future__ import annotations

import io
import re
import zipfile

import pandas as pd

FORMULA = re.compile(r"'*[=+\-@\t\r]")


def guard(value: object) -> object:
    """Put an apostrophe before an answer that starts like a formula."""
    # An answer that already starts with '= gets one more mark, so the mark can be undone.
    if not isinstance(value, str) or len(value) < 2 or not FORMULA.match(value):
        return value
    try:
        float(value)
        return value
    except ValueError:
        return "'" + value


def unmark(text: str) -> str:
    """Undo the apostrophe."""
    return text[1:] if re.match(r"'+[=+\-@\t\r]", text) else text


def csv_export(frame: pd.DataFrame, encoding: str = "utf-8-sig") -> bytes:
    guarded = frame.copy()
    for column in guarded.columns:
        if not pd.api.types.is_numeric_dtype(guarded[column].dtype):
            guarded[column] = guarded[column].astype(object).map(guard)
    guarded.columns = [guard(str(column)) for column in guarded.columns]
    return guarded.to_csv(index=False, na_rep="").encode(encoding)


def zip_files(files: dict[str, bytes]) -> bytes:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
        for name, content in files.items():
            zipped.writestr(name, content)
    return archive.getvalue()
