"""The standard package: wording to scores, scale scores, the SPSS file, and verification."""

from __future__ import annotations

import csv
import io
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat
import pytest

from helpers import survey_of
from survey_data_review import answer_scales, cli, inspection, verification
from survey_data_review import answers as answers_module
from survey_data_review.answers import Answers
from survey_data_review.codebook import parse_codebook
from survey_data_review.i18n import Problem
from survey_data_review.package import VerificationError, add_verification, package_files
from survey_data_review.reading import read_survey
from survey_data_review.review import ReviewOptions, run_review

AGREE = ["전혀 그렇지 않다", "그렇지 않다", "보통이다", "그렇다", "매우 그렇다"]
CODES = "|".join(f"{label}={number}" for number, label in enumerate(AGREE, start=1))
BOOK = f"""variable,question_type,min_value,max_value,missing_codes,scale_name,reverse_scored,value_codes,short_name
SQ1. 친절하다,numeric,1,5,무응답,품질,,{CODES},SQ1
SQ2. 정확하다,numeric,1,5,무응답,품질,,{CODES},SQ2
SQ3. 불편하다,numeric,1,5,무응답,품질,true,{CODES},SQ3
성별,single_select,,,,,,남성=1|여성=2|*=3,GENDER
나이,numeric,18,99,,,,,
의견,text,,,,,,,
"""


def answers(rows: int = 60) -> pd.DataFrame:
    random = np.random.default_rng(3)
    level = random.normal(size=rows)

    def item(sign: int) -> list[str]:
        raw = np.clip(np.rint(3 + sign * level + random.normal(size=rows) * 0.8), 1, 5).astype(int)
        return [AGREE[value - 1] for value in raw]

    frame = pd.DataFrame(
        {
            "번호": range(1, rows + 1),
            "SQ1. 친절하다": item(1), "SQ2. 정확하다": item(1), "SQ3. 불편하다": item(-1),
            "성별": random.choice(["남성", "여성"], rows),
            "나이": random.integers(20, 70, rows),
            "의견": [f"응답자 {number}번이 직접 남긴 긴 의견입니다" for number in range(rows)],
        }
    )
    frame.loc[0, "SQ1. 친절하다"] = "무응답"
    frame.loc[1, "SQ2. 정확하다"] = None
    frame.loc[2, "SQ3. 불편하다"] = "글쎄요"
    frame.loc[3, "성별"] = "밝히고 싶지 않아요"
    frame.loc[4, "나이"] = 7
    frame.loc[5, "의견"] = "=1+1 줄바꿈\n포함"
    return frame


ITEMS = [line.split(",")[0] for line in BOOK.splitlines()[1:]]


def package(book: str = BOOK, frame: pd.DataFrame | None = None, **options: object):
    data = (answers() if frame is None else frame).to_csv(index=False).encode("utf-8")
    survey = read_survey("a.csv", data)
    codebook = parse_codebook(book.encode("utf-8"), list(survey.frame.columns))
    review = run_review(
        survey, ReviewOptions(items=ITEMS, id_column="번호", **options), codebook
    )
    return package_files(review), review


def ready(files: dict[str, bytes]) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(files["analysis_data_Python.csv"]), encoding="utf-8-sig")


def sav(files: dict[str, bytes], folder: Path):
    path = folder / "x.sav"
    path.write_bytes(files["analysis_data.sav"])
    return pyreadstat.read_sav(str(path))


# Wording to scores


def test_wording_becomes_the_confirmed_score() -> None:
    files, review = package()
    data = ready(files)
    source = answers()
    expected = source["SQ1. 친절하다"].map({label: n for n, label in enumerate(AGREE, start=1)})
    pd.testing.assert_series_equal(data["SQ1"], expected, check_names=False, check_dtype=False)
    assert math.isnan(data["SQ1"][0]) and math.isnan(data["SQ2"][1]) and math.isnan(data["SQ3"][2])
    assert data["GENDER"][3] == 3
    found = set(zip(review.findings["資料列位置"], review.findings["題目欄位"]))
    assert found == {(4, "SQ3. 불편하다"), (6, "나이")}


