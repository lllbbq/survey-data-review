from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import types
import zipfile

import pandas as pd
import pytest

import app
from survey_schema import (
    CODEBOOK_COLUMNS,
    make_codebook_findings,
    make_scale_diagnostics,
    parse_codebook,
)


@pytest.mark.parametrize(
    ("text", "encoding", "choice"),
    [
        ("受試者,題目\nA01,同意", "utf-8-sig", "UTF-8-SIG"),
        ("응답자,문항\nA01,동의", "cp949", "CP949"),
        ("受访者,问题\nA01,同意", "gb18030", "GB18030"),
        ("受訪者,題目\nA01,同意", "big5", "Big5"),
        ("回答者,質問\nA01,同意", "shift_jis", "Shift-JIS"),
        ("répondant,réponse\nA01,oui", "cp1252", "Windows-1252"),
    ],
)
def test_manual_multilingual_encodings(text: str, encoding: str, choice: str) -> None:
    frame, used_encoding, _ = app.load_table(
        "responses.csv",
        text.encode(encoding),
        encoding_choice=choice,
    )
    assert frame.shape == (1, 2)
    assert frame.iloc[0, 1] in {"同意", "동의", "oui"}
    assert used_encoding is not None


@pytest.mark.parametrize(
    ("extension", "delimiter"),
    [("responses.csv", ","), ("responses.tsv", "\t"), ("responses.txt", ";")],
)
def test_detects_common_delimiters(extension: str, delimiter: str) -> None:
    raw = f"respondent{delimiter}item_a{delimiter}item_b\nA01{delimiter}1{delimiter}2\n"
    frame, _, _ = app.load_table(extension, raw.encode("utf-8"))
    assert list(frame.columns) == ["respondent", "item_a", "item_b"]
    assert frame.iloc[0].tolist() == ["A01", 1, 2]


def test_excel_sheet_selection_from_memory() -> None:
    workbook = io.BytesIO()
    with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
        pd.DataFrame({"題目": [1]}).to_excel(writer, sheet_name="資料", index=False)
        pd.DataFrame({"題目": [2]}).to_excel(writer, sheet_name="第二份", index=False)
    workbook.seek(0)
    assert app.list_sheets("survey.xlsx", workbook.getvalue()) == ["資料", "第二份"]
    frame, _, _ = app.load_table(
        "survey.xlsx", workbook.getvalue(), sheet_name="第二份"
    )
    assert frame["題目"].tolist() == [2]


@pytest.mark.parametrize(
    ("file_name", "raw"),
    [
        ("responses.json", '[{"Q1": 1, "地區": "臺灣"}]'),
        ("responses.jsonl", '{"Q1": 1, "地區": "臺灣"}\n{"Q1": 2, "地區": "한국"}\n'),
    ],
)
def test_json_and_json_lines_exports(file_name: str, raw: str) -> None:
    frame, encoding, _ = app.load_table(file_name, raw.encode("utf-8"))
    expected = [1, 2] if file_name.endswith("jsonl") else [1]
    assert frame["Q1"].tolist() == expected
    assert encoding == "utf-8"
    assert frame["地區"].tolist()[0] == "臺灣"


def test_real_spss_file_can_be_loaded_from_memory(tmp_path) -> None:
    pyreadstat = pytest.importorskip("pyreadstat")
    source = tmp_path / "sample.sav"
    pyreadstat.write_sav(
        pd.DataFrame({"q1": [1.0, 2.0]}),
        str(source),
        column_labels=["滿意度"],
    )
    frame, _, labels = app.load_table("sample.sav", source.read_bytes())
    assert frame["q1"].tolist() == [1.0, 2.0]
    assert labels["q1"] == "滿意度"


def test_skips_export_preamble_and_reports_original_row_position() -> None:
    raw = "Google Forms response export\nGenerated 2026-12-16\nID,Q1,Q2\nA01,,1\n"
    frame, _, _ = app.load_table(
        "forms.csv", raw.encode("utf-8"), header_row=3
    )
    assert list(frame.columns) == ["ID", "Q1", "Q2"]
    report = app.make_review_report(frame, ["Q1", "Q2"], "ID", 50, 2, header_row=3)
    assert report["資料列位置"].tolist() == [4]


