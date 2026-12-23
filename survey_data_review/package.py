"""Build the analysis package from a review."""

from __future__ import annotations

import json
import re

import pandas as pd

from . import codebook, sav, scripts, verification
from .answers import Answers
from .files import csv_export, guard
from .i18n import localize_frame
from .report import report_html
from .review import SETTINGS_VERSION, Review
from .variables import Variable, score_table, variables_of

LABEL_COLUMNS = ["analysis_variable", "original_column_name", "value", "label"]
LOG_COLUMNS = ["analysis_variable", "original_column_name", "action", "affected_answers", "detail"]
# SPSS accepts value labels only for numbers and for strings up to this many bytes.
LABELLED_TEXT_BYTES = 120


class VerificationError(ValueError):
    """The finished files do not agree with the imported answers."""

    def __init__(self, result: dict[str, object]) -> None:
        self.failed = [check for check in result["checks"] if not check["passed"]]
        super().__init__("; ".join(f"{check['id']}: {check['detail']}" for check in self.failed))


def package_files(review: Review, lang: str = "zh") -> dict[str, bytes]:
    variables = variables_of(review, lang)
    ready = pd.DataFrame({variable.name: _tidy(variable) for variable in variables})
    one_line = ready.copy()
    for variable in variables:
        if not variable.numeric:
            one_line[variable.name] = ready[variable.name].map(_one_line)
    imported = review.survey.frame[review.options.items].copy()
    imported.columns = [variable.name for variable in variables if variable.role == "item"]
    numeric = [variable.name for variable in variables if variable.numeric]
    measured = [variable.name for variable in variables if variable.measured]
    counted = [variable.name for variable in variables if variable.counted]
    ready_csv, one_line_csv = csv_export(ready), csv_export(one_line)

    def table(frame: pd.DataFrame) -> bytes:
        return csv_export(localize_frame(frame, lang))

    return {
        "analysis_data.csv": csv_export(imported),
        "analysis_data.sav": sav.write(ready, variables),
        "analysis_data_R.csv": ready_csv,
        "analysis_data_Python.csv": ready_csv,
        "analysis_data_SPSS.csv": one_line_csv,
        "analysis_data_AMOS.csv": csv_export(ready[numeric], "utf-8") if numeric else b"",
        "analysis_data_MATLAB.csv": one_line_csv,
        "variable_dictionary.csv": csv_export(pd.DataFrame(_dictionary(review, variables))),
        "analysis_schema.json": as_json(_schema(review, variables)),
        "survey_data_report.html": report_html(review, lang),
        "value_labels.csv": csv_export(_value_label_table(variables)),
        "variable_profile.csv": table(review.profile),
        "descriptive_summary.csv": table(review.descriptive),
        "categorical_frequencies.csv": table(review.frequencies),
        "review_flags.csv": table(review.flags),
        "questionnaire_codebook.csv": (
            codebook.TEMPLATE if review.codebook is None else csv_export(review.codebook)
        ),
        "codebook_findings.csv": table(review.findings),
        "import_notices.csv": table(review.notices),
        "scale_reliability.csv": table(review.scales.reliability),
        "scale_scores.csv": table(score_table(review, lang)),
        "transformation_log.csv": csv_export(_transformation_log(review, variables)),
        "scale_notes.csv": table(review.scales.notes),
        "scale_item_diagnostics.csv": table(review.scales.items),
        "review_settings.json": as_json(review.settings),
        "analysis_python.py": scripts.python(measured, counted),
        "analysis_R.R": scripts.r(measured, counted),
        "analysis_spss.sps": _spss_syntax(variables, one_line),
        "analysis_matlab.m": scripts.matlab(measured, counted),
        "README.txt": scripts.template("README.txt").encode("utf-8"),
    }


def add_verification(files: dict[str, bytes], review: Review) -> dict[str, object]:
    """Check the finished files against the source and add the result; raise on any difference."""
    result = verification.verify(files, review.survey.frame)
    if not result["passed"]:
        raise VerificationError(result)
    files["verification.json"] = as_json(result)
    return result


def as_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")


def _tidy(variable: Variable) -> pd.Series:
    """Write calculated values without decimals as whole numbers; items stay as they were read."""
    whole = variable.role != "item" and variable.values.dropna().mod(1).eq(0).all()
    return variable.values.astype("Int64") if whole else variable.values


def _one_line(value: object) -> object:
    return value if pd.isna(value) else re.sub(r"[\r\n]+", " ", str(value))


def _dictionary(review: Review, variables: list[Variable]) -> list[dict[str, str]]:
    return [
        {
            "analysis_variable": variable.name,
            "original_column_name": variable.source if variable.role == "item" else "",
            "variable_label": (
                review.survey.labels.get(variable.source, "") if variable.role == "item" else variable.label
            ),
            "data_type": "numeric" if variable.numeric else "categorical",
            "role": variable.role,
            "derived_from": variable.derived_from,
            "option": variable.option,
        }
        for variable in variables
    ]


