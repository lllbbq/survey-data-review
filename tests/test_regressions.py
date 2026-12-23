"""One test per defect found in the December 2026 review."""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from helpers import answers, book as codebook, flags, package, read, review, survey_of, table, unpack
from survey_data_review import checks, files, inspection, verification
from survey_data_review.i18n import Problem
from survey_data_review.package import package_files
from survey_data_review.summaries import HIDDEN_UNLISTED

ROOT = Path(__file__).resolve().parent.parent
CJK = re.compile(r"[\u3400-\u9fff]")


def load(raw: str | bytes, name: str = "a.csv", **options: object) -> pd.DataFrame:
    return read(raw, name, **options).frame


# Importing


def test_declared_numeric_item_survives_stray_text(tmp_path) -> None:
    data = read("id,q1\n1,5\n2,4\n3,n/a\n4,3\n5,oops\n")
    book = codebook("variable,question_type,missing_codes\nq1,numeric,n/a\n")
    folder = unpack(package(data, ["q1"], book), tmp_path)
    assert table(folder, "descriptive_summary.csv")["平均數"][0] == 4
    assert table(folder, "analysis_data_AMOS.csv")["v0001"].count() == 3
    assert answers(data, book).findings["資料列位置"].tolist() == [6]
    assert "1 個答案無法轉成數字" in str(answers(data, book).notices(["q1"])["說明"][0])


def test_stray_text_is_reported_without_a_codebook() -> None:
    data = load("q1,q2,q3\n5,very good,５\n4,fine,４\nsecret,ok,３\n")
    notices = answers(data).notices(["q1", "q2", "q3"])
    assert notices["題目欄位"].tolist() == ["q1", "q3"]
    assert "secret" not in notices.to_string()


def test_full_width_digits_are_numbers_when_declared() -> None:
    data = load("q1\n５\n４\n")
    prepared = answers(data, codebook("variable,question_type\nq1,numeric\n")).prepared
    assert prepared["q1"].tolist() == [5, 4]


SURVEYMONKEY = "ID,How satisfied?,,Comment\n,Service,Price,Open-Ended Response\n1,5,4,ok\n2,3,3,no\n"


def test_two_header_rows_are_joined() -> None:
    survey = read(SURVEYMONKEY, header_rows=2)
    data = survey.frame
    assert list(data.columns) == [
        "ID", "How satisfied? - Service", "How satisfied? - Price", "Comment",
    ]
    assert data["How satisfied? - Service"].tolist() == [5, 3]
    assert survey.row_numbers == [3, 4]


def test_two_header_rows_are_suspected() -> None:
    assert read(SURVEYMONKEY).second_header_likely
    assert not read("ID,Q1\n,5\n2,3\n").second_header_likely


def test_two_header_rows_in_excel() -> None:
    workbook = io.BytesIO()
    pd.DataFrame(
        [["ID", "How?", None], [None, "A", "B"], [1, 5, 4], [2, 3, None]]
    ).to_excel(workbook, header=False, index=False)
    data = load(workbook.getvalue(), "a.xlsx", header_rows=2)
    assert list(data.columns) == ["ID", "How? - A", "How? - B"]
    assert data["How? - B"].mean() == 4


def test_blank_lines_do_not_shift_row_numbers() -> None:
    data = read("note\n\nid,q1,q2\n1,1,2\n\n2,,\n", header_row=3)
    report = flags(data, ["q1", "q2"], missing_threshold=50)
    assert report["資料列位置"].tolist() == [6]
    book = codebook("variable,question_type,required\nq1,numeric,yes\n")
    findings = answers(data, book).findings
    assert findings["資料列位置"].tolist() == [6]


def test_line_breaks_inside_answers_keep_spreadsheet_rows() -> None:
    data = read('id,q1,q2\n1,"a\nb",2\n2,,\n')
    report = flags(data, ["q1", "q2"], missing_threshold=50)
    assert report["資料列位置"].tolist() == [3]