def test_scores_and_wording_can_be_mixed_and_applied_twice() -> None:
    frame = pd.DataFrame({"q": ["그렇다", "4", " 매우  그렇다. ", "5", "６"]})
    book = parse_codebook(f"variable,question_type,value_codes\nq,numeric,{CODES}\n".encode())
    once = Answers(survey_of(frame), book)
    pd.testing.assert_series_equal(once.coded["q"], Answers(survey_of(once.coded), book).coded["q"], check_dtype=False)
    assert once.prepared["q"].tolist()[:4] == [4, 4, 5, 5]


def test_number_inside_the_answer_is_used() -> None:
    frame = pd.DataFrame({"q": ["5점", "④ 그렇다", "3. 보통", "동의 (2)", "1~2회", "잘 모름"]})
    book = parse_codebook(b"variable,question_type,value_codes\nq,numeric,#\n")
    result = Answers(survey_of(frame), book).prepared["q"]
    assert result[:4].tolist() == [5, 4, 3, 2] and result[4:].isna().all()


def test_category_codes_get_counts_but_no_mean() -> None:
    files, _ = package()
    summary = pd.read_csv(io.BytesIO(files["descriptive_summary.csv"]), encoding="utf-8-sig").set_index("題目欄位")
    assert math.isnan(summary.loc["성별", "平均數"]) and summary.loc["나이", "平均數"] > 0
    counts = pd.read_csv(io.BytesIO(files["categorical_frequencies.csv"]), encoding="utf-8-sig")
    assert "1（남성）" in counts.loc[counts["題目欄位"] == "성별", "答案類別"].tolist()


@pytest.mark.parametrize(
    "row",
    [
        "q,numeric,,,a=1|a=2,", "q,numeric,,,a,", "q,numeric,,,a=x,", "q,numeric,1,3,a=4,",
        "q,numeric,,,*=1,", "q,text,,,a=1,", "q,numeric,,,,1abc", "q,numeric,,,,AND", "q,numeric,,,,a-b",
    ],
)
def test_faulty_codes_and_names_are_refused(row: str) -> None:
    with pytest.raises(Problem) as caught:
        parse_codebook(f"variable,question_type,min_value,max_value,value_codes,short_name\n{row}\n".encode())
    assert caught.value.message.told("en").isascii()


@pytest.mark.parametrize(
    ("wording", "codes", "points", "others"),
    [
        (AGREE, CODES, 5, None),
        (["非常不同意", "普通", "非常同意"], "非常不同意=1|普通=3|非常同意=5", 5, None),
        (["有點同意", "同意", "普通"], "普通=4|有點同意=5|同意=6", 7, None),
        (["Strongly agree", "agree", "Disagree"], "Disagree=2|agree=4|Strongly agree=5", 5, [4]),
        (["从不", "有时", "总是"], "从不=1|有时=3|总是=5", 5, None),
    ],
)
def test_common_wording_is_suggested(wording, codes, points, others) -> None:
    found = answer_scales.suggest({"q": pd.Series(wording * 3)})["q"]
    assert (found["value_codes"], found["points"], found.get("other_possible_points")) == (codes, points, others)


def test_suggestions_look_at_related_items_and_stay_out_of_the_draft() -> None:
    raw = "Q1,Q2,Q3\n" + "普通,有點同意,台北\n同意,同意,台中\n非常同意,不同意,高雄\n" * 4
    survey = read_survey("a.csv", raw.encode())
    columns = inspection.describe_columns(survey)
    found = {entry["name"]: entry.get("possible_value_codes") for entry in columns}
    assert found["Q1"]["points"] == 7 and found["Q1"]["other_possible_points"] == [5]
    assert "非常同意=7" in found["Q1"]["value_codes"] and found["Q3"] is None
    draft = inspection.draft_codebook(columns)
    assert (draft["value_codes"] == "").all()
    assert draft["short_name"].tolist() == ["Q1", "Q2", "Q3"]