def _shown(value: object) -> str:
    return codebook.shown(value) if isinstance(value, (int, float)) else str(value)


def _value_label_table(variables: list[Variable]) -> pd.DataFrame:
    rows = [
        (variable.name, variable.source if variable.role == "item" else "", _shown(value), text)
        for variable in variables for value, text in variable.value_labels.items()
    ]
    return pd.DataFrame(rows, columns=LABEL_COLUMNS)


def _schema(review: Review, variables: list[Variable]) -> dict[str, object]:
    specs = review.answers.specs.values()
    numeric = [variable.name for variable in variables if variable.numeric]
    return {
        "schema_version": SETTINGS_VERSION,
        "encoding": "UTF-8 with BOM",
        "data_file": "analysis_data.csv",
        "AMOS_data_file": "analysis_data_AMOS.csv",
        "row_count": len(review.survey.frame),
        "id_values_included": False,
        "selected_variables": _dictionary(review, variables),
        "numeric_variables": numeric,
        "categorical_variables": [variable.name for variable in variables if not variable.numeric],
        "measured_variables": [variable.name for variable in variables if variable.measured],
        "AMOS_numeric_variables": numeric,
        "scope": "Selected questionnaire columns only; no automatic exclusions.",
        "codebook_variable_count": len(specs),
        "configured_scale_count": len({spec["scale_name"] for spec in specs} - {""}),
    }


def _spss_syntax(variables: list[Variable], one_line: pd.DataFrame) -> bytes:
    formats, labels = [], []
    for variable in variables:
        width = 0
        if not variable.numeric:
            # SPSS string widths are UTF-8 bytes, not characters.
            texts = one_line[variable.name].dropna()
            width = max(1, min(32767, max((len(str(guard(text)).encode("utf-8")) for text in texts), default=1)))
        formats.append((variable.name, "F40.10" if variable.numeric else f"A{width}"))
        if variable.fitting_labels and width <= LABELLED_TEXT_BYTES:
            labels.append((variable.name, {
                codebook.shown(value) if variable.numeric else scripts.quoted(value): text
                for value, text in variable.fitting_labels.items()
            }))
    return scripts.spss(
        formats, [(variable.name, variable.label) for variable in variables], labels,
        {
            variable.name: (sav.display_format(one_line[variable.name]), variable.measure)
            for variable in variables if variable.numeric
        },
        [variable.name for variable in variables if variable.measured],
        [variable.name for variable in variables if variable.counted],
    )


def _transformation_log(review: Review, variables: list[Variable]) -> pd.DataFrame:
    """Count what each step changed. The codebook holds the rules; no answer is quoted."""
    answers, rows = review.answers, []
    by_role = {role: [v for v in variables if v.role == role] for role in ("item", "choice", "reversed_item", "scale_score")}
    turned = {variable.source: variable for variable in by_role["reversed_item"]}
    for variable in by_role["item"]:
        spec = answers.specs.get(variable.source)
        if spec:
            rows += _item_steps(answers, variable, spec)
            if made := turned.get(variable.source):
                formula = f"{_shown(spec['min_value'])} + {_shown(spec['max_value'])} - {variable.name}"
                rows.append((made.name, variable.source, "reverse_scored", int(made.values.notna().sum()), formula))
    for item in dict.fromkeys(variable.source for variable in by_role["choice"]):
        parts = [variable for variable in by_role["choice"] if variable.source == item]
        given = int(parts[0].values.notna().sum())
        rows.append((parts[0].derived_from, item, "choices_split", given, f"{parts[0].name} - {parts[-1].name}"))
    for variable in by_role["scale_score"]:
        rows.append((variable.name, "", "scale_scored", int(variable.values.notna().sum()), variable.source))
    rows.append(("", "", "rows_excluded", 0, ""))
    return pd.DataFrame(rows, columns=LOG_COLUMNS)


def _item_steps(answers: Answers, variable: Variable, spec: dict[str, object]) -> list[tuple]:
    item, rows = variable.source, []
    given, missing = answers.survey.frame[item].notna(), answers.missing(item)
    if blanked := int((given & missing).sum()):
        rows.append((variable.name, item, "missing_code_to_blank", blanked, spec["missing_codes"]))
    if spec["value_codes"]:
        changed = answers.survey.frame[item].map(str) != answers.coded[item].map(str)
        rows.append((variable.name, item, "answer_to_code", int((given & changed).sum()), spec["value_codes"]))
    if lost := int((~missing & variable.values.isna()).sum()):
        rows.append((variable.name, item, "not_convertible_to_blank", lost, ""))
    return rows