def test_preserves_zero_padded_codes_and_reads_decimal_comma() -> None:
    raw = "ID;code;amount\nA01;01;1.234,50\nA02;02;2.000,00\n"
    frame, _, _ = app.load_table(
        "responses.txt",
        raw.encode("utf-8"),
        encoding_choice="UTF-8",
        delimiter_choice="分號 ;",
        decimal_mark=",",
        thousands_mark=".",
    )
    assert frame["code"].tolist() == ["01", "02"]
    assert frame["amount"].tolist() == pytest.approx([1234.5, 2000.0])


def test_review_handles_one_or_two_items_without_straightline_flag() -> None:
    data = pd.DataFrame({"q1": [1, 2], "q2": [1, None]})
    report = app.make_review_report(data, ["q1", "q2"], None, 50, 2)
    assert "已回答題目均為相同答案" not in " ".join(
        report.get("待人工複核原因", pd.Series(dtype=str)).tolist()
    )
    assert report["資料列位置"].tolist() == [3]


def test_statistical_file_reader_preserves_unicode_variable_labels(monkeypatch) -> None:
    expected = pd.DataFrame({"q1": [1, 2]})
    fake_metadata = types.SimpleNamespace(
        column_names_to_labels={"q1": "滿意度題目"}
    )
    fake_reader = types.SimpleNamespace(
        read_sav=lambda stream: (expected, fake_metadata)
    )
    monkeypatch.setitem(sys.modules, "pyreadstat", fake_reader)
    frame, encoding, labels = app.load_table("survey.sav", b"mock SAV bytes")
    assert frame.equals(expected)
    assert encoding is None
    assert labels == {"q1": "滿意度題目"}


