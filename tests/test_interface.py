"""Click through the pages the way a researcher would."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from helpers import SAMPLE_CSV
from survey_data_review import cli, design, i18n
from survey_data_review.codebook import parse_codebook
from survey_data_review.files import csv_export
from survey_data_review.package import package_files
from survey_data_review.reading import read_survey
from survey_data_review.review import run_config
from survey_data_review.design import output

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")
CJK = re.compile(r"[\u3400-\u9fff]")
ITEMS = ["q1", "q2", "q3", "q4", "q5"]
CODEBOOK = (
    "variable,question_type,scale_name,min_value,max_value\n"
    + "".join(f"{item},numeric,S,1,5\n" for item in ITEMS)
).encode("utf-8")

pytestmark = pytest.mark.skipif(
    not hasattr(AppTest, "file_uploader"),
    reason="This Streamlit version cannot simulate uploads",
)


def start(raw: bytes | None = None, name: str = "survey.csv", language: str = "zh") -> AppTest:
    page = AppTest.from_file(APP, default_timeout=60).run()
    page.selectbox(key="language").set_value(language).run()
    if raw is not None:
        page.file_uploader(key="survey-upload").set_value((name, raw, "text/csv")).run()
    assert not page.exception
    return page


def shown(page: AppTest) -> str:
    parts = []
    for kind in ("title", "header", "subheader", "caption", "markdown", "info", "warning", "success", "error"):
        parts += [str(element.value) for element in getattr(page, kind)]
    for kind in (
        "selectbox", "multiselect", "slider", "number_input", "checkbox", "toggle", "button", "file_uploader",
        "download_button", "text_input", "text_area",
    ):
        for element in getattr(page, kind):
            if element.key == "language":
                continue
            parts += [str(element.label), str(getattr(element, "help", "") or "")]
            parts += map(str, getattr(element, "options", []))
    for frame in page.dataframe:
        parts.append(frame.value.to_csv())
    return "\n".join(parts)


def flagged(page: AppTest) -> int:
    review = page.session_state["_review"][1]
    return len(review.flags)


@pytest.mark.parametrize("language", list(i18n.LANGUAGES))
def test_full_review(language: str) -> None:
    page = start(SAMPLE_CSV.encode("utf-8"), language=language)
    # The draft already knows which column is the ID and which are items.
    review = page.session_state["_review"][1]
    assert (review.options.id_column, review.options.items) == ("respondent_id", ITEMS)
    page.file_uploader(key="survey-codebook-upload").set_value(("book.csv", CODEBOOK, "text/csv")).run()
    # Five items are too few to be checked for identical answers unless a person asks for it.
    assert flagged(page) == 5
    (rating,) = [box for box in page.multiselect if box.key.startswith("rating-items-")]
    rating.set_value(ITEMS)
    page.number_input(key="run-threshold").set_value(4).run()
    assert not page.exception and not page.error
    assert flagged(page) == 8
    assert page.session_state["_review"][1].scales.reliability["量表"].tolist() == ["S"]
    keys = {button.key for button in page.download_button}
    assert {"download-report", "download-config", "download-codebook"} <= keys and "download-package" not in keys
    page.checkbox(key="consent").check().run()
    assert not page.exception
    assert "download-package" in {button.key for button in page.download_button}
    if language not in {"zh", "zh-CN", "ja"}:
        assert not CJK.search(shown(page)), CJK.findall(shown(page))


def test_the_page_never_shows_the_guides_for_agents() -> None:
    page = start(SAMPLE_CSV.encode("utf-8"), language="en")
    text = shown(page).casefold()
    assert not re.search(r"guide|filled in by|real people\?|published scales or item banks|research model", text)


def test_suggestions_are_applied_only_on_request() -> None:
    page = start()
    page.button(key="use-sample").click().run()
    assert not page.exception
    offered = {button.key: button for button in page.button if button.key.startswith(("apply-", "blank-"))}
    assert len(offered) == 2
    review = page.session_state["_review"][1]
    assert review.codebook["value_codes"].eq("").all() and review.codebook["missing_codes"].eq("").all()
    for key in offered:
        page.button(key=key).click().run()
    assert not page.exception
    book = page.session_state["_review"][1].codebook.set_index("variable")
    assert book.loc["信任1", "value_codes"].endswith("非常同意=5") and book.loc["信任1", "max_value"] == 5
    assert book.loc["滿意1", "missing_codes"] == "99"
    assert book.loc["得知管道", "multi_select_separator"] == ";"
    assert not [button for button in page.button if button.key.startswith(("apply-", "blank-"))]


def test_edits_survive_a_change_of_language_and_a_visit_to_the_other_page() -> None:
    page = start(SAMPLE_CSV.encode("utf-8"))
    table = page.session_state["table-now"].copy()
    table.loc[table["variable"].eq("q1"), "missing_codes"] = "99"
    page.session_state["table-now"] = table
    page.slider(key="missing-threshold").set_value(35)
    page.selectbox(key="language").set_value("fr").run()
    assert not page.exception
    review = page.session_state["_review"][1]
    assert review.codebook.set_index("variable").loc["q1", "missing_codes"] == "99"
    assert review.options.missing_threshold == 35


def test_completion_time_from_a_duration_column() -> None:
    page = start("id,duration,q1\n1,20秒,1\n2,200秒,2\n3,220秒,3\n".encode())
    page.selectbox(key="duration-source").set_value("duration").run()
    assert page.selectbox(key="duration-column").value == "duration"
    assert not page.exception
    assert flagged(page) == 1


def test_second_header_row_warning_and_fix() -> None:
    page = start(b"ID,How satisfied?,\n,Service,Price\n1,5,4\n2,3,3\n")
    assert any("第二列欄名" in warning.value for warning in page.warning)
    page.selectbox(key="header-rows").set_value(2).run()
    assert not page.warning
    assert "How satisfied? - Price" in page.session_state["_review"][1].options.items


def test_unreadable_file_shows_a_message() -> None:
    page = start(b"a,b\n1,2,3\n", language="en")
    assert "more columns than the header" in page.error[0].value


def test_a_wrong_table_is_explained_where_it_is_edited() -> None:
    page = start(SAMPLE_CSV.encode("utf-8"), language="en")
    book = b"variable,question_type,value_codes\nq1,numeric,broken\n"
    page.file_uploader(key="survey-codebook-upload").set_value(("book.csv", book, "text/csv")).run()
    assert "value_codes for q1" in page.error[0].value
    assert not page.exception


def test_page_and_command_line_give_the_same_files(tmp_path, monkeypatch, capsys) -> None:
    page = start(SAMPLE_CSV.encode("utf-8"))
    page.file_uploader(key="survey-codebook-upload").set_value(("book.csv", CODEBOOK, "text/csv")).run()
    review = page.session_state["_review"][1]
    by_hand = package_files(review)
    monkeypatch.chdir(tmp_path)
    Path("survey.csv").write_bytes(SAMPLE_CSV.encode("utf-8"))
    Path("book.csv").write_bytes(csv_export(review.codebook))
    Path("run_config.json").write_text(json.dumps(run_config(review)), encoding="utf-8")
    args = ["build", "survey.csv", "--codebook", "book.csv", "--config", "run_config.json", "--out", "out"]
    cli.main(args)
    token = json.loads(capsys.readouterr().out)["confirmation_token"]
    assert cli.main([*args, "--confirm", token]) == 0
    for name, content in by_hand.items():
        assert (tmp_path / "out" / name).read_bytes() == content, name


# Questionnaire design


def design_page() -> None:
    import streamlit as st

    from web import design_page as designer
    from web.common import Page

    st.session_state.setdefault("language", "en")
    designer.show(Page())
    roles = {
        key[len("design-role-"):]: value for key, value in st.session_state.items() if key.startswith("design-role-")
    }
    st.session_state["saved"] = designer.draft(*st.session_state["design-now"], roles)


def test_the_design_page_starts_blank_and_works_alone() -> None:
    page = AppTest.from_function(design_page, default_timeout=60).run()
    assert not page.exception
    assert "_review" not in page.session_state and "table" not in page.session_state
    text = re.sub("繁體中文|简体中文|日本語", "", shown(page))
    assert not CJK.search(text), CJK.findall(text)
    assert "download-design" not in {button.key for button in page.download_button}


def test_an_agents_draft_opens_and_is_saved_without_loss() -> None:
    from test_design import DRAFT

    page = AppTest.from_function(design_page, default_timeout=60).run()
    content = json.dumps(DRAFT, ensure_ascii=False).encode("utf-8")
    page.file_uploader(key="design-upload").set_value(("d.json", content, "application/json")).run()
    assert not page.exception
    (box,) = [box for box in page.checkbox if box.key.startswith("design-agreed-")]
    box.check().run()
    assert not page.exception
    keys = {button.key for button in page.download_button}
    assert {"download-design", "download-preview", "download-draft"} <= keys
    saved = page.session_state["saved"]
    before = design.parse(content)[0]
    after = design.parse(json.dumps(saved, ensure_ascii=False).encode("utf-8"))[0]
    assert after == before
    assert output.package_files(after, design.check(after), "zh") == output.package_files(before, design.check(before), "zh")


def test_the_data_tools_do_not_know_the_design_tool() -> None:
    folder = ROOT / "survey_data_review"
    for path in folder.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"from \.design|from \. import .*\bdesign\b|survey-design", text), path.name
    assert "design" not in (ROOT / "web" / "data_page.py").read_text(encoding="utf-8").replace("Design a", "")


def test_the_table_becomes_the_same_codebook() -> None:
    from web import data_page

    survey = read_survey("a.csv", SAMPLE_CSV.encode("utf-8"))
    names = list(survey.frame.columns)
    book = parse_codebook(
        b"variable,question_type,min_value,max_value,scale_name,reverse_scored,required,missing_codes\n"
        b"q1,numeric,1,5,S,true,yes,9\nq2,numeric,1,5,S,,,\n", names,
    )
    from survey_data_review import inspection

    table = data_page.make_table(inspection.describe_columns(survey))
    again = parse_codebook(data_page.codebook_csv(data_page.table_from_codebook(table, book), None), names)
    pd.testing.assert_frame_equal(book, again)


def test_the_next_step_starts_at_its_heading_once(monkeypatch) -> None:
    from web import common

    shown: list[str] = []
    state = {"language": "en", "_moved": 3}
    monkeypatch.setattr(common.st, "session_state", state)
    monkeypatch.setattr(common.st, "html", lambda body, **_: shown.append(body))
    common.start_at_top()
    common.start_at_top()
    assert len(shown) == 1 and "scrollTo(0, 0)" in shown[0]
    assert state == {"language": "en", "_moves": 3}
