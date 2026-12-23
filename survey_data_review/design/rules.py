"""Check the content of a questionnaire draft: errors, warnings, and hints.

The wording checks are patterns for Korean, Chinese, and English. They miss things and
raise false alarms, so they never replace reading each question.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable

from ..answers import number_from
from ..i18n import pick
from .draft import construct_of, minutes, questions_of
from .text import CONSENT_REQUIRED, DECISIONS, ISSUES

LONG_MINUTES = 15
PLACEHOLDER = re.compile(
    r"TODO|TBD|XXX+|○○+|OOO+|_{3,}|待填|待補|待补|미정|\[[^\]]*(?:填|補|补|입력|기입|이름|insert|your|name|date)[^\]]*\]",
    re.IGNORECASE,
)
NEGATION_ZH = r"不(?!同|僅|仅|只|但|斷|断|論|论|管|少|錯|错|久|滿|满)|沒有|没有|無法|无法|並非|并非|未曾|從未|从未"
PATTERNS = {
    "ko": {
        "two_questions": r"및|그리고|또는|혹은|[가-힣]거나\s|[가-힣]며\s|(?:와|과)\s(?:[가-힣]+의\s)?[가-힣]+(?:이|가|은|는)\s|(?:와|과)\s(?:[가-힣]+의\s)?[가-힣]+(?:에|을|를)\s(?:모두\s|대해\s|매우\s)?(?:만족|동의|신뢰|선호|좋아)",
        "leading": r"당연히|누구나|모두가|않습니까|않나요|아닙니까|아시다시피",
        "negation": r"않|못하|못한|없[다는었을습]|(?:^|\s)안\s|아니다|아닙",
        "absolute": r"항상|언제나|절대|모든|전부|결코",
        "vague_time": r"최근|요즘|평소|자주|가끔|종종",
        "period": r"\d+\s*(?:개월|주|일|년|달)|지난\s",
        "agree": r"동의|그렇다",
    },
    "zh": {
        "two_questions": r"以及|並且|并且|而且|或者|或是|、|(?<![我參参普涉提以溫温給给您你])(?:和|與|与|及|或)(?![諧谐平否人])",
        "leading": r"難道|难道|眾所周知|众所周知|大家都|顯然|显然|理所當然|理所当然|不覺得|不觉得|不認為|不认为|應該會|应该会",
        "negation": NEGATION_ZH,
        "absolute": r"總是|总是|從不|从不|從來|从来|所有|完全|絕對|绝对|一定",
        "vague_time": r"最近|近來|近来|平時|平时|經常|经常|常常|偶爾|偶尔",
        "period": r"[\d一二兩两三四五六七八九十半]+\s*(?:個月|个月|週|周|天|日|年)|過去|过去",
        "agree": r"同意|符合",
    },
    "en": {
        "two_questions": r"\b(?:and|or|as well as)\b",
        "leading": r"\bdon'?t you\b|\bwouldn'?t you\b|\bobviously\b|\bof course\b|\beveryone knows\b|\bas you know\b|\bsurely\b",
        "negation": r"\bnot\b|n't\b|\bnever\b|\bunable\b|\bwithout\b",
        "absolute": r"\balways\b|\bnever\b|\ball\b|\bevery\b|\bcompletely\b",
        "vague_time": r"\brecently\b|\blately\b|\busually\b|\boften\b|\bregularly\b|\bsometimes\b",
        "period": r"\b(?:\d+|past|last)\s+(?:day|week|month|year)",
        "agree": r"\bagree\b",
    },
}
LONG_TEXT = {"ko": 70, "zh": 50, "en": 160}
SENSITIVE = re.compile(
    r"소득|월급|연봉|종교|정치|정당|질병|질환|병력|우울|자살|성적\s?지향|범죄|노동조합|장애"
    r"|收入|薪資|薪资|宗教|政治|政黨|政党|疾病|病史|憂鬱|忧郁|抑鬱|抑郁|自殺|自杀|性傾向|性倾向|性取向|犯罪|殘疾|残疾|身心障礙"
    r"|\bincome\b|\bsalary\b|religio|politic|\bdisease|\billness|depress|suicid|sexual|\bcrime|disabilit",
    re.IGNORECASE,
)
IDENTIFIER = re.compile(
    r"성명|이름|전화|휴대폰|연락처|이메일|주민등록|주소|생년월일|학번"
    r"|姓名|電話|电话|手機|手机|郵箱|邮箱|電子郵件|电子邮件|身分證|身份证|地址|出生日期|學號|学号"
    r"|\b(?:your|full) name\b|phone|e-?mail|\baddress\b|date of birth|student id|national id",
    re.IGNORECASE,
)
BACKGROUND = re.compile(
    r"성별|연령|나이|학력|직업|학년|性別|性别|年齡|年龄|學歷|学历|職業|职业|年級|年级|\bgender\b|\bage\b|education|occupation",
    re.IGNORECASE,
)
OPT_OUT = re.compile(
    r"응답하지\s?않|응답을?\s?원하지|답하고\s?싶지|무응답|不願|不愿|不想回答|不方便|拒答|prefer not|rather not|decline",
    re.IGNORECASE,
)
NONE_OF = re.compile(r"없음|없다|해당\s?없|以上皆非|都沒有|都没有|以上都不|無$|无$|\bnone\b", re.IGNORECASE)
# Words after the lower end of a range, and those that leave the end itself out
BEYOND = r"초과|超過|超过|more than|\bover\b|above"
FROM = rf"이상|以上|or more|or older|{BEYOND}"
COMMON_SHORT = {"TV", "PC", "AI", "IT", "OK", "SNS", "USB", "ID", "CEO", "DVD"}
# severity, code, place in the draft, and the values that the message needs
Add = Callable[..., None]


def language_family(language: str) -> str:
    return "zh" if language.startswith("zh") else language


def _interval(label: str) -> tuple[float, float] | None:
    text = label.replace(",", "")
    exclusive = re.search(r"미만|未滿|未满|不到|less than|under|below", text, re.IGNORECASE)
    pair = re.search(r"(\d+(?:\.\d+)?)[^\d]{0,6}?(?:-|~|～|–|—|至|到|에서|\bto\b)[^\d]{0,4}(\d+(?:\.\d+)?)", text)
    # Or in words: "100만원 이상 200만원 미만", "20 or more but less than 30".
    pair = pair or re.fullmatch(rf"\D*(\d+(?:\.\d+)?)(?=\D*(?:{FROM}))\D*(\d+(?:\.\d+)?)\D*", text, re.IGNORECASE)
    if pair:
        low, high = float(pair[1]), float(pair[2])
        beyond = re.search(BEYOND, text[:pair.start(2)], re.IGNORECASE)
        return (low + 1 if beyond else low, high - 1 if exclusive else high) if low < high else None
    single = re.search(r"\d+(?:\.\d+)?", text)
    if not single:
        return None
    value = float(single[0])
    if exclusive:
        return -math.inf, value - 1
    if re.search(r"이하|以下|or less|or younger|or fewer|up to", text, re.IGNORECASE):
        return -math.inf, value
    if re.search(BEYOND, text, re.IGNORECASE):
        return value + 1, math.inf
    if re.search(r"이상|以上|or more|or older|\+", text, re.IGNORECASE):
        return value, math.inf
    return None


def _range_issues(options: list[dict]) -> list[tuple[str, str]]:
    ranges = [
        (interval, option["label"])
        for option in options
        if (interval := _interval(option["label"])) is not None
    ]
    ranges.sort(key=lambda item: item[0])
    found = []
    for (first, left), (second, right) in zip(ranges, ranges[1:]):
        if second[0] <= first[1]:
            found.append(("options_overlap", f"{left} / {right}"))
        elif second[0] > first[1] + 1:
            found.append(("options_gap", f"{left} / {right}"))
    return found


def check(spec: dict) -> list[dict[str, object]]:
    """Content errors, warnings, and hints, in questionnaire order."""
    issues: list[dict[str, object]] = []

    def add(severity: str, code: str, where: str = "", **values: object) -> None:
        issues.append({"severity": severity, "code": code, "where": where, "values": values})

    patterns = PATTERNS[language_family(spec["language"])]
    _check_study(spec, add)
    _check_placeholders(spec, add)
    first_text: dict[str, str] = {}
    for question in questions_of(spec):
        plain = re.sub(r"\s+", " ", question["text"]).casefold()
        if plain in first_text:
            add("warning", "duplicate_text", question["code"], value=first_text[plain])
        first_text.setdefault(plain, question["code"])
        _check_source(question, add)
        if question["attention_answer"] is None:
            _check_wording(question, patterns, LONG_TEXT[language_family(spec["language"])], add)
            _check_privacy(question, add)
            _check_options(question, add)
    _check_scales(spec, patterns, add)
    _check_model(spec, add)
    _check_flow(spec, add)
    _check_sources_together(spec, add)
    order = {"error": 0, "warning": 1, "hint": 2}
    return sorted(issues, key=lambda issue: order[issue["severity"]])


def _check_study(spec: dict, add: Add) -> None:
    study, consent = spec["study"], spec["consent"]
    for name in CONSENT_REQUIRED:
        if not consent[name]:
            add("error", "consent_missing", f"consent.{name}", value=name)
    if not consent["participation"]:
        add("hint", "no_time", "consent.participation")
    if study["minors"]:
        add("warning", "minors", "study.minors")
    if study["ethics"] in {"pending", "unknown"}:
        add("warning", "ethics_open", "study.ethics")


def _check_placeholders(spec: dict, add: Add) -> None:
    texts = [("title", spec["title"]), ("closing", spec["closing"])]
    texts += [(f"consent.{name}", text) for name, text in spec["consent"].items()]
    for section in spec["sections"]:
        texts += [(section["title"], section["title"]), (section["title"], section["instructions"])]
    for question in questions_of(spec):
        texts.append((question["code"], question["text"]))
        texts += [(question["code"], option["label"]) for option in question["options"]]
    found = {(where, match[0]): None for where, text in texts if (match := PLACEHOLDER.search(text))}
    for where, mark in found:
        add("error", "placeholder", where, value=mark)


def _check_source(question: dict, add: Add) -> None:
    source = question["source"]
    if source is None:
        if question["type"] == "scale" and question["attention_answer"] is None:
            add("error", "source_missing", question["code"])
    elif source["match"] != "self_made" and not (
        source["source_scale"] and source["citation"] and source["source_url"].startswith(("https://", "http://"))
    ):
        add("error", "source_incomplete", question["code"])


def _check_wording(question: dict, patterns: dict[str, str], longest: int, add: Add) -> None:
    code, text, kind = question["code"], question["text"], question["type"]

    def found(name: str) -> re.Match[str] | None:
        return re.search(patterns[name], text, re.IGNORECASE)

    negations = re.findall(patterns["negation"], text, re.IGNORECASE)
    if len(negations) >= 2:
        add("warning", "double_negative", code)
    elif negations and kind == "scale" and not question["reverse"]:
        add("hint", "negative_item", code)
    if match := found("leading"):
        add("warning", "leading", code, value=match[0].strip())
    if kind in {"scale", "single"} and (match := found("two_questions")):
        add("hint", "two_questions", code, value=match[0].strip())
    if kind == "scale" and (match := found("absolute")):
        add("hint", "absolute", code, value=match[0].strip())
    if (match := found("vague_time")) and not found("period"):
        add("hint", "vague_time", code, value=match[0].strip())
    if len(text) > longest:
        add("hint", "long_question", code)
    short = [word for word in re.findall(r"(?<![A-Za-z])[A-Z]{2,6}(?![A-Za-z])", text) if word not in COMMON_SHORT]
    if short:
        add("hint", "abbreviation", code, value=", ".join(dict.fromkeys(short)))


def is_private(question: dict) -> bool:
    return question["sensitive"] or bool(question["type"] != "scale" and SENSITIVE.search(question["text"]))


def _check_privacy(question: dict, add: Add) -> None:
    if question["type"] in {"text", "number", "date"} and IDENTIFIER.search(question["text"]):
        add("warning", "identifier", question["code"])
    can_refuse = not question["required"] or any(OPT_OUT.search(option["label"]) for option in question["options"])
    if is_private(question) and not can_refuse:
        add("warning", "sensitive", question["code"])


def _check_options(question: dict, add: Add) -> None:
    labels = [option["label"] for option in question["options"]]
    if question["type"] in {"single", "multi"}:
        for kind, value in _range_issues(question["options"]):
            add("warning", kind, question["code"], value=value)
    codes = {option["code"] for option in question["options"]}
    for option in question["options"]:
        # Such as code 2 for the wording "1", while 1 stands for "0".
        if (number := number_from(option["label"])) is not None and number != option["code"] and number in codes:
            add("error", "number_codes", question["code"], value=option["label"])
            break
    if question["type"] == "multi":
        if not any(map(NONE_OF.search, labels)):
            add("hint", "multi_none", question["code"])
        if any("," in label for label in labels):
            add("warning", "multi_comma", question["code"])


def _check_scales(spec: dict, patterns: dict[str, str], add: Add) -> None:
    used = {question["scale"] for question in questions_of(spec) if question["type"] == "scale"}
    for name, options in spec["scales"].items():
        if name not in used:
            continue
        where, points = f"scales.{name}", len(options)
        codes = [option["code"] for option in options]
        if codes != list(range(codes[0], codes[0] + points)):
            add("warning", "scale_codes", where)
        if points <= 3:
            add("warning", "few_points", where, value=points)
        elif points > 7:
            add("hint", "many_points", where, value=points)
        if points > 3 and points % 2 == 0:
            add("hint", "no_midpoint", where)
        if any(re.search(patterns["agree"], option["label"], re.IGNORECASE) for option in options):
            add("hint", "agree_format", where)


def _check_sources_together(spec: dict, add: Add) -> None:
    sourced = [question for question in questions_of(spec) if question["source"]]
    for severity, code, where, questions in (
        ("warning", "permission", "source", [
            q for q in sourced if q["source"]["match"] != "self_made" and q["source"]["permission"] == "unknown"
        ]),
        ("hint", "adapted", "source", [q for q in sourced if q["source"]["match"] in {"adapted", "translated"}]),
        ("hint", "self_made", "source", [
            q for q in sourced
            if q["source"]["match"] == "self_made" and q["type"] == "scale" and q["attention_answer"] is None
        ]),
        ("hint", "form_logic", "show_if", [q for q in questions_of(spec) if q["show_if"]]),
    ):
        if questions:
            add(severity, code, where, value=", ".join(question["code"] for question in questions))


def _check_model(spec: dict, add: Add) -> None:
    model, everything = spec["model"], questions_of(spec)
    if model is None:
        add("warning", "no_model", "model")
        return
    by_code = {question["code"]: question for question in everything}
    linked = {name for path in model["paths"] for name in (path["from"], path["to"], path["moderator"])}
    used: set[str] = set()
    for entry in model["constructs"]:
        used |= set(entry["items"])
        rated = [by_code[item] for item in entry["items"] if by_code[item]["type"] == "scale"]
        if len({question["scale"] for question in rated}) > 1:
            add("warning", "mixed_scales", "model", value=entry["name"])
        if 0 < len(rated) < 3:
            add("warning" if len(rated) == 2 else "hint", "few_items", "model", value=entry["name"], count=len(rated))
        if model["paths"] and entry["name"] not in linked and entry["role"] not in {"control", "group", "time"}:
            add("hint", "unlinked_construct", "model", value=entry["name"])
        for section in spec["sections"]:
            if len(entry["name"]) >= 2 and entry["name"].casefold() in section["title"].casefold():
                add("hint", "title_reveals", section["title"], value=entry["name"])
    unused = [
        question["code"] for question in everything
        if question["code"] not in used and question["attention_answer"] is None
        and not BACKGROUND.search(question["text"])
    ]
    if unused:
        add("hint", "unused_questions", "model", value=", ".join(unused))
    scored = construct_of(spec)
    for question in everything:
        if question["reverse"] and question["code"] not in scored:
            add("warning", "reverse_alone", question["code"])
    if any(
        all(by_code[item]["type"] == "scale" for entry in model["constructs"]
            if entry["name"] in {path["from"], path["to"]} for item in entry["items"])
        for path in model["paths"]
    ):
        add("hint", "same_source", "model")


def _check_flow(spec: dict, add: Add) -> None:
    everything = questions_of(spec)
    rated = [q for q in everything if q["type"] == "scale" and q["attention_answer"] is None]
    screening = {q["show_if"]["question"] for q in everything if q["show_if"]}
    if len(spec["sections"]) > 1:
        first = spec["sections"][0]["questions"]
        early = [
            q for q in first
            if q["code"] not in screening
            and (q["sensitive"] or (q["type"] != "scale" and (BACKGROUND.search(q["text"]) or SENSITIVE.search(q["text"]))))
        ]
        if early:
            add("hint", "background_first", early[0]["code"])
    estimate = minutes(spec)
    if estimate > LONG_MINUTES:
        add("warning", "too_long", "", value=estimate)
    for section in spec["sections"]:
        run, previous, longest = 0, None, 0
        for question in section["questions"]:
            run = run + 1 if question["scale"] and question["scale"] == previous else 1
            previous = question["scale"]
            longest = max(longest, run if question["scale"] else 0)
        if longest > 12:
            add("hint", "long_grid", section["title"], value=longest)
    open_ended = sum(question["type"] == "text" for question in everything)
    if open_ended > 3:
        add("hint", "many_open", "", value=open_ended)
    if len(rated) >= 30 and not any(q["attention_answer"] is not None for q in everything):
        add("hint", "no_attention", "", value=len(rated))


def tell(issues: list[dict[str, object]], lang: str) -> list[dict[str, object]]:
    return [
        {
            "severity": issue["severity"], "code": issue["code"], "where": issue["where"],
            "message": pick(ISSUES[issue["code"]], lang).format(**issue["values"]),
        }
        for issue in issues
    ]


def summary(spec: dict) -> dict[str, object]:
    counts: dict[str, int] = {}
    for question in questions_of(spec):
        counts[question["type"]] = counts.get(question["type"], 0) + 1
    return {
        "title": spec["title"], "language": spec["language"], "sections": len(spec["sections"]),
        "questions": len(questions_of(spec)), "by_type": counts,
        "estimated_minutes": minutes(spec),
    }


def decisions(spec: dict, issues: list[dict[str, object]], lang: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []

    def ask(code: str, value: object) -> None:
        if value:
            found.append({"code": code, "question": pick(DECISIONS[code], lang), "value": value})

    everything = questions_of(spec)
    ask("study", spec["study"])
    if spec["model"] is None:
        ask("no_model", True)
    else:
        ask("research_model", {key: spec["model"][key] for key in ("type", "constructs", "paths")})
    sources: dict[str, list[str]] = {}
    for question in everything:
        if question["source"]:
            source = question["source"]
            label = source["match"] + (f": {source['citation']}" if source["citation"] else "")
            sources.setdefault(label, []).append(question["code"])
    ask("question_sources", sources)
    ask("reverse_items", [q["code"] for q in everything if q["reverse"]])
    private = {issue["where"] for issue in issues if issue["code"] in {"identifier", "sensitive"}}
    private |= {q["code"] for q in everything if is_private(q)}
    ask("personal_data", [q["code"] for q in everything if q["code"] in private])
    ask("consent_text", {name: text for name, text in spec["consent"].items() if text})
    ask("open_warnings", [
        f"{entry['where']}: {entry['message']}" if entry["where"] else entry["message"]
        for entry in tell([i for i in issues if i["severity"] == "warning"], lang)
    ])
    return found
