"""One test per defect found when the whole code was read again for version 0.2.2."""

from __future__ import annotations

import copy
import io
import json
import random
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from helpers import answers, book, read, review
from survey_data_review import cli, design, quality, verification
from survey_data_review.answer_scales import number_in
from survey_data_review.codebook import parse_codebook
from survey_data_review.design import cli as design_cli
from survey_data_review.design import link, output, rules
from survey_data_review.files import csv_export
from survey_data_review.package import VerificationError, add_verification, package_files
from survey_data_review.verification import _written_score, _word

ROOT = Path(__file__).resolve().parent.parent


def checked(found, lang: str = "en") -> dict[str, bytes]:
    files = package_files(found, lang)
    add_verification(files, found)
    return files


def run(main, capsys, *args: object) -> dict:
    main(list(map(str, args)))
    return json.loads(capsys.readouterr().out)


# Options whose wording is a number

KIDS = "variable,question_type,value_codes\nKIDS,single_select,0=1|1=2|2=3|3 or more=4\n"


@pytest.mark.parametrize(
    ("given", "wanted"),
    [
        ([1, 2, 3, 4, 4], [1, 2, 3, 4, 4]),  # 4 is only a code
        ([0, 1, 2, 1, 0], [1, 2, 3, 2, 1]),  # 0 is only a wording
        (["0", "1", "3 or more"], [1, 2, 4]),
        ([1, 2, None, 4, 99], [1, 2, None, 4, None]),
    ],
)
def test_a_column_of_codes_is_not_read_as_wording(given: list, wanted: list) -> None:
    data = read(pd.DataFrame({"KIDS": pd.Series(given, dtype=object), "x": 1}).to_csv(index=False))
    codebook = book(KIDS.replace("value_codes\n", "value_codes,missing_codes\n").replace("=4\n", "=4,99\n"))
    found = review(data, codebook=codebook)
    assert [None if pd.isna(value) else value for value in found.answers.prepared["KIDS"]] == wanted
    checked(found)


def test_the_researcher_is_told_when_codes_and_wording_cannot_be_told_apart(tmp_path, capsys) -> None:
    (tmp_path / "d.csv").write_text("KIDS,x\n1,1\n2,1\n2,2\n")
    (tmp_path / "c.csv").write_text(KIDS)
    result = run(cli.main, capsys, "build", tmp_path / "d.csv", "--codebook", tmp_path / "c.csv", "--out", tmp_path / "p")
    assert {"code": "code_or_wording", "value": ["KIDS"]}.items() <= next(
        entry for entry in result["decisions"] if entry["code"] == "code_or_wording"
    ).items()
    assert "KIDS" in review(read("KIDS\n1\n2\n2\n"), codebook=book(KIDS)).notices["題目欄位"].tolist()


DRAFT = {
    "title": "T", "language": "en",
    "study": {"purpose": "p", "population": "x", "mode": "online", "minors": False, "ethics": "approved", "country": "KR"},
    "consent": dict.fromkeys(design.TEMPLATE["consent"], "text"),
    "scales": {"a": [{"code": code, "label": f"L{code}"} for code in range(1, 6)]},
    "sections": [{"title": "s", "questions": [
        {"code": "Q1", "text": "t", "type": "scale", "scale": "a", "source": {"match": "self_made"}},
    ]}],
}


def drafted(*questions: dict) -> tuple[dict, list[dict]]:
    raw = copy.deepcopy(DRAFT)
    raw["sections"][0]["questions"] += questions
    spec, issues = design.parse(json.dumps(raw).encode())
    assert spec is not None, issues
    return spec, design.check(spec)


def test_a_design_must_give_numbers_their_own_codes() -> None:
    options = [{"code": code, "label": label} for code, label in enumerate(["0", "1", "2", "3 or more"], start=1)]
    spec, issues = drafted({"code": "KIDS", "text": "Children?", "type": "single", "options": options})
    assert ("error", "number_codes", "KIDS") in {(issue["severity"], issue["code"], issue["where"]) for issue in issues}
    for option in options:
        option["code"] -= 1
    spec, issues = drafted({"code": "KIDS", "text": "Children?", "type": "single", "options": options})
    assert "number_codes" not in {issue["code"] for issue in issues}


def test_the_design_page_numbers_such_options_by_their_wording() -> None:
    from web.design_page import coded

    assert [entry["code"] for entry in coded("0 | 1 | 2 | 3 or more")] == [0, 1, 2, 3]
    assert [entry["code"] for entry in coded("Yes | No")] == [1, 2]
    assert [entry["code"] for entry in coded("10 | 20 | More")] == [10, 20, 21]
    assert [entry["code"] for entry in coded("5=Yes | No")] == [5, 2]


