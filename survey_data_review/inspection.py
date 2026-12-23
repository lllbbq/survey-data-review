"""Describe a source file for a program without passing on individual answers."""

from __future__ import annotations

import re

import pandas as pd

from . import answer_scales, checks, codebook, summaries
from .answers import CONTACT_DETAIL, to_number
from .reading import Survey, is_numeric

ID_NAME = re.compile(
    r"(?:^|[\s_])(?:id|no\.?)$|respondent|participant.?id|編號|编号|序號|序号|學號|学号"
    r"|(?:(?:참여자|참가자|응답자|학생|회원|설문)\s?)?번호|아이디|학번|番号$|teilnehmer.?(?:id|nr|nummer)",
    re.IGNORECASE,
)
NAME_NAME = re.compile(
    r"^(?:(?:full|first|last|your|recipient)\s?(?:first|last)?\s?)?name$|姓名|이름|성명|성함|氏名|お?名前"
    r"|^(?:nombre|nom|nome)(?: (?:completo|complet|y apellidos?|et prénom|e sobrenome))?$|^apellidos?$|^sobrenome$|^prénom$"
    r"|^(?:vor|nach|familien)name$|^الاسم(?: الكامل)?$",
    re.IGNORECASE,
)
CONTACT_NAME = re.compile(
    r"e-?mail|phone|mobile|電話|电话|手機|手机|郵件|邮箱|信箱|이메일|메일|전화|휴대폰|연락처|メール(?:アドレス)?|携帯|住所"
    r"|telefon|teléfono|téléphone|correo electr|courriel|móvil|celular|الهاتف|الجوال|البريد الإلكتروني"
    r"|user.?name|使用者名稱|用户名|latitude|longitude|ip.?address|(?:^|[\s_]|来自|來自)ip$",
    re.IGNORECASE,
)
DURATION_NAME = re.compile(
    r"duration|time.?(?:spent|taken)|所用时间|所用時間|時長|时长|耗時|耗时|소요.?시간|응답.?시간|所要時間|回答時間"
    r"|bearbeitungszeit|ausfülldauer|duración|durée|duração|المدة",
    re.IGNORECASE,
)
TIME_NAME = re.compile(
    r"timestamp|time.?stamp|\b(?:start|end|submit|submitted|submission|created|modified|recorded)[\s_]?(?:date|time)"
    r"|(?:제출|응답|참여|등록|작성|시작|종료|완료|설문).{0,3}(?:일시|일자|날짜|시각)"
    r"|타임스탬프|タイムスタンプ|(?:送信|回答|開始|終了)日時|zeitstempel|marca temporal|horodateur|carimbo de data|طابع زمني"
    r"|時間戳|时间戳|提交.*[时時][间間]|開始時間|开始时间|結束時間|结束时间|시작.?시간|종료.?시간",
    re.IGNORECASE,
)
SEPARATORS = ("┋", ";", "|", ",")
SENTINELS = {-1, -7, -8, -9, -77, -88, -99, -888, -999, 9, 77, 88, 98, 99, 888, 998, 999, 9999}
NO_ANSWER = re.compile(
    r"n/?a|none|null|nil|no answer|no response|not applicable|don'?t know|refused|skip(?:ped)?|[-.*]+"
    r"|무응답|미응답|응답\s?(?:없음|거부)|모름|잘 모르겠음|해당\s?없음|없음"
    r"|無|无|無回答|无回答|未回答|未答|未填|未作答|不適用|不适用|不知道|拒答|跳過|跳过|\(跳过\)|\(空\)|無効|該当なし|わからない",
    re.IGNORECASE,
)
LEFT_OUT = {"id", "timestamp", "duration", "name", "contact"}


def possible_missing_codes(series: pd.Series) -> list[int]:
    """Numbers far outside a rating range that often stand for 'no answer'."""
    if not pd.api.types.is_numeric_dtype(series.dtype):
        return []
    numbers = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    values = set(numbers)
    suspects = {value for value in values if value in SENTINELS}
    regular = values - suspects
    if not suspects or not regular or min(regular) < 0 or max(regular) > 11:
        return []
    return sorted(
        int(value) for value in suspects if value < 0 or value > max(regular) + 2
    )