def test_rows_wider_than_the_header_are_rejected() -> None:
    with pytest.raises(ValueError, match="第 3 列"):
        load("a,b\n1,2\n1,2,3\n")
    assert load("a,b,\n1,2,\n").shape == (1, 2)


def test_na_text_and_leading_zeroes_survive_excel_and_json() -> None:
    workbook = io.BytesIO()
    pd.DataFrame({"q": ["None", "N/A", "yes"], "code": ["01", "02", "03"]}).to_excel(
        workbook, index=False
    )
    data = load(workbook.getvalue(), "a.xlsx")
    assert data["q"].tolist() == ["None", "N/A", "yes"]
    assert data["code"].tolist() == ["01", "02", "03"]
    data = load('[{"q": "05", "n": 1}, {"q": "03", "n": 2}]', "a.json")
    assert data["q"].tolist() == ["05", "03"]
    assert data["n"].tolist() == [1, 2]


def test_excel_keeps_numbers_dates_and_gaps() -> None:
    workbook = io.BytesIO()
    pd.DataFrame(
        {"n": [1, None, 3], "d": pd.to_datetime(["2026-01-01"] * 3), "t": ["a", "b", "c"]}
    ).to_excel(workbook, index=False)
    data = load(workbook.getvalue(), "a.xlsx")
    assert data["n"].sum() == 4
    assert pd.api.types.is_datetime64_any_dtype(data["d"])


def test_an_item_nobody_answered_breaks_nothing(tmp_path) -> None:
    from survey_data_review import models, quality

    raw = "id,q1,comment\n" + "".join(f"{n},{n % 5 + 1},\n" for n in range(1, 41))
    survey = read(raw)
    columns = inspection.describe_columns(survey)
    assert columns[2]["answered"] == 0
    quality.analyze(survey)
    models.evidence(survey, columns)
    assert package(survey, ["q1", "comment"])


def test_the_word_inf_is_text_and_marks_can_be_undone() -> None:
    assert not pd.api.types.is_numeric_dtype(load("q\ninf\n")["q"].dtype)
    mark = "'"
    marked = [files.guard(text) for text in ("=x", mark + "=x", mark + "x", "-5")]
    assert marked == [mark + "=x", mark * 2 + "=x", mark + "x", "-5"]


# Statistics


def make_package(tmp_path: Path) -> Path:
    data = pd.DataFrame(
        {
            "分數": [1, 2, 3, 99],
            "意見": ["非常同意", "=1+1", "第一行\n第二行", "매우 그렇다"],
        }
    )
    book = codebook("variable,question_type,missing_codes\n分數,numeric,99\n意見,text,\n")
    labels = {"分數": {1.0: "同意", 2.0: "it's fine"}}
    return unpack(
        package(survey_of(data, value_labels=labels), ["分數", "意見"], book), tmp_path,
    )


def test_python_script_matches_report(tmp_path) -> None:
    folder = make_package(tmp_path)
    subprocess.run([sys.executable, folder / "analysis_python.py"], check=True)
    assert table(folder, "descriptive_summary.csv")["平均數"][0] == 2
    assert table(folder, "analysis_summary_python.csv")["mean"][0] == 2
    assert table(folder, "analysis_data.csv")["v0001"].tolist() == [1, 2, 3, 99]


@pytest.mark.skipif(not shutil.which("Rscript"), reason="R is not installed")
def test_r_script_matches_report(tmp_path) -> None:
    folder = make_package(tmp_path)
    subprocess.run(["Rscript", "analysis_R.R"], cwd=folder, check=True)
    assert table(folder, "analysis_summary_R.csv")["mean"][0] == 2


