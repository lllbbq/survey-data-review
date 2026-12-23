"""Short ways to build surveys, codebooks, and packages in tests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from survey_data_review.answers import Answers
from survey_data_review.codebook import parse_codebook
from survey_data_review.i18n import localize_frame
from survey_data_review.package import package_files
from survey_data_review.reading import SOURCE_ROW, ImportOptions, Survey, read_survey
from survey_data_review.review import Review, ReviewOptions, run_review

SAMPLE_CSV = """respondent_id,q1,q2,q3,q4,q5
S001,5,4,5,4,5
S002,1,1,1,1,1
S003,5,,4,,5
S004,2,3,2,4,3
S005,4,4,3,4,2
S006,3,3,3,3,3
S007,5,4,5,4,5
S004,1,2,3,4,5
S009,2,2,2,2,2
S010,5,4,3,2,1
"""


def read(raw: str | bytes, name: str = "a.csv", **options: object) -> Survey:
    return read_survey(name, raw.encode("utf-8") if isinstance(raw, str) else raw, ImportOptions(**options))


def survey_of(data: Survey | pd.DataFrame, first_row: int = 2, **details: object) -> Survey:
    if isinstance(data, Survey):
        return data
    index = pd.RangeIndex(first_row, first_row + len(data), name=SOURCE_ROW)
    return Survey("a.csv", data.set_axis(index), **details)


def book(rows: str) -> pd.DataFrame:
    return parse_codebook(rows.encode("utf-8"))


def answers(data: Survey | pd.DataFrame, codebook: pd.DataFrame | None = None, **details: object) -> Answers:
    return Answers(survey_of(data, **details), codebook)


def review(
    data: Survey | pd.DataFrame, items: list[str] | None = None, codebook: pd.DataFrame | None = None, **options: object
) -> Review:
    survey = survey_of(data)
    if items is None:
        items = list(survey.frame.columns if codebook is None else codebook["variable"])
    return run_review(survey, ReviewOptions(items=items, **options), codebook)


def flags(*given: object, **options: object) -> pd.DataFrame:
    return localize_frame(review(*given, **options).flags, "zh")


def package(
    data: Survey | pd.DataFrame, items: list[str] | None = None, codebook: pd.DataFrame | None = None, lang: str = "zh",
    **options: object,
) -> dict[str, bytes]:
    return package_files(review(data, items, codebook, **options), lang)


def unpack(files: dict[str, bytes], folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (folder / name).write_bytes(content)
    return folder


def table(folder: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(folder / name, encoding="utf-8-sig")