def split_mixed(answers: pd.Series) -> tuple[pd.Series, dict[str, int], int] | None:
    """Separate a mostly numeric text item into numbers and the text among them.

    Only text that repeats or plainly means "no answer" is returned; the rest is counted.
    """
    numbers = to_number(answers)
    share = numbers.notna().mean() if len(answers) else 0
    text = answers.astype("string").str.strip()
    if share < 0.5 or text.str.match(r"^[+-]?(?:0\d|\d{16})").any():
        return None
    counts = text[numbers.isna()].value_counts()
    shown = {
        str(value): int(count)
        for value, count in counts.items()
        if NO_ANSWER.fullmatch(value)
        or (count > 1 and len(value) <= 20 and not CONTACT_DETAIL.search(value))
    }
    return numbers.dropna(), shown, int(counts.sum()) - sum(shown.values())


def _separator(answers: pd.Series) -> str | None:
    """Find a separator only when the pieces repeat like options do."""
    text = answers.astype("string")
    if text.empty:
        return None
    for mark in SEPARATORS:
        if text.str.contains(mark, regex=False).mean() < 0.2:
            continue
        pieces = text.str.split(mark, regex=False).explode().str.strip()
        pieces = pieces[pieces.ne("")]
        if pieces.nunique() <= 20 and len(pieces) >= 2 * pieces.nunique():
            return mark
    return None


def _fits_role(role: str, label: float, series: pd.Series, answers: pd.Series) -> bool:
    """A keyword is only a hint: "the phone line is friendly" is a rating item, not a phone number.

    ``label`` is the share of the column name that the keyword covers. "이름" is a label;
    a whole sentence that mentions a name is probably a question.
    """
    if answers.empty or label >= 0.5:
        return True
    numbers = to_number(answers)
    numeric = numbers.notna().mean() >= 0.8
    few = answers.nunique() <= 11 and len(answers) >= 2 * answers.nunique()
    if numeric and few and numbers.dropna().between(0, 11).all():
        return False
    text = answers.astype("string")
    if role == "timestamp":
        return pd.api.types.is_datetime64_any_dtype(series.dtype) or bool(
            checks.timestamps(text).notna().mean() >= 0.5
        )
    if role == "duration":
        return bool(checks.parse_durations(text).notna().mean() >= 0.5)
    if role in {"name", "contact"}:
        # When in doubt this is personal data: only answers from a short closed list are not.
        return not few or bool(text.str.contains(CONTACT_DETAIL).mean() >= 0.5)
    return bool(answers.nunique() > 0.5 * len(answers))