@pytest.mark.skipif(not shutil.which("pspp"), reason="PSPP is not installed")
def test_spss_syntax_keeps_whole_answers(tmp_path) -> None:
    pyreadstat = pytest.importorskip("pyreadstat")
    folder = make_package(tmp_path)
    result = subprocess.run(
        ["pspp", "-o", "out.txt", "analysis_spss.sps"],
        cwd=folder, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    data, metadata = pyreadstat.read_sav(str(folder / "analysis_data_from_syntax.sav"))
    assert data["v0001"].mean() == 2
    assert data["v0002"].tolist() == ["非常同意", "'=1+1", "第一行 第二行", "매우 그렇다"]
    assert metadata.variable_value_labels["v0001"][2.0] == "it's fine"


def test_spss_width_counts_bytes(tmp_path) -> None:
    folder = unpack(package(pd.DataFrame({"q": ["非常同意"]})), tmp_path)
    assert "v0001 A12" in (folder / "analysis_spss.sps").read_text(encoding="utf-8-sig")


def test_alpha_if_deleted_uses_the_same_complete_rows() -> None:
    data = pd.DataFrame(
        {"a": [1, 2, 3, 4, 5, 2], "b": [2, 2, 3, 5, 4, 1], "c": [1, 3, 3, 4, None, None]}
    )
    book = codebook("variable,question_type,scale_name\na,numeric,S\nb,numeric,S\nc,numeric,S\n")
    items = review(data, codebook=book).scales.items
    # Rows 1-4 of a and b: variances 5/3 and 2, variance of the sum 7.
    assert items["刪除此題後 alpha"][2] == pytest.approx(2 * (1 - (5 / 3 + 2) / 7))


# Privacy and spreadsheet safety


def test_report_hides_open_answers(tmp_path) -> None:
    data = pd.DataFrame(
        {
            "comment": ["My name is Kim, 010-0000-0000", "ok", "ok", "ok"],
            "phone": [1012345678, 1012345679, 1012345670, 1012345671],
            "color": ["red", "red", "blue", "blue"],
        }
    )
    folder = unpack(package(data), tmp_path)
    for name in ("survey_data_report.html", "categorical_frequencies.csv"):
        text = (folder / name).read_text(encoding="utf-8")
        assert "Kim" not in text
        assert "red" in text and "blue" in text
    assert "phone" not in table(folder, "categorical_frequencies.csv")["題目欄位"].tolist()


def test_declared_options_hide_other_answers_and_split_choices() -> None:
    data = pd.DataFrame({"q": ["A;B", "A", "A;my own words"]})
    book = codebook(
        "variable,question_type,allowed_values,multi_select_separator\nq,multi_select,A|B,;\n"
    )
    counts = review(data, codebook=book).frequencies
    assert counts.set_index("答案類別")["次數"].to_dict() == {
        "A": 3, "B": 1, HIDDEN_UNLISTED: 1,
    }


def test_exports_disarm_formulas_but_keep_numbers(tmp_path) -> None:
    data = pd.DataFrame({"=x": ['=HYPERLINK("http://x")', "@a", "-5", "-"], "n": [-1, 2, 3, 4]})
    folder = unpack(package(data), tmp_path)
    for name in ("analysis_data.csv", "analysis_data_R.csv", "analysis_data_SPSS.csv"):
        exported = pd.read_csv(folder / name, dtype=str, encoding="utf-8-sig")
        assert exported["v0001"].tolist() == ["'=HYPERLINK(\"http://x\")", "'@a", "-5", "-"]
        assert exported["v0002"][0] == "-1"
    assert table(folder, "variable_dictionary.csv")["original_column_name"][0] == "'=x"


# Explanations


def test_scale_notes_explain_what_was_left_out() -> None:
    data = pd.DataFrame({"a": [1, 2, 3, 9], "b": [2, 2, 3, 4], "c": ["x", "y", "z", "x"]})
    book = codebook(
        "variable,question_type,scale_name,min_value,max_value\n"
        "a,numeric,S,1,5\nb,numeric,S,1,5\nc,single_select,T,,\n"
    )
    notes = review(data, codebook=book).scales.notes.astype(str).groupby("量表")["說明"].apply(" ".join)
    assert "1 個不符規格" in notes["S"]
    assert "不是 numeric：c" in notes["T"]


def test_spss_value_labels_are_kept(tmp_path) -> None:
    pyreadstat = pytest.importorskip("pyreadstat")
    source = tmp_path / "x.sav"
    pyreadstat.write_sav(
        pd.DataFrame({"q": [1.0, 2.0]}), str(source),
        variable_value_labels={"q": {1: "同意", 2: "不同意"}},
    )
    data = read(source.read_bytes(), "x.sav")
    folder = unpack(package(data), tmp_path / "out")
    assert table(folder, "value_labels.csv")["label"].tolist() == ["同意", "不同意"]
    assert "1（同意）" in (folder / "survey_data_report.html").read_text(encoding="utf-8")


# Response quality


def test_identical_answers_are_checked_together_for_short_scales() -> None:
    data = pd.DataFrame(
        {
            "a1": [3, 1, 4], "a2": [3, 2, 4], "a3": [3, 3, 4],
            "b1": [5, 5, 4], "b2": [5, 5, 4], "b3": [5, 5, 4],
            "gender": [1, 2, 1],
        }
    )
    rows = "".join(f"{name},numeric,{name[0].upper()}\n" for name in data.columns[:6])
    book = codebook("variable,question_type,scale_name\n" + rows)
    items = list(data.columns)
    groups = checks.straightline_groups(items, [], answers(data, book).specs)
    assert groups == {"": items[:6]}
    # Many real respondents answer three or four related items alike; that alone is no flag.
    report = flags(data, items, book, missing_threshold=100)
    assert report["資料列位置"].tolist() == [4]


def test_a_long_scale_is_checked_by_itself() -> None:
    data = pd.DataFrame({f"a{i}": [3, i % 5] for i in range(6)} | {f"b{i}": [i, i] for i in (1, 2, 3)})
    rows = "".join(f"{name},numeric,{name[0].upper()}\n" for name in data.columns)
    items = list(data.columns)
    book = codebook("variable,question_type,scale_name\n" + rows)
    groups = checks.straightline_groups(items, [], answers(data, book).specs)
    assert groups == {"A": items[:6]}
    chosen = checks.straightline_groups(items, items[6:], answers(data, book).specs, True)
    assert chosen == {"A": items[:6], checks.OTHER_ITEMS: items[6:]}
    report = flags(data, items, book, missing_threshold=100)
    assert report["資料列位置"].tolist() == [2] and "「A」" in report["待人工複核原因"][0]


def test_rating_items_are_suggested_without_background_items() -> None:
    data = pd.DataFrame(
        {
            "gender": [1, 2, 1, 2], "age": [23, 31, 45, 52],
            "q1": [1, 3, 5, 2], "q2": [2, 4, 5, 1],
            "t1": ["그렇다", "보통", "아니다", "보통"], "t2": ["보통", "그렇다", "그렇다", "아니다"],
            "city": ["Seoul", "Gwangju", "Busan", "Seoul"],
        }
    )
    assert checks.suggest_rating_items(data, list(data.columns)) == ["q1", "q2", "t1", "t2"]


def test_longest_run_stops_at_blanks() -> None:
    data = pd.DataFrame({"a": [1, 1], "b": [1, None], "c": [1.0, 1], "d": [2, 1]})
    assert checks.longest_run(data, list("abcd")).tolist() == [3, 2]
    report = flags(data, missing_threshold=100, rating_items=list("abcd"), run_threshold=3)
    assert report["最長連續相同答案"].tolist() == [3]


def test_completion_times() -> None:
    texts = ["123", "123秒", "2分5秒", "3분 10초", "2:05", "00:05:12", "1h 2m", "soon", None, "-4"]
    parsed = checks.parse_durations(pd.Series(texts, dtype=object))
    assert parsed[:7].tolist() == [123, 123, 125, 190, 125, 312, 3720]
    assert parsed[7:].isna().all()
    between = checks.durations_between(
        pd.Series(["2026/12/23 上午 11:59:00", "12/01/2026 10:00:00 AM"]),
        pd.Series(["2026/12/23 下午 12:01:00", "12/01/2026 9:00:00 AM"]),
    )
    assert between[0] == 120 and pd.isna(between[1])
    report = flags(pd.DataFrame({"q": [1, 2], "time": [20, 200]}), ["q"], duration_column="time", minimum_seconds=60)
    assert report["作答時間（秒）"].tolist() == [20]


def test_attention_checks_flag_wrong_and_blank_answers() -> None:
    data = pd.DataFrame({"q": [3, 4, None]})
    book = codebook("variable,question_type,attention_answer\nq,numeric,3\n")
    findings = answers(data, book).findings
    assert findings["資料列位置"].tolist() == [3, 4]
    assert set(findings["檢查項目"]) == {"注意力檢測題未通過"}


# Language


def test_errors_and_reasons_are_translated() -> None:
    for raw, options in (("a\n1,2\n", {}), ("a\n1\n", {"header_row": 9})):
        with pytest.raises(Problem) as caught:
            load(raw, **options)
        assert not CJK.search(caught.value.message.told("en"))
    for rows in (
        "variable,bad\nq,1\n", "variable\nq\nq\n", "variable,question_type\nq,odd\n",
        "variable,required\nq,maybe\n", "variable,min_value\nq,x\n",
        "variable,question_type,min_value,max_value\nq,numeric,5,1\n",
    ):
        with pytest.raises(Problem) as caught:
            codebook(rows)
        assert not CJK.search(caught.value.message.told("en"))


def test_english_package_has_no_chinese(tmp_path) -> None:
    data = pd.DataFrame({
        "a": [1, 1, 9, None], "b": [1, 1, 2, None], "c": [1, 1, 3, 4], "t": ["x", "x", "y", None],
        "n": ["1", "2", "3", "x"], "time": [1, 1, 1, 1], "id": ["p", "p", "q", "r"],
    })
    book = codebook(
        "variable,question_type,scale_name,min_value,max_value,required,attention_answer\n"
        "a,numeric,S,1,5,yes,\nb,numeric,S,1,5,,\nc,numeric,S,1,5,,1\nt,single_select,T,,,,\n"
    )
    given = package(
        data, ["a", "b", "c", "t", "n"], book, "en", id_column="id", missing_threshold=50, rating_items=["a", "b", "c"],
        run_threshold=2, duration_column="time", minimum_seconds=5,
    )
    folder = unpack(given, tmp_path)
    for path in folder.iterdir():
        found = CJK.findall(path.read_bytes().decode("utf-8", errors="ignore"))
        assert not found, (path.name, found[:20])


def test_a_multi_select_item_with_only_separators() -> None:
    survey = read("q,r\n;,1\n; ;,2\n")
    rows = "variable,question_type,multi_select_separator\nq,multi_select,;\n"
    made = package_files(review(survey, ["q", "r"], codebook(rows)))
    assert verification.verify(made, survey.frame)["passed"]


# December 2026, second review


def test_a_scale_without_bounds_is_scored_beside_one_with_bounds() -> None:
    """pandas used to turn the missing bounds into NaN, which never equals itself."""
    data = read("a1,a2,b1,b2\n1,2,3,4\n5,4,2,1\n")
    rules = codebook(
        "variable,question_type,min_value,max_value,scale_name\n"
        "a1,numeric,1,5,A\na2,numeric,1,5,A\nb1,numeric,,,B\nb2,numeric,,,B\n"
    )
    found = review(data, codebook=rules).scales
    assert list(found.scores) == ["A", "B"]
    assert found.scores["B"].tolist() == [3.5, 1.5]


def test_an_option_that_is_rare_in_one_item_does_not_block_the_package() -> None:
    know = "I do not know what it is"
    data = pd.DataFrame({"a": [know, know, "yes", "yes"], "b": [know, "yes", "yes", "yes"]})
    result = verification.verify(package(data), survey_of(data).frame)
    assert result["passed"], result


@pytest.mark.parametrize(
    ("raw", "columns"),
    [
        ("id|a|b\n1|x, y|5\n2|p, q|4\n", ["id", "a", "b"]),
        ("a;b\n1,5;2,5\n3,5;4,5\n", ["a", "b"]),
        ("Export of 2026, December\n\nid;q\n1;a, b\n2;c, d\n", ["id", "q"]),
        ("where\nweb;tv\nweb;tv;ad\n", ["where"]),
        ("id,where\n1,web;tv\n2,ad;tv\n", ["id", "where"]),
    ],
)
def test_the_separator_is_found_by_the_shape_of_the_table(raw: str, columns: list[str]) -> None:
    assert list(read(raw, header_row=3 if raw.startswith("Export") else 1).frame.columns) == columns


def test_very_long_answers_can_be_read() -> None:
    assert len(load("a,b\n" + "x" * 200_000 + ",1\n")["a"][2]) == 200_000


def test_spss_shows_long_numbers_in_full(tmp_path) -> None:
    pyreadstat = pytest.importorskip("pyreadstat")
    folder = unpack(package(pd.DataFrame({"n": [12345678901, 2], "x": [1.5, 123456.789]})), tmp_path)
    _, metadata = pyreadstat.read_sav(str(folder / "analysis_data.sav"))
    assert metadata.original_variable_types == {"v0001": "F12.0", "v0002": "F12.4"}


def test_an_unreadable_workbook_gets_a_clear_message() -> None:
    with pytest.raises(Problem, match="未損壞"):
        read(b"not a workbook", "a.xlsx")


def _large_survey() -> tuple[pd.DataFrame, pd.DataFrame]:
    """120 rating items with long Korean questions and labels, a category, and an open question."""
    scale = ["전혀 그렇지 않다고 생각한다", "그렇지 않다고 생각한다", "보통이라고 생각한다", "그렇다고 생각한다", "매우 그렇다고 생각한다"]
    data = {f"나는 이 서비스를 이용하면서 '항상' 만족스러운 경험을 했다고 생각하며 주변 사람들에게도 추천하고 싶다 {i}": [
        scale[(i + row) % 5] for row in range(10)
    ] for i in range(120)}
    data |= {"성별": ["남", "여"] * 5, "의견": [f"개인 의견 {row}" for row in range(10)]}
    codes = "|".join(f"{text}={number}" for number, text in enumerate(scale, 1))
    rows = "".join(f'"{name}",numeric,1,5,S,{codes}\n' for name in list(data)[:120])
    return pd.DataFrame(data), codebook(
        "variable,question_type,min_value,max_value,scale_name,value_codes\n" + rows
        + "성별,single_select,,,,남=1|여=2\n의견,text,,,,\n"
    )


@pytest.mark.skipif(not shutil.which("pspp"), reason="PSPP is not installed")
def test_spss_syntax_gives_the_same_file_for_a_large_survey(tmp_path) -> None:
    import pyreadstat

    data, rules = _large_survey()
    folder = unpack(package(data, None, rules), tmp_path)
    syntax = (folder / "analysis_spss.sps").read_bytes()
    assert max(map(len, syntax.splitlines())) <= 256
    subprocess.run(["pspp", "-o", "out.txt", "analysis_spss.sps"], cwd=folder, check=True)
    direct, about = pyreadstat.read_sav(str(folder / "analysis_data.sav"))
    imported, about_imported = pyreadstat.read_sav(str(folder / "analysis_data_from_syntax.sav"))
    pd.testing.assert_frame_equal(direct, imported)
    assert about.column_labels == about_imported.column_labels
    assert about.variable_value_labels == about_imported.variable_value_labels
    assert about.variable_measure == about_imported.variable_measure
    numbers = [name for name, kind in about.original_variable_types.items() if kind.startswith("F")]
    assert all(about.original_variable_types[n] == about_imported.original_variable_types[n] for n in numbers)
    assert "개인 의견" not in (folder / "out.txt").read_text(encoding="utf-8")


def test_scripts_do_not_list_open_answers(tmp_path) -> None:
    data, rules = _large_survey()
    folder = unpack(package(data, None, rules), tmp_path)
    subprocess.run([sys.executable, "analysis_python.py"], cwd=folder, check=True)
    counts = table(folder, "analysis_frequencies_python.csv")
    summary = table(folder, "analysis_summary_python.csv")
    assert "v0121" in set(counts["variable"]) and "v0122" not in set(counts["variable"])
    assert summary.set_index("variable").loc["v0122", "n"] == 10