# An individual answer that is also an ordinary phrase


@pytest.mark.parametrize("answer", ["customer service", "descriptive statistics", "the opening hours", "Customer Service"])
def test_an_ordinary_phrase_does_not_block_the_package(answer: str) -> None:
    name = "How satisfied are you with our customer service?"
    data = read(f"{name},What should we improve?\n1,\n2,{answer}\n3,\n4,something else entirely\n")
    checked(review(data))


def test_a_label_or_file_name_does_not_block_the_package() -> None:
    survey = read("q1,q2\n1,\n2,service quality\n3,\n", name="service quality.csv")
    survey.labels = {"q1": "How do you rate our service quality today?"}
    checked(review(survey))


@pytest.mark.parametrize("name", ["scale_notes.csv", "survey_data_report.html", "review_flags.csv", "response_quality.md"])
def test_a_leaked_answer_still_blocks_the_package(name: str) -> None:
    found = review(read("q1,q2\n1,\n2,my own long story\n3,\n"))
    files = package_files(found, "en")
    files[name] = files.get(name, b"") + b"\nmy own long story"
    with pytest.raises(VerificationError, match="individual_text_private"):
        add_verification(files, found)


# Attention checks


@pytest.mark.parametrize("kind", ["single_select", "categorical", "numeric"])
@pytest.mark.parametrize("expected", ["2", "Agree"])
@pytest.mark.parametrize("given", [["Agree", "Disagree"], [2, 1]])
def test_an_attention_check_may_have_coded_answers(kind: str, expected: str, given: list) -> None:
    data = read(pd.DataFrame({"A": [given[0]] * 8 + [given[1], None], "B": range(10)}).to_csv(index=False))
    found = review(data, codebook=book(
        f"variable,question_type,value_codes,attention_answer\nA,{kind},Disagree=1|Agree=2,{expected}\nB,numeric,,\n"
    ))
    assert found.findings.loc[found.findings["rule"].eq("attention_failed"), "資料列位置"].tolist() == [10, 11]
    checked(found)


def test_a_missing_code_never_passes_an_attention_check() -> None:
    found = review(read("A\nskipped\nBlue\nRed\n"), codebook=book(
        "variable,question_type,value_codes,missing_codes,attention_answer\nA,single_select,Blue=1|*=9,skipped,skipped\n"
    ))
    assert len(found.findings) == 3
    checked(found)


def test_verification_counts_failed_attention_checks() -> None:
    found = review(read("A,B\n1,2\n2,2\n"), codebook=book("variable,question_type,attention_answer\nA,numeric,1\nB,numeric,\n"))
    files = package_files(found, "en")
    files["codebook_findings.csv"] = files["codebook_findings.csv"].splitlines()[0] + b"\n"
    assert not verification.verify(files, found.survey.frame)["passed"]


# Decimal commas and several choices


def test_a_decimal_comma_does_not_change_several_choices(tmp_path, capsys) -> None:
    raw = 'Q;M;L;N\n1;"1,3";"1,2,3";3,5\n2;"2,3";"1,3";4,0\n3;1;2;2,5\n4;"1,2";"1,2";3,0\n'
    survey = read(raw, decimal_mark=",")
    assert survey.frame["N"].tolist() == [3.5, 4, 2.5, 3]
    # Three numbers in one answer cannot be one decimal number.
    assert survey.frame["L"].tolist() == ["1,2,3", "1,3", "2", "1,2"]
    codebook = book("variable,question_type,multi_select_separator\nQ,numeric,\nM,multi_select,\",\"\nN,numeric,\n")
    found = review(survey, codebook=codebook)
    assert [(option, marks.tolist()) for option, marks in found.answers.choices["M"]] == [
        ("1", [1, 0, 1, 1]), ("2", [0, 1, 0, 1]), ("3", [1, 1, 0, 0])
    ]
    assert found.survey.frame["M"].tolist() == ["1,3", "2,3", "1", "1,2"]
    checked(found)
    # The package can be compared with its source later.
    (tmp_path / "d.csv").write_text(raw)
    (tmp_path / "c.csv").write_bytes(csv_export(codebook))
    args = ("build", tmp_path / "d.csv", "--codebook", tmp_path / "c.csv", "--decimal-mark", ",", "--out", tmp_path / "p")
    token = run(cli.main, capsys, *args)["confirmation_token"]
    assert run(cli.main, capsys, *args, "--confirm", token)["status"] == "ok"
    assert run(cli.main, capsys, "verify", tmp_path / "p", "--source", tmp_path / "d.csv")["passed"]


