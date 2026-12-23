"""Write an SPSS file directly, with labels, so nobody has to run the syntax first."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd

from .scripts import LABEL_BYTES, cut
from .variables import Variable

# Position of the creation date and time in the header of an SPSS system file.
STAMP = slice(92, 109)
VALUE_LABEL_BYTES = 120


def write(frame: pd.DataFrame, variables: list[Variable]) -> bytes:
    import pyreadstat

    ready = {
        variable.name: _numbers(frame[variable.name]) if variable.numeric else _text(frame[variable.name])
        for variable in variables
    }
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "data.sav"
        pyreadstat.write_sav(
            pd.DataFrame(ready),
            str(path),
            column_labels=[cut(variable.label, LABEL_BYTES) for variable in variables],
            variable_value_labels={
                variable.name: {
                    float(code): cut(text, VALUE_LABEL_BYTES) for code, text in variable.fitting_labels.items()
                }
                for variable in variables if variable.numeric and variable.fitting_labels
            },
            variable_measure={
                variable.name: variable.measure if variable.numeric else "nominal" for variable in variables
            },
            variable_format={
                variable.name: display_format(ready[variable.name]) for variable in variables if variable.numeric
            },
        )
        content = bytearray(path.read_bytes())
    # The same data should give the same file, whatever the time of day.
    content[STAMP] = b"01 Jan 8000:00:00"
    return bytes(content)


def _numbers(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").astype(float).reset_index(drop=True)


def _text(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        shown = series.astype(str).mask(series.isna(), "")
    else:
        shown = series.map(lambda value: "" if pd.isna(value) else str(value)).astype(object)
    return shown.reset_index(drop=True)


def display_format(numbers: pd.Series) -> str:
    """Wide enough to show the longest number; SPSS would show a longer one as 1.2E+10."""
    present = numbers.dropna()
    digits = len(f"{present.abs().max():.0f}") + 1 if len(present) else 1
    if present.mod(1).eq(0).all():
        return f"F{min(40, max(8, digits))}.0"
    return f"F{min(40, max(8, digits + 5))}.4"
