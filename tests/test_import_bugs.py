"""Import, codebook, and naming errors found by imitating common export layouts."""

from __future__ import annotations

import io
import json

import pandas as pd
import pytest

from survey_data_review import checks, inspection, quality, verification
from survey_data_review.codebook import parse_codebook
from survey_data_review.files import csv_export
from survey_data_review.package import package_files
from survey_data_review.reading import ImportOptions, Survey, read_survey
from survey_data_review.review import Review, ReviewOptions, run_review

QUALTRICS = (
    "RecordedDate,IPAddress,LocationLatitude,Duration (in seconds),ResponseId,Q1,Q2\n"
    'Recorded Date,IP Address,Location Latitude,Duration (in seconds),Response ID,"I trust this shop",I will return\n'
    + ",".join('"{""ImportId"":""%s""}"' % name for name in ("a", "b", "c", "d", "e", "QID1", "QID2"))
    + "\n2026-12-01 10:00:00,1.2.3.4,37.51,120,R_1,4,5\n2026-12-01 11:00:00,1.2.3.5,35.12,99,R_2,3,4\n"
    "2026-12-01 12:00:00,1.2.3.6,36.10,80,R_3,3,2\n"
)


def read(raw, name: str = "answers.csv", **options) -> Survey:
    raw = raw.encode() if isinstance(raw, str) else raw
    return read_survey(name, raw, ImportOptions(**options))