def test_a_possible_list_of_choices_is_pointed_out() -> None:
    survey = read('M;N\n"1,3";3,5\n"2,3";4,0\n1;2,5\n"1,2";3,0\n', decimal_mark=",")
    assert review(survey).notices["題目欄位"].tolist() == ["M"]


def test_a_thousands_comma_needs_groups_of_three() -> None:
    survey = read('M,N\n"1,3","1,234"\n"2,3","12,345,678"\n1,7\n', thousands_mark="comma")
    assert survey.frame["M"].tolist() == ["1,3", "2,3", "1"]
    assert survey.frame["N"].tolist() == [1234, 12345678, 7]


def test_class_codes_are_not_exponents() -> None:
    assert read("c,n\n1E1,1.5E+05\n2E1,2E-3\n1E2,7\n").frame["c"].tolist() == ["1E1", "2E1", "1E2"]


def test_long_codes_and_limits_keep_every_digit(tmp_path) -> None:
    data = read("DEPT,INCOME\nA,1234567\nB,2345678\nA,7654321\n")
    codebook = book("variable,question_type,value_codes,min_value,max_value\nDEPT,single_select,A=1234567|B=1234568,,\nINCOME,numeric,,1234567,7654321\n")
    found = review(data, codebook=codebook)
    assert not len(found.findings)
    files = checked(found)
    assert "1234567,A" in files["value_labels.csv"].decode() and "1234567 'A'" in files["analysis_spss.sps"].decode()
    from web.data_page import codebook_csv, make_table, table_from_codebook
    from survey_data_review.inspection import describe_columns

    table = table_from_codebook(make_table(describe_columns(data)), codebook)
    assert "1234567" in codebook_csv(table, None).decode() and "e+06" not in codebook_csv(table, None).decode()


# Digits of other scripts


@pytest.mark.parametrize("digits", ["٠١٢٣٤٥٦٧٨٩", "۰۱۲۳۴۵۶۷۸۹", "०१२३४५६७८९", "０１２３４５６７８９"])
def test_digits_of_every_script_are_numbers(digits: str) -> None:
    rows = "\n".join(f"{digits[value]},{digits[6 - value]}" for value in (1, 2, 3, 4, 5) * 2)
    found = review(read("A,B\n" + rows), codebook=book(
        "variable,question_type,min_value,max_value,scale_name\nA,numeric,1,5,S\nB,numeric,1,5,S\n"
    ))
    assert found.answers.prepared["A"].tolist() == [1, 2, 3, 4, 5] * 2
    assert not len(found.findings)
    checked(found)


@pytest.mark.parametrize("stray", ["1_2", "0x10", "1e400", "5 5", "٣٫٥", "--5", "½", "²", "5 -", "5 .5", "5 .", "٬"])
def test_a_stray_answer_never_blocks_the_package(stray: str) -> None:
    for rest in ("numeric,", "numeric,#"):
        checked(review(read(f"A,B\n1,1\n2,2\n{stray},3\n"), codebook=book(f"variable,question_type,value_codes\nA,{rest}\nB,numeric,\n")))


def test_both_readers_agree_on_the_score_in_an_answer() -> None:
    chance = random.Random(1)
    pieces = ["1", "5", "12", "05", "٥", " ", ".", "-", ")", "(", ":", "점", "agree", "~", "–", "點", "points"]
    for _ in range(20_000):
        text = "".join(chance.choices(pieces, k=chance.randint(1, 5)))
        assert number_in(text) == _written_score(_word(text)), text
    assert [number_in(text) for text in ("5점", "⑤ 매우 그렇다", "3. Agree", "Agree (4)", "1 – Never", "1–2 times", "1 ~ 2회")] == [
        5, 5, 3, 4, 1, None, None
    ]


# Pages


@pytest.fixture
def page() -> AppTest:
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    app.selectbox(key="language").set_value("en").run()
    return app


def give(app: AppTest, raw: str, name: str) -> None:
    app.file_uploader(key="survey-upload").set_value((name, raw.encode(), "text/csv")).run()
    assert not app.exception


