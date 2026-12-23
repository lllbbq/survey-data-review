"""The command line as an AI agent uses it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from survey_data_review import cli, inspection
from survey_data_review.codebook import parse_codebook
from survey_data_review.reading import read_survey

RAW = """번호,타임스탬프,소요시간,이름,연락처,성별,Q1,Q2,Q3,Q4,의견
1,2026-12-01 10:00,240,김철수,010-1234-5678,1,5,4,2,5,좋은 서비스였습니다
2,2026-12-01 10:05,31,이영희,010-2234-5678,2,3,3,3,3,없음
3,2026-12-01 10:09,300,박민수,010-3234-5678,1,4,99,2,4,대기 시간이 길었어요
4,2026-12-01 10:20,280,최지우,010-4234-5678,2,2,무응답,4,1,없음
5,2026-12-01 10:31,190,정하나,010-5234-5678,2,1,2,5,2,직원이 친절했습니다
6,2026-12-01 10:40,210,한지민,010-6234-5678,1,4,5,1,4,
"""
PRIVATE = ["김철수", "010-1234", "좋은 서비스", "대기 시간", "직원이"]
BOOK = """variable,question_type,min_value,max_value,missing_codes,scale_name,reverse_scored
성별,numeric,,,,,
Q1,numeric,1,5,,만족,
Q2,numeric,1,5,99|무응답,만족,
Q3,numeric,1,5,,만족,true
Q4,numeric,1,5,,만족,
의견,text,,,,,
"""


@pytest.fixture
def work(tmp_path, monkeypatch) -> Path:
    monkeypatch.chdir(tmp_path)
    Path("raw.csv").write_text(RAW, encoding="utf-8")
    Path("book.csv").write_text(BOOK, encoding="utf-8")
    return tmp_path


@pytest.fixture
def run(capsys):
    def call(*args: str) -> tuple[int, dict]:
        code = cli.main(list(args))
        output = capsys.readouterr().out
        assert not any(secret in output for secret in PRIVATE)
        return code, json.loads(output)

    return call


OPTIONS = [
    "raw.csv", "--codebook", "book.csv", "--id-column", "번호",
    "--duration-column", "소요시간", "--minimum-seconds", "60",
]


def test_inspect_describes_columns_without_answers(work, run) -> None:
    code, result = run("inspect", "raw.csv", "--codebook-draft", "draft.csv")
    assert code == 0
    columns = {entry["name"]: entry for entry in result["columns"]}
    roles = {name: entry["suggested_role"] for name, entry in columns.items()}
    assert [roles[name] for name in ("번호", "타임스탬프", "소요시간", "이름", "연락처", "Q1")] == [
        "id", "timestamp", "duration", "name", "contact", "item",
    ]
    assert columns["Q2"]["suggested_question_type"] == "numeric"
    assert columns["Q2"]["possible_missing_codes"] == [99, "무응답"]
    assert columns["의견"]["categories"] == []
    draft = pd.read_csv("draft.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    assert draft["variable"].tolist() == ["성별", "Q1", "Q2", "Q3", "Q4", "의견"]
    # The researcher decides these, so a draft must not fill them in.
    assert (draft[["missing_codes", "scale_name", "reverse_scored"]] == "").all(axis=None)
    parse_codebook(Path("draft.csv").read_bytes(), list(columns))
    code, result = run("inspect", "raw.csv", "--codebook-draft", "draft.csv")
    assert (code, result["error"]["code"]) == (1, "draft_exists")


def test_mixed_items_count_unknown_text_without_showing_it() -> None:
    survey = read_survey("a.csv", "q\n1\n2\n3\nmy secret\nN/A\n".encode())
    entry = inspection.describe_columns(survey)[0]
    assert entry["text_among_numbers"] == {
        "answers": [{"answer": "N/A", "count": 1}], "hidden_answers": 1,
    }


def test_inspect_recognizes_multi_select() -> None:
    survey = read_survey("a.csv", "q\nA┋B\nA\nB┋C\nA┋C\nA┋B┋C\n".encode())
    entry = inspection.describe_columns(survey)[0]
    assert entry["suggested_multi_select_separator"] == "┋"
    assert {item["answer"]: item["count"] for item in entry["categories"]} == {"A": 4, "B": 3, "C": 3}


def test_validate_reports_flags_and_decisions(work, run) -> None:
    code, result = run("validate", *OPTIONS)
    assert code == 0
    # Fewer than six rating items are checked for identical answers only when somebody asks for it.
    assert result["summary"]["flag_counts"] == {"fast": 1}
    chosen = [part for name in ("Q1", "Q2", "Q3", "Q4") for part in ("--rating-item", name)]
    _, asked = run("validate", *OPTIONS, *chosen)
    assert asked["summary"]["flag_counts"] == {"same_answer": 1, "fast": 1}
    assert result["summary"]["flagged_rows"]["rows"][0]["row"] == 3
    asked = {entry["code"]: entry["value"] for entry in result["decisions"]}
    assert asked["missing_codes"] == {"Q2": "99|무응답"}
    assert asked["reverse_items"] == ["Q3"]
    assert asked["scales"] == {"만족": ["Q1", "Q2", "Q3", "Q4"]}
    assert "이름" in asked["columns_left_out"]
    assert "open_text" in {entry["code"] for entry in result["warnings"]}
    assert sorted(path.name for path in work.iterdir()) == ["book.csv", "raw.csv"]


def test_undeclared_missing_code_is_warned_about(work, run) -> None:
    Path("book.csv").write_text("variable,question_type\nQ2,numeric\n", encoding="utf-8")
    _, result = run("validate", "raw.csv", "--codebook", "book.csv")
    codes = {entry["code"] for entry in result["warnings"]}
    assert {"possible_missing", "mixed_answers"} <= codes
    assert "text_as_missing" in {entry["code"] for entry in result["decisions"]}


def test_build_waits_for_confirmation_and_repeats_exactly(work, run) -> None:
    code, result = run("build", *OPTIONS, "--out", "first")
    assert (code, result["status"]) == (3, "needs_confirmation")
    assert not Path("first").exists()
    token = result["confirmation_token"]
    assert run("validate", *OPTIONS)[1]["confirmation_token"] == token

    code, result = run("build", *OPTIONS, "--out", "first", "--confirm", token)
    assert (code, result["status"]) == (0, "ok")
    manifest = json.loads(Path("first/manifest.json").read_text(encoding="utf-8"))
    listed = {entry["path"] for entry in manifest["files"]} | {"manifest.json"}
    assert listed == {path.name for path in Path("first").iterdir()}
    assert manifest["confirmation_token"] == token
    for path in Path("first").iterdir():
        text = path.read_bytes().decode("utf-8", errors="ignore")
        assert "김철수" not in text and "010-1234" not in text
        if not path.name.startswith("analysis_data"):
            assert "좋은 서비스" not in text, path.name

    code, _ = run(
        "build", "raw.csv", "--codebook", "book.csv", "--config", "first/run_config.json",
        "--out", "second", "--confirm", token,
    )
    assert code == 0
    for path in Path("first").iterdir():
        assert path.read_bytes() == (Path("second") / path.name).read_bytes()
    code, result = run("build", *OPTIONS, "--out", "first", "--confirm", token)
    assert (code, result["error"]["code"]) == (1, "output_exists")


@pytest.mark.parametrize("changed", ["raw.csv", "book.csv", "option"])
def test_any_change_needs_a_new_confirmation(work, run, changed: str) -> None:
    token = run("validate", *OPTIONS)[1]["confirmation_token"]
    extra = []
    if changed == "raw.csv":
        Path(changed).write_text(RAW.replace("1,5,4,2,5", "1,5,4,2,4"), encoding="utf-8")
    elif changed == "book.csv":
        Path(changed).write_text(BOOK.replace("true", ""), encoding="utf-8")
    else:
        extra = ["--missing-threshold", "50"]
    code, result = run("build", *OPTIONS, *extra, "--out", "x", "--confirm", token)
    assert (code, result["error"]["code"]) == (3, "stale_token")
    assert not Path("x").exists()


@pytest.mark.parametrize(
    ("args", "code", "error"),
    [
        (["inspect", "none.csv"], 1, "file_not_found"),
        (["inspect", "book.pdf"], 1, "file_not_found"),
        (["inspect"], 2, "usage"),
        (["explode"], 2, "usage"),
        (["inspect", "raw.csv", "--header-row", "99"], 1, "invalid_input"),
        (["validate", "raw.csv"], 1, "no_items"),
        (["validate", "raw.csv", "--item", "Q9"], 1, "unknown_column"),
        (["validate", "raw.csv", "--item", "Q1", "--id-column", "Q1"], 1, "id_as_item"),
        (["validate", "raw.csv", "--item", "Q1", "--start-column", "타임스탬프"], 1, "bad_time_columns"),
        (["validate", "raw.csv", "--item", "Q1", "--minimum-seconds", "9"], 1, "no_time_columns"),
        (["validate", "raw.csv", "--item", "Q1", "--missing-threshold", "0"], 1, "bad_config"),
        (["validate", "raw.csv", "--item", "Q1", "--config", "raw.csv"], 1, "bad_config"),
        (["validate", "raw.csv", "--codebook", "raw.csv"], 1, "invalid_input"),
        (["inspect", "broken.xlsx"], 1, "invalid_input"),
        (["inspect", "broken.sav"], 1, "invalid_input"),
    ],
)
def test_errors_are_json(work, run, args: list[str], code: int, error: str) -> None:
    for name in ("broken.xlsx", "broken.sav"):
        Path(name).write_bytes(b"not a real file")
    for lang in ("zh", "en"):
        extra = ["--lang", lang] if code == 1 else []
        exit_code, result = run(*args, *extra)
        assert exit_code == code
        assert (result["status"], result["error"]["code"]) == ("error", error)
        if extra and lang == "en" and error != "unknown_column":
            assert result["error"]["message"].isascii(), result["error"]["message"]


def test_worksheets_are_named(work, run) -> None:
    with pd.ExcelWriter("a.xlsx") as writer:
        pd.DataFrame({"q": [1]}).to_excel(writer, sheet_name="one", index=False)
        pd.DataFrame({"r": [1]}).to_excel(writer, sheet_name="two", index=False)
    _, result = run("inspect", "a.xlsx")
    assert result["warnings"][0]["code"] == "first_sheet"
    assert run("inspect", "a.xlsx", "--sheet", "two")[1]["columns"][0]["name"] == "r"
    assert run("inspect", "a.xlsx", "--sheet", "no")[1]["error"]["code"] == "unknown_sheet"


def test_module_prints_utf8_in_a_legacy_console(work) -> None:
    root = str(Path(cli.__file__).resolve().parent.parent)
    result = subprocess.run(
        [sys.executable, "-W", "ignore", "-m", "survey_data_review", "inspect", "raw.csv"],
        capture_output=True, check=True,
        env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONPATH": root},
    )
    assert json.loads(result.stdout.decode("utf-8"))["columns"][0]["name"] == "번호"


@pytest.mark.skipif(not shutil.which("Rscript"), reason="R is not installed")
@pytest.mark.parametrize("locale", ["C", "C.UTF-8"])
def test_r_reads_every_row_in_any_locale(work, run, locale: str) -> None:
    token = run("validate", *OPTIONS)[1]["confirmation_token"]
    run("build", *OPTIONS, "--out", "out", "--confirm", token)
    result = subprocess.run(
        ["Rscript", "analysis_R.R"], cwd="out", check=True, capture_output=True, text=True,
        env={**os.environ, "LC_ALL": locale},
    )
    assert "invalid input" not in result.stderr
    summary = pd.read_csv("out/analysis_summary_R.csv")
    # Six items, then the reversed Q3 and the scale score.
    assert summary["n"].tolist() == [6, 6, 4, 6, 6, 5, 6, 4]
    counts = pd.read_csv("out/analysis_frequencies_R.csv")
    # Written by one respondent, so it is counted above and not shown here.
    assert "없음" not in counts["value"].tolist()