def test_analysis_bundle_maps_unicode_and_runs_python_script(tmp_path) -> None:
    data = pd.DataFrame(
        {
            "受試者編號": ["ID-1", "ID-2", "ID-3"],
            "滿意度（總體）": [5, 4, None],
            "地區 / Region": ["臺灣", "한국", "臺灣"],
        }
    )
    archive = app.make_analysis_bundle(
        data,
        ["滿意度（總體）", "地區 / Region"],
        {"滿意度（總體）": "整體滿意程度"},
    )
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        names = set(zipped.namelist())
        assert {
            "analysis_data.csv",
            "analysis_data_R.csv",
            "analysis_data_Python.csv",
            "analysis_data_SPSS.csv",
            "analysis_data_AMOS.csv",
            "analysis_data_MATLAB.csv",
            "variable_dictionary.csv",
            "analysis_schema.json",
            "survey_data_report.html",
            "variable_profile.csv",
            "descriptive_summary.csv",
            "categorical_frequencies.csv",
            "review_flags.csv",
            "review_settings.json",
            "analysis_python.py",
            "analysis_R.R",
            "analysis_spss.sps",
            "analysis_matlab.m",
        } <= names
        schema = json.loads(zipped.read("analysis_schema.json"))
        assert schema["id_values_included"] is False
        assert schema["numeric_variables"] == ["v0001"]
        assert schema["AMOS_numeric_variables"] == ["v0001"]
        assert not zipped.read("analysis_data_AMOS.csv").startswith(b"\xef\xbb\xbf")
        dictionary = zipped.read("variable_dictionary.csv").decode("utf-8-sig")
        assert "滿意度（總體）" in dictionary
        assert "受試者編號" not in dictionary
        assert "整體滿意程度" in zipped.read("analysis_spss.sps").decode("utf-8-sig")
        report_frequencies = pd.read_csv(
            io.BytesIO(zipped.read("categorical_frequencies.csv")),
            encoding="utf-8-sig",
        )
        assert "滿意度（總體）" in report_frequencies["題目欄位"].tolist()
        amos_data = pd.read_csv(
            io.BytesIO(zipped.read("analysis_data_AMOS.csv")),
            encoding="utf-8-sig",
        )
        assert list(amos_data.columns) == ["v0001"]
        report_html = zipped.read("survey_data_report.html").decode("utf-8")
        assert "問卷資料描述報告" in report_html
        assert "地區 / Region" in report_html
        for script_name in ("analysis_R.R", "analysis_spss.sps", "analysis_matlab.m"):
            assert zipped.read(script_name)

        run_dir = tmp_path / "package"
        run_dir.mkdir()
        for filename in (
            "analysis_data_Python.csv",
            "analysis_python.py",
            "analysis_data_R.csv",
            "analysis_R.R",
        ):
            (run_dir / filename).write_bytes(zipped.read(filename))

    result = subprocess.run(
        [sys.executable, "analysis_python.py"],
        cwd=run_dir,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Saved analysis_summary_python.csv" in result.stdout
    summary = pd.read_csv(run_dir / "analysis_summary_python.csv")
    numeric = summary.loc[summary["variable"] == "v0001"].iloc[0]
    assert numeric["n"] == 2
    assert numeric["missing"] == 1
    assert numeric["mean"] == pytest.approx(4.5)
    py_frequencies = pd.read_csv(run_dir / "analysis_frequencies_python.csv")
    py_numeric_frequencies = py_frequencies.loc[
        py_frequencies["variable"] == "v0001"
    ]
    assert pd.to_numeric(py_numeric_frequencies["value"]).tolist() == [4.0, 5.0]

    rscript = shutil.which("Rscript")
    if rscript:
        r_result = subprocess.run(
            [rscript, "analysis_R.R"],
            cwd=run_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        assert "Saved analysis_summary_R.csv" in r_result.stdout
        r_summary = pd.read_csv(run_dir / "analysis_summary_R.csv")
        r_numeric = r_summary.loc[r_summary["variable"] == "v0001"].iloc[0]
        assert r_numeric["n"] == 2
        assert r_numeric["missing"] == 1
        assert r_numeric["mean"] == pytest.approx(4.5)
        r_frequencies = pd.read_csv(run_dir / "analysis_frequencies_R.csv")
        r_numeric_frequencies = r_frequencies.loc[
            r_frequencies["variable"] == "v0001"
        ]
        assert pd.to_numeric(r_numeric_frequencies["value"]).tolist() == [4, 5]


def test_bundle_includes_codebook_findings_and_scale_diagnostics() -> None:
    data = pd.DataFrame(
        {
            "題目一": [1, 2, 3, 4],
            "題目二": [4, 3, 2, 99],
            "題目三": [4, 3, 2, 1],
        }
    )
    codebook = parse_codebook(
        pd.DataFrame(
            [
                {
                    "variable": variable,
                    "question_text": f"服務題目 {index}",
                    "question_type": "numeric",
                    "min_value": "1",
                    "max_value": "4",
                    "scale_name": "服務量表",
                    "required": "true" if variable == "題目二" else "false",
                    "missing_codes": "99" if variable == "題目二" else "",
                    "reverse_scored": "true" if variable != "題目一" else "false",
                }
                for index, variable in enumerate(data.columns, start=1)
            ],
            columns=CODEBOOK_COLUMNS,
        ).to_csv(index=False).encode("utf-8-sig"),
        list(data.columns),
    )
    findings = make_codebook_findings(data, codebook)
    scales, items = make_scale_diagnostics(data, codebook, list(data.columns))
    review = app.make_review_report(
        data,
        list(data.columns),
        None,
        100,
        3,
        codebook_findings=findings,
    )
    package = app.make_analysis_bundle(
        data,
        list(data.columns),
        review_report=review,
        review_settings={"codebook_enabled": True, "automatic_exclusions": False},
        codebook=codebook,
        codebook_findings=findings,
        scale_summary=scales,
        item_diagnostics=items,
    )

    with zipfile.ZipFile(io.BytesIO(package)) as zipped:
        assert {
            "questionnaire_codebook.csv",
            "codebook_findings.csv",
            "scale_reliability.csv",
            "scale_item_diagnostics.csv",
        } <= set(zipped.namelist())
        finding_text = zipped.read("codebook_findings.csv").decode("utf-8-sig")
        assert "題目二" in finding_text
        assert "99" not in finding_text
        exported_source = pd.read_csv(
            io.BytesIO(zipped.read("analysis_data.csv")),
            encoding="utf-8-sig",
        )
        assert exported_source["v0002"].iloc[-1] == 99
        descriptive = pd.read_csv(
            io.BytesIO(zipped.read("descriptive_summary.csv")),
            encoding="utf-8-sig",
        )
        question_two = descriptive.loc[
            descriptive["題目欄位"] == "題目二"
        ].iloc[0]
        assert question_two["缺失"] == 1
        scale_text = zipped.read("scale_reliability.csv").decode("utf-8-sig")
        assert "服務量表" in scale_text
        report_html = zipped.read("survey_data_report.html").decode("utf-8")
        assert "Cronbach's alpha" in report_html
        assert "題目字典檢查明細" in report_html