def test_import_settings_belong_to_one_file(page: AppTest) -> None:
    give(page, "Q1,Q2\n,b\n1,2\n2,3\n", "first.csv")
    page.selectbox(key="header-rows").set_value(2).run()
    page.selectbox(key="delimiter").set_value("semicolon").run()
    give(page, "Q1,Q2\n5,6\n7,8\n9,1\n", "second.csv")
    assert page.selectbox(key="header-rows").value == 1 and page.selectbox(key="delimiter").value == "auto"
    assert any("3 responses, 2 columns" in entry.value for entry in page.subheader)


def scales_file() -> tuple[str, str]:
    chance = np.random.default_rng(1)
    mood = chance.normal(size=200)
    data = {
        name: np.clip(np.round(3 + mood + chance.normal(0, 0.7, 200)), 1, 5).astype(int)
        for name in [*(f"A{n}" for n in range(1, 7)), *(f"B{n}" for n in range(1, 4))]
    }
    rows = "".join(f"{name},numeric,1,5,{name[0]}\n" for name in data)
    return pd.DataFrame(data).to_csv(index=False), "variable,question_type,min_value,max_value,scale_name\n" + rows


def test_the_page_and_the_command_flag_the_same_rows(page: AppTest) -> None:
    raw, rows = scales_file()
    give(page, raw, "a.csv")
    page.file_uploader(key="survey-codebook-upload").set_value(("c.csv", rows.encode(), "text/csv")).run()
    command = review(read(raw), codebook=book(rows))
    on_page = page.session_state["_review"][1]
    assert on_page.groups == command.groups and len(on_page.flags) == len(command.flags)
    chosen = next(entry for entry in page.multiselect if entry.key.startswith("rating-items"))
    assert chosen.value == [f"A{n}" for n in range(1, 7)]
    # A short scale is checked once a person asks for it.
    chosen.set_value([*chosen.value, "B1", "B2", "B3"]).run()
    assert len(page.session_state["_review"][1].groups) == 2


def test_a_run_follows_the_questionnaire_not_the_clicks() -> None:
    data = read("Q1,Q2,Q3,Q4,Q5,Q6\n1,2,1,2,1,2\n3,3,3,3,1,2\n2,1,2,1,2,1\n1,5,4,5,4,5\n4,1,5,2,3,3\n")
    for order in (["Q1", "Q3", "Q5", "Q2", "Q4", "Q6"], None):
        found = review(data, ["Q6", "Q1", "Q3", "Q5", "Q2", "Q4"], rating_items=order, run_threshold=3)
        assert found.flags["資料列位置"].tolist() == [3]


def test_a_run_is_also_found_in_a_short_questionnaire(page: AppTest) -> None:
    give(page, "Q1,Q2,Q3,Q4\n3,3,3,1\n1,2,1,4\n2,5,4,1\n", "short.csv")
    page.number_input(key="run-threshold").set_value(3).run()
    assert page.session_state["_review"][1].flags["資料列位置"].tolist() == [2]


def test_it_is_said_when_no_run_can_be_checked(page: AppTest, tmp_path, capsys) -> None:
    raw = "a,b\nlong text one,x y z\nanother text,k l m\nthird text here,o p q\n"
    give(page, raw, "text.csv")
    page.number_input(key="run-threshold").set_value(3).run()
    assert any("identical answers in a row" in entry.value for entry in page.warning)
    (tmp_path / "d.csv").write_text(raw)
    result = run(cli.main, capsys, "validate", tmp_path / "d.csv", "--item", "a", "--run-threshold", 3)
    assert "run_unchecked" in {entry["code"] for entry in result["warnings"]}


# Dates and values outside the rules


def test_real_dates_fit_every_date_format() -> None:
    content = io.BytesIO()
    pd.DataFrame({"D": pd.date_range("2026-01-01", periods=3), "S": [1, 2, 3]}).to_excel(content, index=False)
    survey = read(content.getvalue(), name="d.xlsx")
    rules_of = book("variable,question_type,date_format\nD,date,%Y-%m-%d\nS,numeric,\n")
    assert not len(answers(survey, rules_of).findings)
    assert len(answers(read("D,S\n01/02/2026,1\n"), rules_of).findings) == 1


