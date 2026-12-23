"""Work instructions for AI agents. They block nothing and ask the researcher once."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from survey_data_review import cli, guides, quality
from survey_data_review.reading import read_survey

ITEMS = [f"Q{number}" for number in range(1, 26)]


def people(rows: int = 150, seed: int = 1) -> pd.DataFrame:
    """Answers driven by five traits, with ordinary timing and varied comments."""
    random = np.random.default_rng(seed)
    traits = np.repeat(random.normal(size=(rows, 5)), 5, axis=1)
    answers = np.clip(np.rint(3.2 + traits + random.normal(size=(rows, 25)) * 0.9), 1, 5)
    frame = pd.DataFrame(answers.astype(int), columns=ITEMS)
    start = pd.Timestamp("2026-12-01 09:00")
    waits = pd.to_timedelta(np.cumsum(random.exponential(1800, rows)), unit="s")
    frame.insert(0, "타임스탬프", (start + waits).strftime("%Y-%m-%d %H:%M:%S"))
    frame.insert(1, "소요시간", random.lognormal(5.5, 0.5, rows).astype(int))
    letters = list("가나다라마바사아자차카타파하고는을이")
    frame["의견"] = ["".join(random.choice(letters, 25)) for _ in range(rows)]
    return frame


def analyze(frame: pd.DataFrame) -> dict:
    data = frame.to_csv(index=False).encode("utf-8")
    return quality.analyze(read_survey("a.csv", data))


def codes(result: dict) -> set[str]:
    return {signal["code"] for signal in result["signals"]}


# The analysis


@pytest.mark.parametrize("seed", range(5))
def test_ordinary_answers_raise_no_clear_trace(seed: int) -> None:
    result = analyze(people(seed=seed))
    assert result["level"] == "low"
    assert not [s for s in result["signals"] if s["strength"] == "strong"]
    assert set(result["checked"]) == {"rating_answers", "open_text", "timing"}


def test_random_answers_look_unrelated() -> None:
    random = np.random.default_rng(0)
    result = analyze(pd.DataFrame(random.integers(1, 6, (150, 25)), columns=ITEMS))
    assert "unrelated_items" in codes(result) and result["level"] == "moderate"


def test_copied_and_edited_rows_are_located() -> None:
    frame = people()[ITEMS]
    varied = frame.index[frame.nunique(axis=1) >= 4][:10]
    frame.iloc[140:150] = frame.loc[varied].to_numpy()
    for row in range(145, 150):
        frame.loc[row, "Q3"] = frame.loc[row, "Q3"] % 5 + 1
    result = analyze(frame)
    assert {"copied_rows", "near_copies"} <= codes(result)
    rows = {row for signal in result["signals"] for row in signal["rows"]}
    assert set(range(142, 152)) <= rows


def test_batch_made_data_is_high() -> None:
    frame = people()
    random = np.random.default_rng(0)
    steps = pd.to_timedelta(np.cumsum(random.normal(60, 4, len(frame))), unit="s")
    frame["타임스탬프"] = (pd.Timestamp("2026-12-01") + steps).strftime("%Y-%m-%d %H:%M:%S")
    frame["소요시간"] = random.normal(240, 6, len(frame)).astype(int)
    frame["의견"] = "전반적으로 서비스가 매우 만족스러웠고 직원들이 친절했습니다"
    result = analyze(frame)
    assert {"uniform_duration", "regular_submissions", "repeated_text"} <= codes(result)
    assert result["level"] == "high"


def test_ai_phrases_are_enough_and_short_replies_are_not() -> None:
    frame = people()
    frame["의견"] = "없음"
    assert "repeated_text" not in codes(analyze(frame))
    frame.loc[3, "의견"] = "As an AI language model, I do not have personal opinions."
    result = analyze(frame)
    assert result["level"] == "high"
    assert [s["rows"] for s in result["signals"] if s["code"] == "ai_phrases"] == [[5]]


def test_too_little_data_is_not_called_low() -> None:
    assert analyze(people(rows=12)[ITEMS[:3]])["level"] == "insufficient"


# The conversation


@pytest.fixture
def work(tmp_path, monkeypatch) -> Path:
    monkeypatch.chdir(tmp_path)
    people().to_csv("raw.csv", index=False, encoding="utf-8")
    Path("book.csv").write_text("variable,question_type\nQ1,numeric\nQ2,numeric\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def run(capsys):
    def call(*args: str) -> tuple[int, dict]:
        code = cli.main(list(args))
        return code, json.loads(capsys.readouterr().out)

    return call


def submit(run, level: str = "low", *more: str) -> dict:
    code, result = run(
        "quality", "raw.csv", "--ai-level", level, "--ai-assessment", "各題之間有合理關聯。", *more,
    )
    assert code == 0
    return result


BUILD = ["build", "raw.csv", "--codebook", "book.csv", "--out", "package"]


def questions(result: dict) -> set[str]:
    guided = {"response_quality", "question_source", "research_model"}
    return {entry["code"] for entry in result["decisions"]} & guided


def finish(run, *command: str) -> dict:
    token = run(*command)[1]["confirmation_token"]
    assert run(*command, "--confirm", token)[0] == 0
    return json.loads(Path("package/manifest.json").read_text(encoding="utf-8"))


def test_guides_are_for_the_agent_and_block_nothing(work, run) -> None:
    code, result = run("guide", "raw.csv")
    assert (code, result["status"]) == (0, "ok")
    assert [guide["id"] for guide in result["guides"]] == [
        "response_quality", "question_source", "research_model",
    ]
    assert "Do not forward" in result["audience"]
    assert not any("ask_researcher" in guide for guide in result["guides"])
    assert run("inspect", "raw.csv")[1]["columns"]
    assert run("validate", "raw.csv", "--item", "Q1")[1]["summary"]


def test_a_package_can_be_built_without_any_guide_and_says_so(work, run) -> None:
    _, result = run(*BUILD)
    assert result["status"] == "needs_confirmation"
    assert questions(result) == {"question_source"}
    assert next(d for d in result["decisions"] if d["code"] == "question_source")["optional"]
    manifest = finish(run, *BUILD)
    assert manifest["guides_not_done"] == ["response_quality", "question_source", "research_model"]
    assert "guides_not_done" in {entry["code"] for entry in manifest["warnings"]}
    assert not Path("package/response_quality.md").exists()


def test_nothing_is_asked_when_nothing_is_unusual(work, run) -> None:
    _, result = run("quality", "raw.csv")
    assert result["analysis"]["level"] == "low" and result["limits"]
    assert not Path("raw.csv.guides.json").exists()
    assert submit(run)["guide_state"]["response_quality"] == "nothing_unusual"
    run("answer", "raw.csv", "--question-source", "skip")
    assert questions(run(*BUILD)[1]) == set()
    assert run("quality", "raw.csv")[1]["already_done"]
    manifest = finish(run, *BUILD)
    assert manifest["guides"]["question_source"]["state"] == "declined"
    assert "作答品質檢查" in Path("package/response_quality.md").read_text(encoding="utf-8")


def test_clear_irregularities_are_asked_once_with_the_other_decisions(work, run) -> None:
    submit(run, "high")
    _, result = run(*BUILD)
    assert "response_quality" in questions(result)
    token = result["confirmation_token"]
    run("answer", "raw.csv", "--answered-by", "people", "--note", "紙本登錄", "--question-source", "skip")
    # Recording an answer changes no data, so the researcher does not have to confirm again.
    assert run(*BUILD, "--confirm", token)[0] == 0
    manifest = json.loads(Path("package/manifest.json").read_text(encoding="utf-8"))
    assert manifest["guides"]["response_quality"]["note"] == "紙本登錄"
    assert "response_quality" not in {entry["code"] for entry in manifest["decisions"]}
    assert "由真人填寫" in Path("package/response_quality.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(("answer", "code"), [("not-people", "not_human"), ("unsure", "human_unsettled")])
def test_doubts_are_carried_into_the_package(work, run, answer: str, code: str) -> None:
    submit(run)
    run("answer", "raw.csv", "--answered-by", answer)
    assert code in {entry["code"] for entry in run("inspect", "raw.csv")[1]["warnings"]}
    assert code in {entry["code"] for entry in finish(run, *BUILD)["warnings"]}


def test_changed_data_starts_over(work, run) -> None:
    submit(run)
    people(seed=9).to_csv("raw.csv", index=False)
    assert run("inspect", "raw.csv")[1]["guide_state"]["response_quality"] == "not_done"


def test_answers_cannot_come_before_the_analysis(work, run) -> None:
    code, result = run("answer", "raw.csv", "--answered-by", "people")
    assert (code, result["error"]["code"]) == (1, "analyze_first")
    code, result = run("quality", "raw.csv", "--ai-level", "low")
    assert (code, result["error"]["code"]) == (1, "incomplete_report")


def test_question_sources_are_checked_and_packaged(work, run) -> None:
    run("answer", "raw.csv", "--question-source", "check")
    _, result = run(*BUILD)
    assert "sources_pending" in {entry["code"] for entry in result["warnings"]}
    run("answer", "raw.csv", "--sources-draft", "sources.csv")
    table = pd.read_csv("sources.csv", dtype=str, keep_default_na=False)
    assert "타임스탬프" not in table["variable"].tolist()

    table = table[table["variable"].isin(["Q1", "Q2"])].copy()
    table["match"] = ["exact", "not_found"]
    table.to_csv("sources.csv", index=False)
    _, result = run("answer", "raw.csv", "--sources", "sources.csv")
    assert result["error"]["code"] == "bad_sources"  # A claimed source needs a reference.
    table.loc[table.index[0], ["source_scale", "citation", "source_url"]] = [
        "Example Scale", "Author (2020)", "https://doi.org/10.0000/example",
    ]
    table.to_csv("sources.csv", index=False)
    _, result = run("answer", "raw.csv", "--sources", "sources.csv")
    assert result["source_counts"] == {"exact": 1, "not_found": 1}
    finish(run, *BUILD)
    saved = pd.read_csv("package/question_sources.csv")
    assert saved["match"].tolist() == ["exact", "not_found"]


def test_reports_exist_in_english_and_quote_no_answer(work, run) -> None:
    frame = people()
    frame["의견"] = "비밀스러운 응답 내용이 여기에 있습니다 정말로"
    frame.to_csv("raw.csv", index=False)
    code, _ = run(
        "quality", "raw.csv", "--lang", "en", "--ai-level", "moderate",
        "--ai-assessment", "Comments repeat.", "--report", "en.md",
    )
    text = Path("en.md").read_text(encoding="utf-8")
    assert code == 0 and "비밀" not in text
    assert not re.search(r"[\u3400-\u9fff\uac00-\ud7a3]", text)
    record = Path("raw.csv.guides.json").read_text(encoding="utf-8")
    assert "비밀" not in record


def test_records_from_older_versions_are_ignored_and_damaged_ones_reported(work, run) -> None:
    record = guides.record_path(Path("raw.csv"))
    record.write_text('{"record_version": 1, "source_sha256": "x"}', encoding="utf-8")
    assert len(run("guide", "raw.csv")[1]["guides"]) == 3
    record.write_text("{", encoding="utf-8")
    code, result = run("guide", "raw.csv")
    assert (code, result["error"]["code"]) == (1, "bad_record")