def _role(name: str, series: pd.Series, answers: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return "timestamp"
    for role, pattern in (
        ("contact", CONTACT_NAME), ("name", NAME_NAME), ("timestamp", TIME_NAME),
        ("duration", DURATION_NAME), ("id", ID_NAME),
    ):
        found = pattern.search(name)
        if found and _fits_role(role, len(found[0]) / len(name.strip()), series, answers):
            return role
    text = answers.astype("string")
    if not pd.api.types.is_numeric_dtype(series.dtype) and len(text):
        if text.str.contains(r"\d{4}\D\d").mean() >= 0.8 and checks.timestamps(text).notna().mean() >= 0.8:
            return "timestamp"
        if text.str.contains(CONTACT_DETAIL).mean() >= 0.5:
            return "contact"
        if len(text) >= 5 and answers.is_unique and text.str.fullmatch(r"[A-Za-z]{0,4}[-_]?\d+").all():
            return "id"
    return "item"


def describe_columns(survey: Survey) -> list[dict[str, object]]:
    """What each column seems to hold. Text that only one person wrote is never included."""
    described, wording = [], {}
    for column in survey.frame.columns:
        name, series = str(column), survey.frame[column]
        answers = series.dropna()
        role = _role(name, series, answers)
        entry: dict[str, object] = {
            "name": name,
            "label": survey.labels.get(name),
            "stored_as": "number" if is_numeric(series) else "text",
            "answered": len(answers),
            "missing": len(series) - len(answers),
            "distinct": int(answers.nunique()),
            "suggested_role": role,
        }
        if role != "item":
            entry["suggested_question_type"] = _kind(role, series, answers)
        elif is_numeric(series):
            entry |= _numbers(series, survey.value_labels.get(name, {}))
        elif mixed := split_mixed(answers):
            entry |= _numbers_and_text(*mixed, survey.value_labels.get(name, {}))
        else:
            entry |= _words(role, series, answers)
            if len(answers) and "suggested_multi_select_separator" not in entry:
                wording[name] = answers
        described.append(entry)
    suggestions = answer_scales.suggest(wording)
    for entry in described:
        if entry["name"] in suggestions:
            entry["suggested_question_type"] = "single_select"
            # Offered for the researcher to confirm; the draft codebook leaves it blank.
            entry["possible_value_codes"] = suggestions[entry["name"]]
    return described


def _kind(role: str, series: pd.Series, answers: pd.Series) -> str:
    if is_numeric(series):
        return "numeric"
    if role == "timestamp" or pd.api.types.is_datetime64_any_dtype(series.dtype):
        return "date"
    return "text" if answers.empty or summaries.is_open_text(answers) else "single_select"


def _categories(counts: summaries.Counts) -> list[dict[str, object]]:
    return [{"answer": answer, "count": count} for answer, count in counts]


def _numbers(series: pd.Series, labels: dict[object, str]) -> dict[str, object]:
    row, counts = summaries.describe_item(series, None, labels)
    entry: dict[str, object] = {"suggested_question_type": "numeric", "categories": _categories(counts)}
    # Large numbers may be phone or ID numbers.
    if not series.dropna().abs().ge(1e7).any():
        entry["range"] = {"minimum": row[-2], "maximum": row[-1]}
    if codes := possible_missing_codes(series):
        entry["possible_missing_codes"] = codes
    return entry


def _numbers_and_text(
    numbers: pd.Series, texts: dict[str, int], hidden: int, labels: dict[object, str]
) -> dict[str, object]:
    entry = _numbers(numbers, labels)
    entry["text_among_numbers"] = {"answers": _categories(list(texts.items())), "hidden_answers": hidden}
    codes = entry.pop("possible_missing_codes", []) + [text for text in texts if NO_ANSWER.fullmatch(text)]
    return {**entry, "possible_missing_codes": codes} if codes else entry


def _words(role: str, series: pd.Series, answers: pd.Series) -> dict[str, object]:
    separator = _separator(answers)
    if not separator:
        return {
            "suggested_question_type": _kind(role, series, answers), "categories": _categories(summaries.text_counts(answers)),
        }
    spec = {"question_type": "multi_select", "multi_select_separator": separator, "allowed_values": ""}
    return {
        "suggested_question_type": "multi_select", "suggested_multi_select_separator": separator,
        "categories": _categories(summaries.text_counts(answers, spec)),
    }


def short_names(names: list[str]) -> dict[str, str]:
    """Readable variable names for analysis software, where a column clearly has one."""
    found: dict[str, str] = {}
    for name in names:
        match = re.match(r"([A-Za-z][A-Za-z_]*\d[A-Za-z0-9_]*)\s*[.:)]\s", name)
        candidate = match[1] if match else name.strip()
        if codebook.usable_name(candidate):
            found[name] = candidate
    repeated = [name.casefold() for name in found.values()]
    return {name: short for name, short in found.items() if repeated.count(short.casefold()) == 1}


def draft_codebook(columns: list[dict[str, object]]) -> pd.DataFrame:
    """Fill in what the file shows. Scales, reverse items, scores, and missing codes stay blank."""
    short = short_names([str(column["name"]) for column in columns])
    rows = [
        {
            **dict.fromkeys(codebook.COLUMNS, ""),
            "variable": column["name"],
            "question_text": column["label"] or column["name"],
            "question_type": column["suggested_question_type"],
            "multi_select_separator": column.get("suggested_multi_select_separator", ""),
            "short_name": short.get(str(column["name"]), ""),
        }
        for column in columns
        if column["suggested_role"] not in LEFT_OUT
    ]
    return pd.DataFrame(rows, columns=list(codebook.COLUMNS))