def test_values_outside_the_rules_are_a_decision(tmp_path, capsys) -> None:
    (tmp_path / "d.csv").write_text("A,B,C\n1,x,5\n55,y,6\nn/a,z,7\n")
    (tmp_path / "c.csv").write_text("variable,question_type,min_value,max_value,allowed_values\nA,numeric,1,5,\nB,single_select,,,x|y\nC,numeric,,,\n")
    result = run(cli.main, capsys, "build", tmp_path / "d.csv", "--codebook", tmp_path / "c.csv", "--out", tmp_path / "p")
    value = {entry["code"]: entry["value"] for entry in result["decisions"]}
    # The unreadable answer in row 4 is a decision of its own.
    assert value["outside_rules"] == {"A": {"count": 1, "rows": [3]}, "B": {"count": 1, "rows": [4]}}
    assert value["text_as_missing"] == ["A"]


# Large surveys


def test_copies_are_found_anywhere_in_a_large_survey() -> None:
    chance = np.random.default_rng(0)
    rows = 5000
    data = np.clip(np.round(3 + chance.normal(size=(rows, 1)) * 0.7 + chance.normal(0, 0.9, (rows, 24))), 1, 5).astype(int)
    for row in range(rows - 400, rows):
        data[row] = data[rows - 401]
        data[row, chance.integers(0, 24, 2)] = chance.integers(1, 6, 2)
    frame = pd.DataFrame(data, columns=[f"Q{n}" for n in range(1, 25)])
    frame["comment"] = [f"answer {n} " + "".join(chance.choice(list("abcdefghij"), 20)) for n in range(rows)]
    frame.loc[rows - 5:, "comment"] = "exactly the same long comment"
    result = quality.analyze(read(frame.to_csv(index=False)))
    signals = {signal["code"]: signal for signal in result["signals"]}
    assert signals["near_copies"]["value"]["rows"] >= 150
    assert signals["repeated_text"]["value"]["rows"] == 5
    assert result["partly_checked"] == {}


def test_a_partial_comparison_is_reported(monkeypatch) -> None:
    monkeypatch.setattr(quality, "PAIR_LIMIT", 100)
    chance = np.random.default_rng(0)
    frame = pd.DataFrame(chance.integers(1, 6, (300, 20)), columns=[f"Q{n}" for n in range(1, 21)])
    result = quality.analyze(read(frame.to_csv(index=False)))
    assert result["partly_checked"] == {"rating_answers": 100}
    part = {"analysis": result, "ai_level": "low", "ai_assessment": "x", "analyzed_on": "2026-12-23"}
    from survey_data_review.guides import render_report

    assert "100" in render_report("a.csv", part, "en").split("Checked")[1]