def test_short_names_come_from_clear_codes_only() -> None:
    names = ["SQ1. 친절하다", "Q2: text", "AGE", "나이", "if", "Dup1. a", "Dup1. b", "What is 3. it"]
    assert inspection.short_names(names) == {"SQ1. 친절하다": "SQ1", "Q2: text": "Q2", "AGE": "AGE"}


# Scale scores


def test_scores_turn_reversed_items_and_leave_out_incomplete_rows() -> None:
    files, _ = package()
    data = ready(files)
    turned = (6 - data["SQ3"]).rename("SQ3_r")
    pd.testing.assert_series_equal(data["SQ3_r"], turned, check_dtype=False)
    expected = pd.concat([data["SQ1"], data["SQ2"], turned], axis=1).mean(axis=1, skipna=False)
    np.testing.assert_allclose(data["S01"], expected, equal_nan=True)
    assert data["S01"][:3].isna().all()


def test_mean_can_allow_missing_items_but_a_sum_cannot() -> None:
    data = ready(package(score_min_answered=66)[0])
    assert data["S01"][:3].notna().all()
    assert data["S01"][0] == pytest.approx((data["SQ2"][0] + 6 - data["SQ3"][0]) / 2)
    files, _ = package(score_method="sum", score_min_answered=66)
    data = ready(files)
    assert data["S01"][:3].isna().all()
    assert data["S01"][10] == data["SQ1"][10] + data["SQ2"][10] + 6 - data["SQ3"][10]


def test_scales_that_cannot_be_compared_are_not_scored() -> None:
    book = BOOK.replace("SQ2. 정확하다,numeric,1,5", "SQ2. 정확하다,numeric,1,7")
    files, review = package(book)
    assert "S01" not in ready(files)
    assert "min_value/max_value" in " ".join(map(str, review.scales.notes["說明"]))


# The SPSS file


def test_sav_opens_with_names_labels_and_levels(tmp_path) -> None:
    files, _ = package()
    data, metadata = sav(files, tmp_path)
    assert list(data.columns) == ["SQ1", "SQ2", "SQ3", "GENDER", "v0005", "v0006", "SQ3_r", "S01"]
    assert metadata.column_names_to_labels["SQ1"] == "SQ1. 친절하다"
    assert metadata.variable_value_labels["SQ1"][5.0] == "매우 그렇다"
    assert metadata.variable_value_labels["SQ3_r"][5.0] == "전혀 그렇지 않다"
    assert metadata.variable_measure == {
        "SQ1": "ordinal", "SQ2": "ordinal", "SQ3": "ordinal", "GENDER": "nominal",
        "v0005": "scale", "v0006": "nominal", "SQ3_r": "ordinal", "S01": "scale",
    }
    assert data["v0006"][5] == "=1+1 줄바꿈\n포함"
    assert files["analysis_data.sav"] == package()[0]["analysis_data.sav"]


def test_sav_keeps_long_labels_and_dates(tmp_path) -> None:
    long = "매우 긴 질문입니다 " * 40
    frame = pd.DataFrame({long: [1, 2], "d": pd.to_datetime(["2026-01-01", None])})
    files = package_files(run_review(survey_of(frame), ReviewOptions(items=[long, "d"])))
    data, metadata = sav(files, tmp_path)
    assert long.startswith(metadata.column_labels[0]) and len(metadata.column_labels[0]) > 50
    assert data["v0002"].tolist() == ["2026-01-01", ""]


# Verification


def test_sound_package_passes_every_check() -> None:
    files, review = package()
    result = verification.verify(files, review.survey.frame)
    assert result["passed"], [check for check in result["checks"] if not check["passed"]]
    assert len(result["checks"]) == 14
    assert "응답자" not in json.dumps(result, ensure_ascii=False)


@pytest.mark.parametrize("options", [{"score_method": "sum"}, {"score_min_answered": 50}])
def test_other_scoring_rules_are_verified_too(options) -> None:
    files, review = package(**options)
    assert verification.verify(files, review.survey.frame)["passed"]


