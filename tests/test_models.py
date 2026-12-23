"""Guide 3: the agent infers the research model, the researcher decides it."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from survey_data_review import cli, inspection, models
from survey_data_review.reading import read_survey

BOOK = "variable,question_type,scale_name\n" + "".join(
    f"{stem}{number},numeric,{stem}\n"
    for stem in ("서비스품질", "신뢰", "재방문의도")
    for number in (1, 2, 3)
)
MODEL = {
    "type": "mediation",
    "constructs": [
        {"name": "서비스 품질", "role": "independent", "items": ["서비스품질1", "서비스품질2", "서비스품질3"]},
        {"name": "신뢰", "role": "mediator", "items": ["신뢰1", "신뢰2", "신뢰3"]},
        {"name": "재방문 의도", "role": "dependent", "items": ["재방문의도1", "재방문의도2", "재방문의도3"]},
    ],
    "paths": [
        {"from": "서비스 품질", "to": "신뢰", "hypothesis": "H1"},
        {"from": "신뢰", "to": "재방문 의도", "hypothesis": "H2"},
    ],
    "confidence": "medium",
    "reasoning": "題目名稱分成服務品質、信任和再訪意圖三組。",
    "alternatives": ["三個構面的相關研究"],
}


def survey() -> pd.DataFrame:
    random = np.random.default_rng(0)
    frame = pd.DataFrame({"번호": range(1, 41), "성별": random.integers(1, 3, 40)})
    for line in BOOK.splitlines()[1:]:
        frame[line.split(",")[0]] = random.integers(1, 6, 40)
    return frame


@pytest.fixture
def work(tmp_path, monkeypatch) -> Path:
    monkeypatch.chdir(tmp_path)
    survey().to_csv("raw.csv", index=False, encoding="utf-8")
    Path("book.csv").write_text(BOOK, encoding="utf-8")
    write("model.json", MODEL)
    return tmp_path


def write(name: str, model: dict) -> None:
    Path(name).write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def run(capsys):
    def call(*args: str) -> tuple[int, dict]:
        code = cli.main(list(args))
        return code, json.loads(capsys.readouterr().out)

    return call


PROPOSE = ["model", "raw.csv", "--propose", "model.json", "--report", "model.md"]
BUILD = ["build", "raw.csv", "--codebook", "book.csv", "--out", "package"]


def test_evidence_shows_structure_but_no_relations(work, run) -> None:
    _, result = run("model", "raw.csv")
    evidence = result["evidence"]
    assert set(evidence["groups_from_names"]) == {"서비스품질", "신뢰", "재방문의도"}
    assert [entry["name"] for entry in evidence["background_items"]] == ["성별"]
    assert evidence["names_show_content"] is True
    assert not re.search(r"correlation|eigen|p_value|alpha", json.dumps(evidence))


def test_bare_question_numbers_show_no_content() -> None:
    frame = survey()[["신뢰1", "신뢰2", "신뢰3"]].set_axis(["Q1", "Q2", "Q3"], axis=1)
    read = read_survey("a.csv", frame.to_csv(index=False).encode())
    evidence = models.evidence(read, inspection.describe_columns(read))
    assert evidence["groups_from_names"] == {} and evidence["names_show_content"] is False
    read.labels = {name: "직원을 신뢰한다" for name in frame}
    assert models.evidence(read, inspection.describe_columns(read))["names_show_content"]


def test_design_clues_are_found() -> None:
    frame = survey().rename(columns={"신뢰1": "사전 신뢰", "신뢰2": "사후 신뢰", "성별": "학교"})
    read = read_survey("a.csv", frame.to_csv(index=False).encode())
    evidence = models.evidence(read, inspection.describe_columns(read))
    assert evidence["time_markers"] == ["사전 신뢰", "사후 신뢰"]
    assert evidence["cluster_items"] == ["학교"]


def codes(result: dict, part: str) -> set[str]:
    return {entry["code"] for entry in result[part]}


def test_a_fitting_model_is_recorded_without_asking(work, run) -> None:
    code, result = run(*PROPOSE)
    assert code == 0 and result["guide_state"]["research_model"] == "inferred"
    report = Path("model.md").read_text(encoding="utf-8")
    assert "中介模型" in report and "flowchart LR" in report and "尚未確認" in report
    _, result = run(*BUILD)
    assert "research_model" not in codes(result, "decisions")
    assert "model_scale_differs" not in codes(result, "warnings")
    assert run(*BUILD, "--confirm", result["confirmation_token"])[0] == 0
    manifest = json.loads(Path("package/manifest.json").read_text(encoding="utf-8"))
    assert manifest["guides"]["research_model"] == {
        "state": "inferred", "answered_on": None, "type": "mediation",
    }
    # Only a model the researcher settled is saved as data.
    assert Path("package/research_model.md").exists() and not Path("package/research_model.json").exists()


def test_a_confirmed_model_is_packaged(work, run) -> None:
    run(*PROPOSE)
    run("answer", "raw.csv", "--model", "confirmed")
    assert run("model", "raw.csv")[1]["already_done"]
    _, result = run(*BUILD)
    assert run(*BUILD, "--confirm", result["confirmation_token"])[0] == 0
    saved = json.loads(Path("package/research_model.json").read_text(encoding="utf-8"))
    assert saved["type"] == "mediation"


def test_correction_replaces_the_inference(work, run) -> None:
    run(*PROPOSE)
    assert run("answer", "raw.csv", "--model", "corrected")[1]["error"]["code"] == "model_file_needed"
    write("fixed.json", {**MODEL, "type": "path_or_sem", "reasoning": "研究者說明"})
    code, _ = run("answer", "raw.csv", "--model", "corrected", "--model-file", "fixed.json")
    assert code == 0
    _, result = run(*BUILD)
    assert run(*BUILD, "--confirm", result["confirmation_token"])[0] == 0
    assert json.loads(Path("package/research_model.json").read_text(encoding="utf-8"))["type"] == "path_or_sem"
    report = Path("package/research_model.md").read_text(encoding="utf-8")
    assert "已更正" in report and "結構方程模型" in report


def test_undecided_does_not_block_but_is_noted(work, run) -> None:
    run(*PROPOSE)
    run("answer", "raw.csv", "--model", "undecided")
    code, result = run(*BUILD)
    assert result["status"] == "needs_confirmation"
    assert "model_undecided" in {entry["code"] for entry in result["warnings"]}
    assert run(*BUILD, "--confirm", result["confirmation_token"])[0] == 0
    assert not Path("package/research_model.json").exists()


def test_unknown_cannot_be_confirmed(work, run) -> None:
    write("model.json", {"type": "unknown", "reasoning": "Only Q1, Q2."})
    run(*PROPOSE)
    assert run("answer", "raw.csv", "--model", "confirmed")[1]["error"]["code"] == "unknown_model"


def test_answer_needs_a_proposal(work, run) -> None:
    assert run("answer", "raw.csv", "--model", "confirmed")[1]["error"]["code"] == "propose_first"
    assert run("model", "raw.csv", "--report", "model.md")[1]["error"]["code"] == "incomplete_model"


def test_only_a_mismatch_with_the_codebook_is_asked_about(work, run) -> None:
    mixed = json.loads(json.dumps(MODEL))
    mixed["constructs"][1]["items"] = ["신뢰1", "신뢰2"]
    mixed["constructs"].append({"name": "성별", "role": "control", "items": ["성별"]})
    write("model.json", mixed)
    run(*PROPOSE)
    _, result = run("validate", "raw.csv", "--codebook", "book.csv")
    asked = next(entry for entry in result["decisions"] if entry["code"] == "research_model")
    assert asked["value"] == {"not_exported": ["성별"], "scale_differs": ["신뢰"]}
    run("answer", "raw.csv", "--model", "confirmed")
    _, result = run("validate", "raw.csv", "--codebook", "book.csv")
    assert "research_model" not in codes(result, "decisions")
    messages = {entry["code"]: entry["message"] for entry in result["warnings"]}
    assert "성별" in messages["model_items_missing"]
    assert "신뢰" in messages["model_scale_differs"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"type": "magic"}, "type"),
        ({"type": "moderation"}, "moderator"),
        ({"constructs": MODEL["constructs"][:2], "paths": []}, "dependent"),
        ({"constructs": [{"name": "X", "role": "independent", "items": ["Q9"]}]}, "Q9"),
        ({"paths": [{"from": "신뢰", "to": "없음"}]}, "to"),
        ({"paths": [{"from": "신뢰", "to": "신뢰"}]}, "paths"),
        ({"reasoning": " "}, "reasoning"),
        ({"extra": 1}, "extra"),
    ],
)
def test_faulty_models_are_explained(work, run, change: dict, reason: str) -> None:
    write("model.json", {**MODEL, **change})
    code, result = run(*PROPOSE)
    assert (code, result["error"]["code"]) == (1, "bad_model")
    assert reason in result["error"]["message"]
    assert not Path("model.md").exists()


def test_diagram_draws_moderation_and_escapes_names() -> None:
    model = {
        "constructs": [
            {"name": 'X "new"'}, {"name": "W"}, {"name": "Y"},
        ],
        "paths": [{"from": 'X "new"', "to": "Y", "moderator": "W", "hypothesis": "H1"}],
    }
    text = models.diagram(model)
    assert 'c0["X #quot;new#quot;"]' in text and "c1 -.->" in text


def test_english_report_has_no_chinese(work, run) -> None:
    write("model.json", {**MODEL, "reasoning": "Three named groups.", "alternatives": []})
    code, _ = run(*PROPOSE, "--lang", "en")
    assert code == 0
    assert not re.search(r"[\u3400-\u9fff]", Path("model.md").read_text(encoding="utf-8"))
