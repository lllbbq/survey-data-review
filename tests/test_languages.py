"""Every interface language is complete, and none changes a name or an answer."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from survey_data_review import answer_scales, i18n, sample, verification
from survey_data_review.codebook import parse_codebook, read_value_codes
from survey_data_review.inspection import describe_columns
from survey_data_review.package import package_files
from survey_data_review.reading import read_survey
from survey_data_review.review import ReviewOptions, run_review

ROOT = Path(__file__).resolve().parent.parent
CJK = re.compile(r"[\u3400-\u9fff]")
MARK = re.compile(r"\{\w+\}")
OTHERS = [lang for lang in i18n.LANGUAGES if lang != "zh"]
FIELDS = ("question_type=numeric", "missing_codes", "min_value/max_value", "AMOS", "CSV", "Google Forms", "Word")
# Written in the questionnaire's or the file's own language, or not shown at all.
NOT_INTERFACE = {
    "繁體中文", "简体中文", "非常不同意", "不同意", "普通", "一般", "同意", "非常同意",
}


def own(lang: str) -> dict[str, str]:
    return json.loads((i18n.LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


def page_texts() -> set[str]:
    found: set[str] = set()
    for path in (ROOT / "app.py", *(ROOT / "web").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found |= {
            node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and CJK.search(node.value)
        }
    return found - NOT_INTERFACE


@pytest.mark.parametrize("lang", OTHERS)
def test_every_text_on_the_pages_is_translated(lang: str) -> None:
    missing = page_texts() - set(own(lang))
    assert not missing, missing


@pytest.mark.parametrize("lang", OTHERS)
def test_translations_keep_placeholders_and_field_names(lang: str) -> None:
    english = own("en")
    for source, target in own(lang).items():
        assert target.strip(), source
        assert sorted(MARK.findall(source)) == sorted(MARK.findall(target)), target
        assert all(word in target for word in FIELDS if word in english[source] and word in source), target
        assert target.endswith(" ") == english[source].endswith(" ") or lang == "zh-CN", target
        if lang not in {"zh-CN", "ja"}:
            assert not CJK.search(target), target


def test_only_rare_codebook_messages_may_fall_back_to_english() -> None:
    complete = set(own("en"))
    for lang in OTHERS:
        left_out = complete - set(own(lang))
        assert len(left_out) <= 28 and all(re.match(r"題目字典|\{variable\}|讀取|無法讀取", text) for text in left_out)


@pytest.mark.parametrize(
    ("tag", "lang"),
    [
        ("zh-TW", "zh"), ("zh-HK", "zh"), ("zh-Hant-TW", "zh"), ("zh-CN", "zh-CN"), ("zh-Hans-SG", "zh-CN"),
        ("pt-BR", "pt"), ("ar-EG", "ar"), ("ko-KR", "ko"), ("ja", "ja"), ("de-AT", "de"), ("hi-IN", "en"), (None, "en"),
    ],
)
def test_the_browser_language_is_matched(tag: str | None, lang: str) -> None:
    assert i18n.match_language(tag) == lang


@pytest.mark.parametrize("lang", list(i18n.LANGUAGES))
def test_the_package_is_sound_in_every_language(lang: str) -> None:
    survey = read_survey("sample.csv", sample.sample_csv("en"))
    names = [name for name in survey.frame.columns if name.startswith(("Satisfaction", "Trust"))]
    wording = "Strongly disagree=1|Disagree=2|Neutral=3|Agree=4|Strongly agree=5"
    book = "variable,question_type,min_value,max_value,missing_codes,scale_name,reverse_scored,value_codes,multi_select_separator\n"
    for name in names:
        codes = wording if name.startswith("Trust") else ""
        book += f"{name},numeric,1,5,99,{name.split()[0]},{'true' if 'reverse' in name else ''},{codes},\n"
    # Some respondents are older than 60, so that every language also has a broken rule to report.
    book += "Heard about us,multi_select,,,,,,,;\nAge,numeric,18,60,,,,,\n"
    codebook = parse_codebook(book.encode(), list(survey.frame.columns))
    review = run_review(
        survey, ReviewOptions(items=list(codebook["variable"]), id_column="ID"), codebook
    )
    files = package_files(review, lang)
    result = verification.verify(files, survey.frame)
    assert result["passed"], [check for check in result["checks"] if not check["passed"]]
    assert len(review.findings) and "codebook_rule" in {code for codes in review.flag_codes for code in codes}
    report = files["survey_data_report.html"].decode("utf-8")
    assert f'lang="{i18n.HTML_LANGUAGE[lang]}"' in report
    assert ('dir="rtl"' in report) == (lang == "ar")
    assert "Satisfaction 1" in report
    tables = " ".join(
        files[name].decode("utf-8-sig") for name in ("review_flags.csv", "descriptive_summary.csv", "scale_scores.csv")
    )
    if lang not in {"zh", "zh-CN", "ja"}:
        assert not CJK.search(tables), CJK.findall(tables)
    # The numbers do not depend on the language.
    source = package_files(review, "zh")
    assert files["analysis_data_Python.csv"] == source["analysis_data_Python.csv"]


@pytest.mark.parametrize(
    "words",
    [
        "Totalmente en desacuerdo|En desacuerdo|Neutral|De acuerdo|Totalmente de acuerdo",
        "Pas du tout d'accord|Pas d'accord|Neutre|D'accord|Tout à fait d'accord",
        "Discordo totalmente|Discordo|Neutro|Concordo|Concordo totalmente",
        "Stimme überhaupt nicht zu|Stimme eher nicht zu|Teils/teils|Stimme eher zu|Stimme voll und ganz zu",
        "Trifft nicht zu|Trifft eher nicht zu|Teils teils|Trifft eher zu|Trifft zu",
        "Trifft überhaupt nicht zu|Trifft nicht zu|Neutral|Trifft zu|Trifft voll und ganz zu",
        "لا أوافق بشدة|لا أوافق|محايد|أوافق|أوافق بشدة",
        "全くそう思わない|あまりそう思わない|どちらともいえない|ややそう思う|とてもそう思う",
        "全くそう思わない|そう思わない|どちらともいえない|そう思う|とてもそう思う",
    ],
)
def test_agreement_wording_is_recognized_in_other_languages(words: str) -> None:
    order = words.split("|")
    found = answer_scales.suggest({"q": pd.Series(order[::-1])})["q"]
    assert found["points"] == 5
    assert read_value_codes(found["value_codes"]) == {word: score for score, word in enumerate(order, start=1)}


def test_four_points_without_a_middle_are_offered_as_five_or_four() -> None:
    found = answer_scales.suggest({"q": pd.Series(["Trifft nicht zu", "Trifft eher nicht zu", "Trifft eher zu", "Trifft zu"])})["q"]
    assert found["points"] == 5 and found["other_possible_points"] == [4, 7]
    assert found["value_codes"] == "Trifft nicht zu=1|Trifft eher nicht zu=2|Trifft eher zu=4|Trifft zu=5"


def test_two_wordings_for_one_position_are_not_merged() -> None:
    words = pd.Series(["그렇지 않다", "별로 그렇지 않다", "보통이다", "그렇다", "매우 그렇다"])
    assert "q" not in answer_scales.suggest({"q": words})


@pytest.mark.parametrize("lang", list(sample.WORDS))
def test_the_sample_shows_every_step(lang: str) -> None:
    """Personal columns, wording to score, a missing code, and several choices in one answer."""
    columns = describe_columns(read_survey("sample.csv", sample.sample_csv(lang)))
    assert [column["suggested_role"] for column in columns] == ["id", "timestamp", *["item"] * 12]
    assert all(column["possible_value_codes"]["points"] == 5 for column in columns[8:12])
    assert columns[4]["possible_missing_codes"] == [99]
    assert columns[12]["suggested_question_type"] == "multi_select" and columns[13]["suggested_question_type"] == "text"