def edit(files: dict[str, bytes], name: str, row: int, column: int, value: str) -> None:
    table = list(csv.reader(io.StringIO(files[name].decode("utf-8-sig"), newline="")))
    assert table[row][column] != value
    table[row][column] = value
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(table)
    files[name] = out.getvalue().encode("utf-8-sig")


@pytest.mark.parametrize(
    ("name", "row", "column", "value", "check"),
    [
        ("analysis_data.csv", 8, 0, "글쎄요", "source_kept"),
        ("analysis_data_Python.csv", 8, 0, "9", "answers_converted"),
        ("analysis_data_R.csv", 8, 1, "9", "csv_files_agree"),
        ("analysis_data_SPSS.csv", 8, 5, "x", "csv_files_agree"),
        ("analysis_data_AMOS.csv", 8, 2, "9", "csv_files_agree"),
        ("analysis_data_Python.csv", 8, 6, "9", "reversed_items"),
        ("analysis_data_Python.csv", 8, 7, "9", "scale_scores"),
        ("scale_scores.csv", 1, 8, "9", "scale_scores"),
        ("descriptive_summary.csv", 1, 5, "9", "descriptive_statistics"),
        ("scale_reliability.csv", 1, 3, "0.99", "reliability"),
        ("codebook_findings.csv", 1, 4, "x", "rule_breaks_reported"),
        ("questionnaire_codebook.csv", 1, 13, CODES.replace("=5", "=4"), "answers_converted"),
        ("scale_notes.csv", 1, 1, "응답자 9번이 직접 남긴 긴 의견입니다", "individual_text_private"),
    ],
)
def test_every_kind_of_damage_is_noticed(name, row, column, value, check) -> None:
    files, review = package()
    edit(files, name, row, column, value)
    result = verification.verify(files, review.survey.frame)
    assert not result["passed"]
    assert check in {entry["id"] for entry in result["checks"] if not entry["passed"]}


def test_damage_to_rows_and_the_sav_is_noticed() -> None:
    files, review = package()
    other, _ = package(frame=answers().iloc[:-1])
    for name in ("analysis_data.sav", "analysis_data_MATLAB.csv"):
        broken = {**files, name: other[name]}
        result = verification.verify(broken, review.survey.frame)
        assert "row_counts" in {entry["id"] for entry in result["checks"] if not entry["passed"]}


def test_a_faulty_export_is_never_delivered(monkeypatch) -> None:
    """Break the export itself: the separate calculation has to disagree."""
    real = answers_module.to_number
    monkeypatch.setattr(answers_module, "to_number", lambda series: real(series).replace(5, 4))
    files, review = package()
    with pytest.raises(VerificationError, match="answers_converted"):
        add_verification(files, review)
    assert "verification.json" not in files


@pytest.mark.skipif(not shutil.which("Rscript"), reason="R is not installed")
def test_r_agrees_with_the_scores_and_alpha(tmp_path) -> None:
    files, _ = package()
    (tmp_path / "d.csv").write_bytes(files["analysis_data.csv"])
    script = """
d <- read.csv("d.csv", fileEncoding="UTF-8-BOM", check.names=FALSE, na.strings="")
k <- c("전혀 그렇지 않다","그렇지 않다","보통이다","그렇다","매우 그렇다")
m <- sapply(d[c("SQ1","SQ2","SQ3")], function(x) match(x, k)); m[,3] <- 6 - m[,3]
s <- rowMeans(m); a <- m[complete.cases(m),]
cat(sprintf("%.10f\\n", c(mean(s, na.rm=TRUE), sd(s, na.rm=TRUE), 3/2*(1-sum(apply(a,2,var))/var(rowSums(a))))))
"""
    (tmp_path / "s.R").write_text(script, encoding="utf-8")
    result = subprocess.run(
        ["Rscript", "s.R"], cwd=tmp_path, capture_output=True, text=True, check=True,
        env={**os.environ, "LC_ALL": "C.UTF-8"},
    )
    mean, sd, alpha = map(float, result.stdout.split())
    scores = pd.read_csv(io.BytesIO(files["scale_scores.csv"]), encoding="utf-8-sig").iloc[0]
    reliability = pd.read_csv(io.BytesIO(files["scale_reliability.csv"]), encoding="utf-8-sig").iloc[0]
    assert (scores["平均數"], scores["標準差"]) == pytest.approx((mean, sd))
    assert reliability["Cronbach's alpha"] == pytest.approx(alpha)


