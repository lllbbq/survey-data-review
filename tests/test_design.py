"""Optional questionnaire design: check a draft, build the files, link the answers."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from docx import Document

from helpers import survey_of
from survey_data_review import cli, design
from survey_data_review.answers import Answers
from survey_data_review.codebook import parse_codebook
from survey_data_review.design import cli as design_cli, output as design_output, text as design_text


def rated(code: str, text: str, **more: object) -> dict:
    return {
        "code": code, "text": text, "type": "scale", "scale": "agree5",
        "source": {"match": "self_made"}, **more,
    }


DRAFT = {
"title":"카페 이용 경험에 관한 설문조사","language":"ko",
"study":{"purpose":"서비스 품질이 신뢰를 거쳐 재방문 의도에 미치는 영향","population":"최근 3개월 내 카페를 이용한 만 19세 이상 성인","mode":"online","minors":False,"ethics":"approved","country":"KR"},
"consent":{"purpose":"본 연구는 카페 이용 경험을 알아보기 위한 학술 연구입니다.","participation":"약 5분 동안 온라인 설문에 응답하게 됩니다.","voluntary":"참여는 자발적이며, 언제든지 불이익 없이 중단할 수 있습니다.","data_use":"응답은 익명으로 처리되며 학술 목적으로만 사용됩니다.","retention":"자료는 연구 종료 후 3년간 보관한 뒤 폐기합니다.","contact":"예시대학교 연구자 (research@example.org)"},
"scales":{"agree5":[{"code":i+1,"label":l} for i,l in enumerate(["전혀 그렇지 않다","그렇지 않다","보통이다","그렇다","매우 그렇다"])]},
"sections":[
 {"title":"이용 경험","questions":[
  {"code":"FREQ","text":"지난 3개월 동안 카페를 한 달 평균 몇 번 방문하셨습니까?","type":"single","options":[{"code":1,"label":"1~2회"},{"code":2,"label":"3~5회"},{"code":3,"label":"6~10회"},{"code":4,"label":"11회 이상"}]},
  {"code":"WHY","text":"카페를 방문하는 주된 이유는 무엇입니까?","type":"multi","options":[{"code":1,"label":"음료"},{"code":2,"label":"공부·업무"},{"code":3,"label":"모임"},{"code":4,"label":"기타","open":True},{"code":5,"label":"해당 없음"}]}]},
 {"title":"매장과 직원","instructions":"가장 자주 방문한 카페 한 곳을 떠올리며 응답해 주십시오.","questions":[
  rated("SQ1","직원이 주문을 정확하게 처리한다."),rated("SQ2","직원이 질문에 친절하게 답한다."),rated("SQ3","주문한 음료가 빨리 나온다."),
  rated("TR1","이 카페가 안내한 내용은 믿을 수 있다."),rated("TR2","이 카페는 고객과의 약속을 지킨다."),rated("TR3","이 카페의 안내는 믿기 어렵다.",reverse=True),
  rated("RV1","이 카페를 다시 방문할 생각이 있다."),rated("RV2","다음에도 이 카페를 먼저 떠올릴 것이다."),rated("RV3","이 카페를 계속 이용할 계획이다.")]},
 {"title":"응답자 정보","questions":[
  {"code":"GENDER","text":"성별을 선택해 주십시오.","type":"single","options":[{"code":1,"label":"남성"},{"code":2,"label":"여성"},{"code":3,"label":"응답하고 싶지 않음"}]},
  {"code":"AGE","text":"만 나이를 입력해 주십시오.","type":"number","minimum":19,"maximum":99},
  {"code":"JOB","text":"현재 직업이 있습니까?","type":"single","options":[{"code":1,"label":"있음"},{"code":2,"label":"없음"}]},
  {"code":"INCOME","text":"월평균 소득은 얼마입니까?","type":"single","show_if":{"question":"JOB","any_of":[1]},"options":[{"code":1,"label":"200만원 미만"},{"code":2,"label":"200만원~400만원 미만"},{"code":3,"label":"400만원 이상"},{"code":4,"label":"응답하고 싶지 않음"}]},
  {"code":"OPINION","text":"이용하신 카페에 바라는 점이 있다면 적어 주십시오.","type":"text"}]}],
"model":{"type":"mediation","constructs":[{"name":"서비스 품질","role":"independent","items":["SQ1","SQ2","SQ3"]},{"name":"신뢰","role":"mediator","items":["TR1","TR2","TR3"]},{"name":"재방문 의도","role":"dependent","items":["RV1","RV2","RV3"]},{"name":"이용 빈도","role":"control","items":["FREQ"]}],
 "paths":[{"from":"서비스 품질","to":"신뢰","hypothesis":"H1"},{"from":"신뢰","to":"재방문 의도","hypothesis":"H2"}],"confidence":"high","reasoning":"연구자가 설명한 모형"},
}


def changed(**paths: object) -> dict:
    draft = copy.deepcopy(DRAFT)
    draft.update(paths)
    return draft


def question(draft: dict, code: str) -> dict:
    return next(q for s in draft["sections"] for q in s["questions"] if q["code"] == code)


def issues(draft: dict) -> list[dict]:
    spec, found = design.parse(json.dumps(draft, ensure_ascii=False).encode("utf-8"))
    return found if spec is None else design.check(spec)


def codes(draft: dict, where: str | None = None) -> set[str]:
    return {i["code"] for i in issues(draft) if where is None or i["where"] == where}


def parsed(draft: dict = DRAFT) -> dict:
    return design.parse(json.dumps(draft, ensure_ascii=False).encode("utf-8"))[0]


# Checks


def test_sound_draft_has_only_hints() -> None:
    assert {issue["severity"] for issue in issues(DRAFT)} == {"hint"}


@pytest.mark.parametrize(
    ("code", "text", "expected"),
    [
        ("SQ1", "직원의 태도와 매장의 청결이 만족스럽다.", "two_questions"),
        ("SQ1", "가격과 품질에 만족한다.", "two_questions"),
        ("SQ1", "직원이 친절하지 않다고 생각한 적이 없다.", "double_negative"),
        ("SQ1", "이 카페가 좋다는 것은 당연히 사실이다.", "leading"),
        ("SQ1", "직원이 항상 친절하다.", "absolute"),
        ("SQ1", "직원이 친절하지 않다.", "negative_item"),
        ("SQ1", "최근 이 카페를 방문했다.", "vague_time"),
        ("SQ1", "이 카페의 CRM 안내가 유용하다.", "abbreviation"),
        ("OPINION", "연락처를 남겨 주십시오.", "identifier"),
        ("SQ1", "TODO", "placeholder"),
    ],
)
def test_korean_wording_is_checked(code: str, text: str, expected: str) -> None:
    draft = changed()
    question(draft, code)["text"] = text
    assert expected in codes(draft, code)


@pytest.mark.parametrize(
    ("language", "text", "expected", "clean"),
    [
        ("zh-Hant", "店員的態度和店面清潔令我滿意。", "two_questions", "我會參與店家的活動。"),
        ("zh-Hant", "難道您不認為店員很親切嗎？", "leading", "店員很親切。"),
        ("zh-Hant", "我不是從未感到滿意。", "double_negative", "這裡的飲料與眾不同。"),
        ("zh-Hans", "我经常来这家店。", "vague_time", "我过去一个月经常来这家店。"),
        ("en", "The staff are friendly and the shop is clean.", "two_questions", "The staff are friendly."),
        ("en", "Don't you agree that the staff are friendly?", "leading", "The staff are friendly."),
    ],
)
def test_other_languages_are_checked(language: str, text: str, expected: str, clean: str) -> None:
    draft = changed(language=language)
    question(draft, "SQ1")["text"] = text
    assert expected in codes(draft, "SQ1")
    question(draft, "SQ1")["text"] = clean
    assert expected not in codes(draft, "SQ1")


def options(*labels: str) -> list[dict]:
    return [{"code": number, "label": label} for number, label in enumerate(labels, start=1)]


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (("1~3회", "3~5회", "6회 이상"), {"options_overlap"}),
        (("20대 이하 29세", "35~39세", "40세 이상"), {"options_gap"}),
        (("20歲未滿", "20-29歲", "30歲以上"), set()),
        (("Under 20", "20-29", "30 or older"), set()),
        (("1년 미만", "1년~3년 미만", "3년 이상"), set()),
        (("30세 이하", "30~39세", "40세 이상"), {"options_overlap"}),
        (("1,000원 미만", "1,000원~2,000원 미만", "2,000원 이상"), set()),
        (("서울", "광주", "부산"), set()),
    ],
)
def test_ranges_must_meet_without_overlap(labels: tuple[str, ...], expected: set[str]) -> None:
    draft = changed()
    question(draft, "FREQ")["options"] = options(*labels)
    assert codes(draft, "FREQ") & {"options_overlap", "options_gap"} == expected


def test_consent_sources_and_sensitive_questions() -> None:
    draft = changed()
    draft["consent"]["retention"] = ""
    del question(draft, "TR2")["source"]
    question(draft, "TR1")["source"] = {"match": "exact", "source_scale": "X", "citation": "Y"}
    question(draft, "INCOME")["options"].pop()
    found = {(i["severity"], i["code"], i["where"]) for i in issues(draft)}
    assert ("error", "consent_missing", "consent.retention") in found
    assert ("error", "source_missing", "TR2") in found
    assert ("error", "source_incomplete", "TR1") in found
    assert ("warning", "sensitive", "INCOME") in found


def test_model_and_ethics_are_checked() -> None:
    draft = changed()
    draft["study"].update(ethics="unknown", minors=True)
    draft["model"]["constructs"][2]["items"] = ["RV1", "RV2"]
    draft["sections"][1]["title"] = "신뢰"
    assert {"ethics_open", "minors", "few_items", "title_reveals", "unused_questions"} <= codes(draft)
    assert "no_model" in codes(changed(model=None))


def test_every_structural_problem_is_listed_at_once() -> None:
    draft = changed(language="fr", extra=1)
    question(draft, "SQ1")["scale"] = "missing"
    question(draft, "SQ2")["code"] = "SQ3"
    question(draft, "INCOME")["show_if"] = {"question": "OPINION", "any_of": [1]}
    question(draft, "AGE")["minimum"] = 100
    spec, found = design.parse(json.dumps(draft).encode())
    assert spec is None
    assert {"unknown_scale", "duplicate_code", "bad_condition", "schema"} <= {i["code"] for i in found}
    assert {"file", "language"} <= {i["where"] for i in found}


# Commands


@pytest.fixture
def work(tmp_path, monkeypatch) -> Path:
    monkeypatch.chdir(tmp_path)
    write(DRAFT)
    return tmp_path


def write(draft: dict) -> None:
    Path("draft.json").write_text(json.dumps(draft, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def run(capsys):
    def call(*args: str) -> tuple[int, dict]:
        # "design" picks the separate command.
        code = design_cli.main(list(args[1:])) if args[0] == "design" else cli.main(list(args))
        return code, json.loads(capsys.readouterr().out)

    return call


def build(run, folder: str = "package") -> None:
    token = run("design", "check", "draft.json")[1]["confirmation_token"]
    assert run("design", "build", "draft.json", "--out", folder, "--confirm", token)[0] == 0


def answers(rows: int = 40, refuse: int = 0) -> pd.DataFrame:
    """What Google Forms exports for the script this package writes."""
    random = np.random.default_rng(0)
    spec = parsed()
    words = design_text.RESPONDENT["ko"]
    frame = pd.DataFrame({"타임스탬프": pd.date_range("2026-12-01", periods=rows, freq="37min").astype(str)})
    frame[design_output.form_title("CONSENT", words["consent_question"])] = words["agree"]
    for entry in design.questions_of(spec):
        name = design_output.form_title(entry["code"], entry["text"])
        labels = [option["label"] for option in entry["options"]]
        if entry["type"] == "scale":
            frame[name] = random.integers(1, 6, rows)
        elif entry["type"] == "single":
            frame[name] = random.choice(labels, rows)
        elif entry["type"] == "multi":
            frame[name] = [", ".join(random.choice(labels, 2, replace=False)) for _ in range(rows)]
        elif entry["type"] == "number":
            frame[name] = random.integers(20, 60, rows)
        else:
            frame[name] = None
    if refuse:
        frame.iloc[-refuse:, 1] = words["disagree"]
        frame.iloc[-refuse:, 2:] = None
    return frame


def test_design_is_optional_and_never_suggested(work, run) -> None:
    answers().to_csv("data.csv", index=False)
    code, result = run("guide", "data.csv")
    assert code == 0 and len(result["guides"]) == 3
    assert not re.search(r"design (start|check|build|link)|questionnaire design", json.dumps(result))


def test_start_returns_questions_advice_and_format(run) -> None:
    code, result = run("design", "start", "--lang", "en")
    assert code == 0 and len(result["ask_researcher"]) == 8
    assert not re.search(r"[\u3400-\u9fff]", json.dumps(result["principles"], ensure_ascii=False))
    assert not any("country" in advice for advice in run("design", "start", "--country", "US")[1]["principles"])
    for advice in result["principles"]:
        assert all(source["url"].startswith("https://") for source in advice["sources"])


def test_errors_stop_the_build_but_not_the_preview(work, run) -> None:
    draft = changed()
    draft["consent"]["contact"] = "[이름 입력]"
    write(draft)
    code, result = run("design", "check", "draft.json", "--preview", "draft.docx")
    assert (code, result["status"]) == (1, "not_ready") and "confirmation_token" not in result
    assert "배포 금지" in Document("draft.docx").sections[0].header.paragraphs[0].text
    assert run("design", "build", "draft.json", "--out", "package")[1]["status"] == "not_ready"
    assert not Path("package").exists()


def test_build_waits_for_confirmation_and_is_repeatable(work, run) -> None:
    code, result = run("design", "build", "draft.json", "--out", "package")
    assert (code, result["status"]) == (3, "needs_confirmation")
    assert run("design", "build", "draft.json", "--out", "package", "--confirm", "x")[1]["error"]["code"] == "stale_token"
    build(run)
    build(run, "again")
    for path in Path("package").iterdir():
        assert path.read_bytes() == (Path("again") / path.name).read_bytes(), path.name
    manifest = json.loads(Path("package/manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        content = (Path("package") / entry["path"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(content).hexdigest()
    parse_codebook(Path("package/codebook.csv").read_bytes())


def test_respondents_see_no_research_notes(work, run) -> None:
    build(run)
    with zipfile.ZipFile("package/questionnaire.docx") as archive:
        text = re.sub(r"<[^>]+>", " ", archive.read("word/document.xml").decode("utf-8"))
    for hidden in ("TR3", "서비스 품질", "재방문 의도", "self_made", "reverse", "초안"):
        assert hidden not in text
    for entry in design.questions_of(parsed()):
        assert entry["text"] in text


@pytest.mark.parametrize("language", design.LANGUAGES)
def test_questionnaire_is_written_in_each_language(language: str) -> None:
    spec = parsed(changed(language=language))
    document = Document(io.BytesIO(design_output.questionnaire_docx(spec)))
    words = design_text.RESPONDENT[language]
    assert words["consent_question"] in [paragraph.text for paragraph in document.paragraphs]
    assert set(words) == set(design_text.RESPONDENT["en"])


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_form_script_runs_against_the_documented_interface(work, run) -> None:
    build(run)
    stub = Path(__file__).with_name("google_forms_stub.js")
    result = subprocess.run(
        ["node", str(stub), "package/google_forms.gs"], capture_output=True, check=True,
    )
    form = json.loads(result.stdout.decode("utf-8"))
    assert form["accepting"] is False
    made = [item for item in form["items"] if item["type"] != "page"]
    assert len(made) == 1 + len(design.questions_of(parsed()))
    assert [item["bounds"] for item in made if item["type"] == "scale"] == [[1, 5]] * 9
    conditional = next(item for item in made if item["title"].startswith("INCOME"))
    assert conditional["required"] is False and "14번" in conditional["help"]


def test_wide_scales_fall_back_to_labels() -> None:
    assert design_output.fits_linear_scale(options("a", "b", "c"))
    assert not design_output.fits_linear_scale(options("a", "b"))
    assert not design_output.fits_linear_scale(options(*"abcdefghijk"))


def test_export_is_linked_and_guides_carry_over(work, run) -> None:
    build(run)
    answers(refuse=2).to_csv("data.csv", index=False, encoding="utf-8")
    code, result = run("design", "link", "data.csv", "--design", "package", "--codebook", "book.csv")
    assert code == 0
    assert len(result["matched_columns"]) == 17
    assert result["settled_guides"] == ["question_source", "research_model"]
    found = {entry["code"]: entry for entry in result["warnings"]}
    assert found["not_consented"]["rows"] == [40, 41]
    assert "타임스탬프" in found["design_extra"]["message"]
    assert "design_missing" not in found

    code, result = run("guide", "data.csv")
    assert [guide["id"] for guide in result["guides"]] == ["response_quality"]
    _, result = run("validate", "data.csv", "--codebook", "book.csv")
    assert result["status"] == "ok", result
    assert {scale["scale"] for scale in result["summary"]["scales"]} == {"서비스 품질", "신뢰", "재방문 의도"}
    assert "model_scale_differs" not in {entry["code"] for entry in result["warnings"]}
    # The two people who did not agree left every required answer blank, and nothing else is wrong.
    assert {row["row"] for row in result["summary"]["codebook_findings"]["rows"]} == {40, 41}
    token = result["confirmation_token"]
    args = ["build", "data.csv", "--codebook", "book.csv", "--out", "out"]
    assert run(*args, "--confirm", token)[0] == 0
    assert "設計問卷時" in Path("out/research_model.md").read_text(encoding="utf-8")


def test_paper_entry_and_labels_are_told_apart(work, run) -> None:
    build(run)
    spec = parsed()
    frame = pd.read_csv("package/data_entry_template.csv", encoding="utf-8-sig")
    for row in range(5):
        frame.loc[row] = [1] + [
            {"scale": row % 5 + 1, "single": 1, "multi": "1;3", "number": 30}.get(q["type"], "")
            for q in design.questions_of(spec)
        ]
    frame.to_csv("paper.csv", index=False)
    _, result = run("design", "link", "paper.csv", "--design", "package", "--codebook", "paper_book.csv")
    assert "not_consented" not in {entry["code"] for entry in result["warnings"]}
    book = pd.read_csv("paper_book.csv", encoding="utf-8-sig", dtype=str).set_index("variable")
    assert book.loc["WHY", "multi_select_separator"] == ";"
    assert book.loc["TR3", "reverse_scored"] == "true"

    labels = {option["code"]: option["label"] for option in spec["scales"]["agree5"]}
    frame["TR1"] = frame["TR1"].map(lambda value: labels[int(value)])
    frame.to_csv("labels.csv", index=False)
    run("design", "link", "labels.csv", "--design", "package", "--codebook", "label_book.csv")
    book = parse_codebook(Path("label_book.csv").read_bytes())
    prepared = Answers(survey_of(pd.read_csv("labels.csv")), book).prepared
    assert prepared["TR1"].tolist() == [1, 2, 3, 4, 5]


def test_columns_match_by_wording_but_never_by_guess() -> None:
    from survey_data_review.design.link import match_columns

    spec = parsed()
    text = question(DRAFT, "SQ1")["text"]
    found, _ = match_columns(spec, [f"3. {text}", "SQ10", "SQ2_old"])
    assert found == {"SQ1": f"3. {text}"}
    found, unclear = match_columns(spec, [f"매장 [{text}]", text])
    assert "SQ1" not in found and len(unclear["SQ1"]) == 2


def test_edited_or_foreign_folders_are_refused(work, run) -> None:
    build(run)
    answers().to_csv("data.csv", index=False)
    path = Path("package/questionnaire.json")
    path.write_text(path.read_text(encoding="utf-8").replace("친절", "불친절"), encoding="utf-8")
    link = ["design", "link", "data.csv", "--codebook", "b.csv", "--design"]
    assert run(*link, "package")[1]["error"]["code"] == "bad_design"
    assert run(*link, "nowhere")[1]["error"]["code"] == "bad_design"
    assert not Path("b.csv").exists()


def test_messages_exist_in_both_languages() -> None:
    for table in (design_text.ISSUES, design_text.DECISIONS):
        for chinese, english in table.values():
            assert not re.search(r"[\u3400-\u9fff]", english)
            assert set(re.findall(r"{\w+}", chinese)) == set(re.findall(r"{\w+}", english))
    report = design_output.report(parsed(), design.check(parsed()), "en")
    assert not re.search(r"[\u3400-\u9fff]", report)