# Research data stay out of the repository and the network


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="Only in a clone")
def test_git_ignores_research_data() -> None:
    names = [
        "responses.csv", "조사 결과.xlsx", "data/a.sav", "responses.csv.guides.json", "package/analysis_data.csv",
        "anything/analysis_data_R.csv", "survey-analysis-package.zip", "codebook.csv",
    ]
    done = subprocess.run(["git", "check-ignore", "--no-index", *names], cwd=ROOT, capture_output=True, text=True)
    assert len(done.stdout.splitlines()) == len(names)
    kept = subprocess.run(["git", "ls-files", "-ci", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True)
    assert kept.stdout == ""


def test_the_page_is_open_to_this_computer_only() -> None:
    assert re.search(r'^address = "localhost"$', (ROOT / ".streamlit/config.toml").read_text(), re.MULTILINE)
    assert "--server.address=0.0.0.0" in (ROOT / "Dockerfile").read_text()


# Questionnaire design


def test_a_draft_of_any_shape_gets_an_explanation(tmp_path, capsys) -> None:
    """Every field in turn holds every kind of value."""
    raw = copy.deepcopy(DRAFT)
    raw["sections"][0]["questions"].append({
        "code": "G", "text": "Sex", "type": "single", "options": [{"code": 1, "label": "a"}, {"code": 2, "label": "b"}],
        "show_if": {"question": "Q1", "any_of": [1]}, "attention_answer": 1,
    })
    raw["model"] = {
        "type": "other", "constructs": [{"name": "X", "role": "independent", "items": ["Q1"]}, {"name": "Y", "role": "dependent", "items": ["G"]}],
        "paths": [{"from": "X", "to": "Y", "moderator": None, "hypothesis": "H1"}], "confidence": "low", "reasoning": "r", "alternatives": ["z"],
    }
    assert design.parse(json.dumps(raw).encode())[0] is not None

    def places(value: object, path: tuple = ()) -> list[tuple]:
        inner = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
        return [path, *(place for key, item in inner for place in places(item, (*path, key)))]

    for path in places(raw)[1:]:
        for value in ([], ["a"], {}, {"a": 1}, None, 1, 1.5, True, "", "a", [[1]]):
            changed = copy.deepcopy(raw)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            spec, issues = design.parse(json.dumps(changed).encode())
            assert spec is not None or issues, path
            if spec is not None:
                design.check(spec)
            assert design.tell(issues, "en") is not None
    raw["sections"][0]["questions"][0]["scale"] = ["a"]
    (tmp_path / "d.json").write_text(json.dumps(raw))
    result = run(design_cli.main, capsys, "check", tmp_path / "d.json", "--lang", "en")
    assert result["status"] == "not_ready" and "questions[1].scale" in result["issues"][0]["where"]


@pytest.mark.parametrize(
    ("labels", "wanted"),
    [
        (["100만원 미만", "100만원 이상 200만원 미만", "200만원 이상 300만원 미만", "300만원 이상"], []),
        (["100만원 이하", "100만원 초과 200만원 이하", "200만원 초과"], []),
        (["未滿 20 歲", "20 歲以上未滿 30 歲", "30 歲以上"], []),
        (["20岁以下", "20岁以上30岁以下", "30岁以上"], ["options_overlap", "options_overlap"]),
        (["Under 20", "20 or more but less than 30", "30 or more"], []),
        (["Under 20", "20 or more but less than 30", "35 or more"], ["options_gap"]),
        (["19-29", "30-39", "40-"], []),
    ],
)
def test_ranges_in_words_are_understood(labels: list[str], wanted: list[str]) -> None:
    assert [kind for kind, _ in rules._range_issues([{"label": label} for label in labels])] == wanted


@pytest.mark.parametrize(
    ("bounds", "rule", "note"),
    [
        ({"minimum": 19}, "requireNumberGreaterThanOrEqualTo(19)", "19 or more"),
        ({"maximum": 9.5}, "requireNumberLessThanOrEqualTo(9.5)", "up to 9.5"),
        ({"minimum": 1, "maximum": 9}, "requireNumberBetween(1, 9)", "1 to 9"),
        ({}, "requireNumber()", None),
    ],
)
def test_one_limit_is_enough(bounds: dict, rule: str, note: str | None) -> None:
    from docx import Document

    spec, _ = drafted({"code": "N", "text": "How many?", "type": "number", **bounds})
    assert rule in output.google_forms_script(spec).decode()
    text = "\n".join(paragraph.text for paragraph in Document(io.BytesIO(output.questionnaire_docx(spec))).paragraphs)
    assert (f"How many? ({note})" if note else "How many?") in text


def test_a_code_without_a_number_needs_a_mark_after_it() -> None:
    spec, _ = drafted({"code": "AGE", "text": "Your age", "type": "number"}, {"code": "TR1", "text": "I trust it", "type": "number"})
    found, _ = link.match_columns(spec, ["Age of your child", "TR1 I trust it", "AGE. Your age"])
    assert found["AGE"] == "AGE. Your age" and found["TR1"] == "TR1 I trust it"
    assert "AGE" not in link.match_columns(spec, ["Age of your child"])[0]


def test_a_design_with_coded_answers_goes_the_whole_way() -> None:
    options = [{"code": code, "label": label} for code, label in enumerate(["None", "One", "Two or more"])]
    spec, _ = drafted(
        {"code": "KIDS", "text": "Children?", "type": "single", "options": options},
        {"code": "ATT", "text": "Choose blue", "type": "single", "attention_answer": 2,
         "options": [{"code": 1, "label": "Red"}, {"code": 2, "label": "Blue"}]},
    )
    for raw in ("Q1,KIDS,ATT\n3,0,2\n4,1,2\n5,2,1\n", "Q1,KIDS,ATT\nL3,None,Blue\nL4,One,Blue\nL5,Two or more,Red\n"):
        survey = read(raw)
        codebook = parse_codebook(csv_export(link.link(spec, survey)["codebook"]), list(survey.frame.columns))
        found = review(survey, codebook=codebook)
        assert found.answers.prepared["KIDS"].tolist() == [0, 1, 2]
        assert found.findings["資料列位置"].tolist() == [4]
        checked(found)


def test_a_release_is_tested_before_it_is_published() -> None:
    publish = (ROOT / ".github/workflows/publish-container.yml").read_text()
    assert "uses: ./.github/workflows/ci.yml" in publish and "needs: test" in publish
    assert "enable=${{ !github.event.release.prerelease }}" in publish and "flavor: latest=false" in publish
    assert "workflow_call:" in (ROOT / ".github/workflows/ci.yml").read_text()