# Commands


@pytest.fixture
def built(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    answers().to_csv("raw.csv", index=False, encoding="utf-8")
    Path("book.csv").write_text(BOOK, encoding="utf-8")

    def run(*args: str) -> tuple[int, dict]:
        code = cli.main(list(args))
        return code, json.loads(capsys.readouterr().out)

    args = ["build", "raw.csv", "--codebook", "book.csv", "--id-column", "번호", "--out", "package"]
    _, waiting = run(*args)
    asked = {entry["code"]: entry["value"] for entry in waiting["decisions"]}
    assert asked["value_codes"][CODES] == ["SQ1. 친절하다", "SQ2. 정확하다", "SQ3. 불편하다"]
    assert asked["scoring"] == {"scales": ["품질"], "method": "mean", "minimum_answered_percent": 100}
    code, result = run(*args, "--confirm", waiting["confirmation_token"])
    assert code == 0 and result["verification"]["passed"], result
    return run


def test_build_verifies_and_can_be_verified_later(built) -> None:
    code, result = built("verify", "package", "--source", "raw.csv")
    assert code == 0 and result["passed"] and not result["changed_or_missing_files"]
    detail = {entry["id"]: entry["detail"] for entry in result["checks"]}
    assert "skipped" not in detail["source_kept"]
    assert "skipped" in {e["id"]: e["detail"] for e in built("verify", "package")[1]["checks"]}["source_kept"]

    path = Path("package/analysis_data_R.csv")
    path.write_bytes(path.read_bytes().replace(b",5,", b",4,", 1))
    Path("package/notes.txt").write_text("mine", encoding="utf-8")
    code, result = built("verify", "package")
    assert (code, result["status"]) == (1, "failed")
    assert result["changed_or_missing_files"] == ["analysis_data_R.csv"]
    assert result["files_not_in_package"] == ["notes.txt"]


def test_verify_refuses_other_folders_and_sources(built) -> None:
    Path("other.csv").write_text("a\n1\n", encoding="utf-8")
    assert built("verify", ".")[1]["error"]["code"] == "not_a_package"
    assert built("verify", "package", "--source", "other.csv")[1]["error"]["code"] == "other_source"


def test_an_assessment_that_quotes_an_answer_stops_the_build(built) -> None:
    built(
        "quality", "raw.csv", "--ai-level", "low",
        "--ai-assessment", "의견 예: 응답자 9번이 직접 남긴 긴 의견입니다",
    )
    args = ["build", "raw.csv", "--codebook", "book.csv", "--id-column", "번호", "--out", "second"]
    token = built(*args)[1]["confirmation_token"]
    code, result = built(*args, "--confirm", token)
    assert (code, result["error"]["code"]) == (1, "verification_failed")
    assert "response_quality.md" in result["error"]["message"] and "응답자" not in result["error"]["message"]
    assert not Path("second").exists()


def test_unscored_wording_is_pointed_out(built) -> None:
    Path("plain.csv").write_text("variable,question_type\nSQ1. 친절하다,single_select\n", encoding="utf-8")
    frame = answers()
    frame["SQ1. 친절하다"] = frame["SQ1. 친절하다"].replace("무응답", "그렇다")
    frame.to_csv("raw.csv", index=False, encoding="utf-8")
    _, result = built("validate", "raw.csv", "--codebook", "plain.csv")
    assert "labels_without_codes" in {entry["code"] for entry in result["warnings"]}


# Multi-select items


CHANNELS = [
    "친구 추천;인터넷, 광고", "인터넷, 광고", "친구 추천", None, "신문;친구 추천", "신문", "라디오에서 우연히 들었습니다", "해당 없음",
]


def multi(book: str, answers: list) -> tuple[dict[str, bytes], pd.DataFrame]:
    frame = pd.DataFrame({"경로": answers, "n": range(len(answers))})
    survey = read_survey("a.csv", frame.to_csv(index=False).encode())
    codebook = parse_codebook(book.encode(), list(survey.frame.columns))
    review = run_review(survey, ReviewOptions(items=["경로"]), codebook)
    files = package_files(review)
    result = verification.verify(files, survey.frame)
    assert result["passed"], [check for check in result["checks"] if not check["passed"]]
    return files, pd.read_csv(io.BytesIO(files["analysis_data_Python.csv"]))


def test_multi_select_items_become_one_variable_per_option() -> None:
    book = "variable,question_type,multi_select_separator,missing_codes\n경로,multi_select,;,해당 없음\n"
    files, table = multi(book, CHANNELS)
    words = pd.read_csv(io.BytesIO(files["variable_dictionary.csv"]), keep_default_na=False)
    options = dict(zip(words["analysis_variable"], words["option"]))
    assert options == {
        "v0001": "", "v0001_1": "친구 추천", "v0001_2": "신문", "v0001_3": "인터넷, 광고", "v0001_other": "*",
    }
    chosen = table["v0001_1"]
    assert chosen.tolist()[:3] == [1, 0, 1] and chosen.isna().tolist() == [False] * 3 + [True] + [False] * 3 + [True]
    assert table["v0001_other"].fillna(0).tolist() == [0, 0, 0, 0, 0, 0, 1, 0]
    # One person's own words become neither a variable nor a label.
    assert "라디오" not in files["variable_dictionary.csv"].decode("utf-8")
    amos = pd.read_csv(io.BytesIO(files["analysis_data_AMOS.csv"]))
    assert list(amos.columns) == ["v0001_1", "v0001_2", "v0001_3", "v0001_other"]


def test_a_listed_option_may_contain_the_separator() -> None:
    # Google Forms joins choices with a comma, even when an option has one of its own.
    book = 'variable,question_type,multi_select_separator,allowed_values\n경로,multi_select,",","인터넷, 광고|친구 추천|신문"\n'
    files, table = multi(book, ["친구 추천, 인터넷, 광고", "인터넷, 광고", "신문, 친구 추천", None])
    assert table[["v0001_1", "v0001_2", "v0001_3"]].iloc[:3].astype(int).values.tolist() == [[1, 1, 0], [1, 0, 0], [0, 1, 1]]
    assert "v0001_other" not in table and len(pd.read_csv(io.BytesIO(files["codebook_findings.csv"]))) == 0


def test_the_sav_file_labels_split_choices(tmp_path) -> None:
    files, _ = multi("variable,question_type,multi_select_separator\n경로,multi_select,;\n", CHANNELS)
    path = tmp_path / "a.sav"
    path.write_bytes(files["analysis_data.sav"])
    _, metadata = pyreadstat.read_sav(str(path))
    assert metadata.variable_value_labels["v0001_1"] == {0: "未選", 1: "已選"}
    assert metadata.column_names_to_labels["v0001_1"] == "경로: 친구 추천"
    assert metadata.variable_measure["v0001_1"] == "nominal"


def test_a_wrong_split_is_noticed() -> None:
    files, _ = multi("variable,question_type,multi_select_separator\n경로,multi_select,;\n", CHANNELS)
    broken = dict(files)
    lines = files["analysis_data_Python.csv"].decode("utf-8-sig").splitlines()
    lines[1] = lines[1].replace(",1,0,1,0", ",0,0,1,0")
    for software in ("R", "Python", "SPSS", "MATLAB"):
        broken[f"analysis_data_{software}.csv"] = ("\n".join(lines) + "\n").encode("utf-8-sig")
    failed = {check["id"] for check in verification.verify(broken)["checks"] if not check["passed"]}
    assert "choices_split" in failed