def workbook(frame: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    frame.to_excel(output, index=False)
    return output.getvalue()


def package(raw, book: str, name: str = "answers.csv") -> tuple[Review, list[dict]]:
    survey = read(raw, name)
    codebook = parse_codebook(book.encode(), list(survey.frame.columns))
    review = run_review(
        survey, ReviewOptions(items=list(codebook["variable"])), codebook
    )
    result = verification.verify(package_files(review), survey.frame)
    return review, [check for check in result["checks"] if not check["passed"]]


def repeated(columns: dict[str, list], rows: int = 30) -> str:
    frame = pd.DataFrame({name: [values[i % len(values)] for i in range(rows)] for name, values in columns.items()})
    return frame.to_csv(index=False)


def roles(raw: str) -> dict[str, str]:
    return {column["name"]: column["suggested_role"] for column in inspection.describe_columns(read(raw))}


@pytest.mark.parametrize(
    ("header", "names"),
    [
        ("id, Q1 ,Q2", ["Q1", "Q2"]),
        ("id,- 만족도,@score", ["- 만족도", "@score"]),
        ("id,=sum,+x", ["=sum", "+x"]),
    ],
)
def test_the_draft_codebook_is_accepted_for_any_column_name(header: str, names: list[str]) -> None:
    survey = read(f"{header}\n1,3,4\n2,4,5\n")
    draft = csv_export(inspection.draft_codebook(inspection.describe_columns(survey)))
    assert set(names) <= set(parse_codebook(draft, list(survey.frame.columns))["variable"])


@pytest.mark.parametrize("answers", [[1, 2, 3, 4, 5], ["그렇다", "매우 그렇다", "아니다"]])
def test_a_keyword_inside_a_question_does_not_hide_the_question(answers: list) -> None:
    questions = [
        "전화 상담이 친절하다", "브랜드 이름을 기억한다", "Spending time with friends is nice",
        "I check my email often", "我每天使用手機", "소요시간이 적절하다고 생각한다",
        "As a respondent I felt safe", "Weekend time is short", "상품 번호를 확인한다",
    ]
    assert set(roles(repeated({name: answers for name in questions})).values()) == {"item"}


def test_personal_columns_are_still_recognized_when_values_repeat() -> None:
    labels = {
        "이름": "name", "姓名": "name", "Name": "name", "Email": "contact", "전화번호": "contact",
        "使用者名稱": "contact", "IP": "contact", "참여자 번호": "id", "학번": "id",
    }
    assert roles(repeated({name: ["김민수", "이영희"] for name in labels})) == labels
    long_label = "경품 발송을 위해 이름을 적어 주세요"
    assert roles(repeated({long_label: [f"김민{i}" for i in range(30)]})) == {long_label: "name"}


def test_korean_date_columns_are_not_taken_for_phone_numbers() -> None:
    found = roles(repeated({name: ["2026-12-01 10:00"] for name in ("참여일시", "응답 일시", "제출일시", "기록")}))
    assert set(found.values()) == {"timestamp"}


@pytest.mark.parametrize(
    "text",
    [
        "2026/12/23 3:58:00 오후 GMT+9", "2026/12/23 下午 3:58:00 [GMT+8]",
        "2026/12/23 3:58:00 下午 GMT+8", "2026/12/23 3:58:00 PM GMT+9", "2026. 12. 23. 오후 3:58:00",
    ],
)
def test_google_forms_times_are_read(text: str) -> None:
    moment = checks.timestamps(pd.Series([text])).iloc[0]
    assert (moment.hour, moment.minute, moment.day) == (15, 58, 23)


def test_json_lists_become_multiple_choice_answers() -> None:
    survey = read(json.dumps([{"q": ["A", "B"], "n": 1}, {"q": ["B"], "n": 2}, {"q": [], "n": 3}]), "a.json")
    assert survey.frame["q"].isna().tolist() == [False, False, True]
    assert survey.frame["q"].iloc[0] == "A;B"
    inspection.describe_columns(survey)


@pytest.mark.parametrize(("kind", "header_rows"), [("csv", 1), ("xlsx", 1), ("csv", 2)])
def test_qualtrics_question_text_is_not_a_respondent(kind: str, header_rows: int) -> None:
    raw: str | bytes = QUALTRICS
    if kind == "xlsx":
        raw = workbook(pd.read_csv(io.StringIO(QUALTRICS)))
    survey = read(raw, f"q.{kind}", header_rows=header_rows)
    assert len(survey.frame) == 3
    assert survey.frame["Q1"].tolist() == [4, 3, 3]
    assert survey.row_numbers[0] == 4
    columns = inspection.describe_columns(survey)
    draft = inspection.draft_codebook(columns).set_index("variable")
    assert draft.loc["Q1", "question_text"] == "I trust this shop"
    found = {column["name"]: column["suggested_role"] for column in columns}
    assert found["IPAddress"] == found["LocationLatitude"] == "contact"


def test_excel_whole_numbers_with_gaps_stay_whole() -> None:
    survey = read(workbook(pd.DataFrame({"q": [1, None, 3], "x": [1.5, None, 3]})), "a.xlsx")
    assert csv_export(survey.frame).decode("utf-8-sig").split() == ["q,x", "1,1.5", ",", "3,3.0"]


def test_a_missing_code_is_not_swept_into_the_other_category() -> None:
    book = "variable,question_type,missing_codes,value_codes\nq,single_select,99,a=1|b=2|*=9\n"
    review, failed = package("q,z\n1,1\n2,1\n99,1\n,1\n5.5,1\n", book)
    assert not failed
    values = review.answers.prepared["q"]
    assert values.isna().tolist() == [False, False, True, True, False]
    assert values.iloc[4] == 9


def test_scales_with_different_answer_codes_are_not_averaged() -> None:
    head = "variable,question_type,scale_name,value_codes\n"
    different, _ = package("a,b\nx,p\ny,q\nx,q\n", head + "a,numeric,S,x=1|y=5\nb,numeric,S,p=1|q=7\n")
    same, _ = package("a,b\nx,p\ny,q\nx,q\n", head + "a,numeric,S,x=1|y=5\nb,numeric,S,p=1|q=5\n")
    assert not different.scales.scores
    assert same.scales.scores


def test_true_and_false_pass_the_verification() -> None:
    for answers in ([True, False], [True, False, None]):
        raw = json.dumps([{"q": answer} for answer in answers])
        for kind in ("numeric", "single_select"):
            assert package(raw, f"variable,question_type\nq,{kind}\n", "a.json")[1] == []


def test_a_codebook_saved_by_korean_or_taiwanese_excel_is_read() -> None:
    for name, encoding in (("만족도", "cp949"), ("滿意度", "cp950")):
        raw = f"variable,question_type,scale_name\n{name},numeric,{name}\n".encode(encoding)
        assert parse_codebook(raw, [name]).loc[0, "scale_name"] == name
    # Nothing shows which encoding is right, so guessing would risk garbled labels.
    with pytest.raises(ValueError, match="UTF-8"):
        parse_codebook("variable,question_type,scale_name\nQ1,numeric,서비스\n".encode("cp949"), ["Q1"])


def test_question_wording_that_also_is_an_answer_does_not_block_the_package() -> None:
    raw = "q,r\n이것은 하나뿐인 긴 답변입니다,1\nb,2\n"
    book = "variable,question_text,question_type\nq,이것은 하나뿐인 긴 답변입니다,text\nr,,numeric\n"
    assert package(raw, book)[1] == []


def test_similar_comments_are_found_in_a_large_file() -> None:
    texts = [f"{'서비스가 만족스러웠고 직원이 친절했습니다 '}{i}" for i in range(20)]
    other = [f"{chr(0xAC00 + i * 7)}{chr(0xB000 + i * 11)}{chr(0xC000 + i * 5)} " * 6 for i in range(40)]
    grams = [{text[i:i + 3] for i in range(len(text) - 2)} for text in texts + other]
    assert set(quality._alike(grams)) == set(range(20))


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("氏名", "name"), ("メールアドレス", "contact"), ("Vorname", "name"), ("Telefonnummer", "contact"), ("Nombre completo", "name"),
        ("Correo electrónico", "contact"), ("Prénom", "name"), ("Nome", "name"), ("الاسم", "name"), ("رقم الهاتف", "contact"),
        ("Zeitstempel", "timestamp"), ("Marca temporal", "timestamp"), ("Horodateur", "timestamp"), ("Carimbo de data/hora", "timestamp"),
        ("回答時間", "duration"), ("Bearbeitungszeit (s)", "duration"), ("Nominierung", "item"), ("Der Name ist mir bekannt", "item"),
    ],
)
def test_personal_columns_are_recognized_in_every_interface_language(name: str, role: str) -> None:
    given = {"timestamp": "2026-12-01 10:00", "duration": "120"}.get(role, "ja")
    assert roles(f"{name},q\n" + "\n".join(f"{given},{n % 5 + 1}" for n in range(20)) + "\n")[name] == role
