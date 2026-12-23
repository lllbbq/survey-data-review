"""Write a questionnaire by hand. Independent of the data page; both only share the frame."""

from __future__ import annotations

import hashlib
import html
import json
import re

import pandas as pd
import streamlit as st

from survey_data_review import design, models
from survey_data_review.codebook import listed
from survey_data_review.design import link, output
from survey_data_review.files import csv_export, zip_files
from survey_data_review.reading import EXTENSIONS, ImportOptions, list_sheets, read_survey
from web.common import Page, Steps, remember

STEPS = ("研究資訊", "題目", "同意說明", "檢查與下載")
LANGUAGE_NAMES = {"ko": "한국어", "zh-Hant": "繁體中文", "zh-Hans": "简体中文", "en": "English"}
MODES = {"online": "線上", "paper": "紙本", "interview": "訪談"}
ETHICS = {
    "approved": "已通過", "exempt": "已免審", "not_required": "不需要", "pending": "審查中", "unknown": "還不確定",
}
KINDS = {
    "scale": "量尺", "single": "單選", "multi": "多選", "number": "數值", "text": "開放文字", "date": "日期",
}
SOURCES = {"self_made": "自編", "exact": "原文沿用", "adapted": "改編", "translated": "翻譯"}
PERMISSIONS = {"unknown": "還不確定", "obtained": "已取得", "not_needed": "不需要"}
ROLES = {
    "undecided": "角色未定", "independent": "自變數", "dependent": "依變數", "mediator": "中介變數",
    "moderator": "調節變數", "control": "控制變數", "group": "分組變數", "time": "時間點", "factor": "測量構面",
}
CONSENT = {
    "purpose": "研究目的", "participation": "參與內容與所需時間", "voluntary": "自願參與",
    "data_use": "資料使用與保密", "retention": "保存期限與銷毀", "contact": "聯絡方式",
    "risks": "可能的風險與不適", "compensation": "酬謝",
}
AGREEMENT = {
    "ko": ("전혀 그렇지 않다", "그렇지 않다", "보통이다", "그렇다", "매우 그렇다"),
    "zh-Hant": ("非常不同意", "不同意", "普通", "同意", "非常同意"),
    "zh-Hans": ("非常不同意", "不同意", "一般", "同意", "非常同意"),
    "en": ("Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"),
}
WORDS = (
    "code", "section", "text", "scale", "options", "construct", "source_scale", "citation", "source_url", "asked_if", "note",
)
WHOLE = re.compile(r"-?[0-9]+")
SOURCE_FIELDS = ("match", "source_scale", "citation", "source_url", "permission", "note")
FLAGS = ("required", "reverse", "sensitive")
BASIC = ("code", "section", "text", "type", "scale", "options", "construct", "reverse", "required")
MORE = (
    "minimum", "maximum", "sensitive", "asked_if", "attention", "match", "source_scale", "citation", "source_url",
    "permission",
)


def blank_questions(count: int = 3) -> pd.DataFrame:
    rows = [
        {
            **dict.fromkeys(WORDS, ""), "code": f"Q{number}", "section": "1", "type": "scale", "scale": "A",
            "required": True, "reverse": False, "sensitive": False, "minimum": None, "maximum": None,
            "attention": None, "match": "self_made", "permission": "not_needed",
        }
        for number in range(1, count + 1)
    ]
    return tidy(pd.DataFrame(rows))


def tidy(table: pd.DataFrame) -> pd.DataFrame:
    """Give every column one type, also in rows that were just added."""
    table = table.reindex(columns=[*BASIC, *MORE, "note"]).reset_index(drop=True)
    for name in WORDS:
        table[name] = table[name].map(lambda value: "" if pd.isna(value) else str(value).strip()).astype(object)
    for name in FLAGS:
        table[name] = table[name].map(lambda value: bool(value) if not pd.isna(value) else name == "required").astype(bool)
    for name in ("minimum", "maximum", "attention"):
        table[name] = pd.to_numeric(table[name], errors="coerce").astype(float)
    for name, usual in (("type", "scale"), ("match", "self_made"), ("permission", "unknown")):
        table[name] = table[name].map(lambda value: usual if pd.isna(value) or not value else value).astype(object)
    return table


def scales_text(language: str) -> str:
    return " | ".join(f"{number}={word}" for number, word in enumerate(AGREEMENT[language], start=1))


def blank_scales(language: str) -> pd.DataFrame:
    return pd.DataFrame([{"name": "A", "options": scales_text(language)}])


def commit() -> None:
    """Make the edits so far the content of fresh tables."""
    state = st.session_state
    if "design-now" in state:
        state["design-questions"], state["design-scales"] = state["design-now"]
        state["design-version"] = state.get("design-version", 0) + 1


def whole(value: float) -> float | int | None:
    if value is None or pd.isna(value):
        return None
    return int(value) if float(value).is_integer() else float(value)


def coded(text: str) -> list[dict[str, object]]:
    """Options as typed: ``1=yes | 2=no``, or only the words, which are numbered in order."""
    parts, typed = [], []
    for part in listed(text):
        code, mark, label = part.partition("=")
        typed.append(int(code) if mark and WHOLE.fullmatch(code.strip()) else None)
        parts.append(part if typed[-1] is None else label.strip())
    labels = [part.rstrip("＿_").strip() for part in parts]
    codes = [number if code is None else code for number, code in enumerate(typed, start=1)]
    if not any(code is not None for code in typed) and any(map(WHOLE.fullmatch, labels)):
        codes = numbered(labels)
    return [
        {"code": code, "label": label, "open": part.endswith(("_", "＿"))} for code, label, part in zip(codes, labels, parts)
    ]


def numbered(labels: list[str]) -> list[int]:
    """Codes for options such as ``None | 1 | 2 | 3 or more``: a number stands for itself."""
    codes = [int(label) if WHOLE.fullmatch(label) else None for label in labels]
    first = next(place for place, code in enumerate(codes) if code is not None)
    for place, code in enumerate(codes):
        if code is None:
            wanted = codes[place - 1] + 1 if place > first else codes[first] - first + place
            taken = [code for code in codes if code is not None]
            codes[place] = wanted if wanted >= 0 and wanted not in taken else max(taken) + 1
    return codes


def written(options: list[dict[str, object]]) -> str:
    return " | ".join(f"{o['code']}={o['label']}{'_' if o['open'] else ''}" for o in options)


def draft(questions: pd.DataFrame, scales: pd.DataFrame, roles: dict[str, str]) -> dict[str, object]:
    """The same JSON draft that an AI agent writes for ``survey-design``."""
    state = st.session_state
    sections: dict[str, list[dict[str, object]]] = {}
    constructs: dict[str, list[str]] = {}
    current = "1"
    for number, row in enumerate(questions.to_dict("records"), start=1):
        if not row["text"]:
            continue
        code, kind = row["code"] or f"Q{number}", row["type"]
        current = row["section"] or current
        entry: dict[str, object] = {
            "code": code, "text": row["text"], "type": kind, "required": row["required"], "sensitive": row["sensitive"],
        }
        if kind == "scale":
            entry |= {"scale": row["scale"], "reverse": row["reverse"]}
            entry["source"] = {
                name: row[name] for name in SOURCE_FIELDS
            }
            if row["match"] == "self_made":
                entry["source"]["permission"] = "not_needed"
        elif kind in {"single", "multi"}:
            entry["options"] = coded(row["options"])
        elif kind == "number":
            entry |= {"minimum": whole(row["minimum"]), "maximum": whole(row["maximum"])}
        if whole(row["attention"]) is not None:
            entry["attention_answer"] = whole(row["attention"])
        if row["asked_if"]:
            target, _, codes = row["asked_if"].partition("=")
            entry["show_if"] = {
                "question": target.strip(),
                "any_of": [int(part) if WHOLE.fullmatch(part.strip()) else part.strip() for part in codes.split(",")],
            }
        sections.setdefault(current, []).append(entry)
        if row["construct"]:
            constructs.setdefault(row["construct"], []).append(code)
    instructions = state.get("design-instructions", {})
    return {
        "title": state.get("design-title", ""),
        "language": state["design-language"],
        "study": {
            "purpose": state.get("design-purpose", ""), "population": state.get("design-population", ""),
            "mode": state["design-mode"], "minors": state["design-minors"], "ethics": state["design-ethics"],
            "country": state.get("design-country", ""),
        },
        "consent": {name: state.get(f"design-consent-{name}", "") for name in CONSENT},
        "scales": {row["name"]: coded(row["options"]) for row in scales.to_dict("records") if row["name"]},
        "sections": [
            {"title": title, "instructions": instructions.get(title, ""), "questions": asked}
            for title, asked in sections.items()
        ],
        "model": model_of(constructs, roles, state.get("design-model")),
        "closing": state.get("design-closing", ""),
    }


def model_of(
    constructs: dict[str, list[str]], roles: dict[str, str], opened: dict[str, object] | None
) -> dict[str, object] | None:
    """Constructs and roles from the page; paths and wording from the opened draft while they still fit."""
    if not constructs:
        return None
    known = [entry["name"] for entry in opened["constructs"]] if opened else []
    names = [name for name in known if name in constructs] + [name for name in constructs if name not in known]
    entries = [{"name": name, "role": roles.get(name, "undecided"), "items": constructs[name]} for name in names]
    used = {str(entry["role"]) for entry in entries}
    if opened:
        paths = [
            path for path in opened["paths"]
            if {path["from"], path["to"], path["moderator"] or path["from"]} <= set(constructs)
        ]
        whole_model = len(paths) == len(opened["paths"]) and models.NEEDED.get(str(opened["type"]), set()) <= used
        return {**opened, "type": opened["type"] if whole_model else "other", "constructs": entries, "paths": paths}
    return {
        "type": "measurement" if used <= {"factor", "undecided"} else "other", "constructs": entries, "paths": [],
        "confidence": "high", "reasoning": "Entered by the researcher.", "alternatives": [],
    }


def open_draft(spec: dict[str, object]) -> None:
    """Fill the page from a draft, for example one that an AI agent wrote."""
    state = st.session_state
    owner = {
        item: entry["name"] for entry in (spec["model"] or {}).get("constructs", []) for item in entry["items"]
    }
    rows = []
    for section in spec["sections"]:
        for asked in section["questions"]:
            source, condition = asked["source"] or {}, asked["show_if"]
            rows.append(
                {
                    "code": asked["code"], "section": section["title"], "text": asked["text"], "type": asked["type"],
                    "scale": asked["scale"] or "", "options": "" if asked["type"] == "scale" else written(asked["options"]),
                    "construct": owner.get(asked["code"], ""), "minimum": asked["minimum"], "maximum": asked["maximum"],
                    "attention": asked["attention_answer"],
                    "asked_if": f"{condition['question']}={','.join(map(str, condition['any_of']))}" if condition else "",
                    **{name: asked[name] for name in FLAGS},
                    **{name: source.get(name, "") for name in SOURCE_FIELDS},
                }
            )
    questions = tidy(pd.DataFrame(rows))
    scales = pd.DataFrame([{"name": name, "options": written(options)} for name, options in spec["scales"].items()], columns=["name", "options"])
    state["design-now"] = (questions, scales)
    commit()
    state["design-model"] = spec["model"]
    state["design-country"] = spec["study"]["country"]
    state["design-instructions"] = {section["title"]: section["instructions"] for section in spec["sections"]}
    for entry in (spec["model"] or {}).get("constructs", []):
        state[f"design-role-{entry['name']}"] = entry["role"]
    for key, value in (
        ("title", spec["title"]), ("language", spec["language"]), ("purpose", spec["study"]["purpose"]),
        ("population", spec["study"]["population"]), ("mode", spec["study"]["mode"]),
        ("minors", spec["study"]["minors"]), ("ethics", spec["study"]["ethics"]), ("closing", spec["closing"]),
        *((f"consent-{name}", text) for name, text in spec["consent"].items()),
    ):
        state[f"design-{key}"] = value


def take_draft() -> None:
    given = st.session_state["design-upload"]
    st.session_state.pop("design-error", None)
    if given is None:
        return
    try:
        spec, issues = design.parse(given.getvalue())
    except design.DesignError as exc:
        spec, issues = None, [{"severity": "error", "code": "schema", "where": "file", "values": {"expected": str(exc)}}]
    if spec is None:
        st.session_state["design-error"] = issues
    else:
        open_draft(spec)


def new_language() -> None:
    """Offer the usual wording in the questionnaire's language, unless it was edited."""
    state = st.session_state
    questions, scales = state["design-now"]
    usual = {scales_text(language) for language in AGREEMENT}
    scales = scales.assign(
        options=scales["options"].map(lambda text: scales_text(state["design-language"]) if text in usual else text)
    )
    state["design-now"] = (questions, scales)
    commit()


def study_step(page: Page, steps: Steps) -> None:
    t = page.t
    st.title(t("這份問卷要研究什麼"))
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.text_input(t("問卷標題（受訪者會看到）"), key="design-title")
        st.text_area(t("研究目的"), key="design-purpose", height=100)
        st.text_input(t("調查對象"), key="design-population")
        first, second = st.columns(2)
        first.selectbox(
            t("問卷語言"), list(LANGUAGE_NAMES), format_func=LANGUAGE_NAMES.get, key="design-language",
            on_change=new_language,
        )
        second.selectbox(t("施測方式"), list(MODES), format_func=lambda key: t(MODES[key]), key="design-mode")
        first.selectbox(t("倫理審查"), list(ETHICS), format_func=lambda key: t(ETHICS[key]), key="design-ethics")
        st.checkbox(t("調查對象包含未成年人"), key="design-minors")
        steps.button(1)
    with right:
        st.markdown(t("學校、指導教授和倫理審查的規定，優先於這裡的任何建議。"))
        st.file_uploader(
            t("開啟已有的設計檔（questionnaire.json）"), type=["json"], key="design-upload", on_change=take_draft,
        )
        if issues := st.session_state.get("design-error"):
            st.error(t("無法開啟這個設計檔。"))
            st.html(points(page, issues))


def question_columns(page: Page, scales: list[str]) -> dict[str, object]:
    t, c = page.t, st.column_config
    return {
        "code": c.TextColumn(t("代碼"), width="small", help=t("英文字母開頭，例如 TR1。資料欄名會用到它。")),
        "section": c.TextColumn(t("段落"), width=100, help=t("相同名稱的題目排在同一段落。")),
        "text": c.TextColumn(t("題目文字"), width=260),
        "type": c.SelectboxColumn(
            t("題型"), options=list(KINDS), format_func=lambda key: t(KINDS[key]), required=True, width=110,
        ),
        "scale": c.SelectboxColumn(t("量尺"), options=scales, width=115),
        "options": c.TextColumn(t("選項"), width=90, help=t("單選和多選題填寫，用 | 分隔。結尾加 _ 表示可自行填寫。")),
        "construct": c.TextColumn(t("構面"), help=t("測量同一概念的題目填相同名稱。")),
        "reverse": c.CheckboxColumn(t("反向題"), width=90),
        "required": c.CheckboxColumn(t("必答"), width=95, default=True),
        "minimum": c.NumberColumn(t("最小值"), width="small"),
        "maximum": c.NumberColumn(t("最大值"), width="small"),
        "sensitive": c.CheckboxColumn(t("敏感題"), width="small"),
        "asked_if": c.TextColumn(t("只問符合者"), help=t("例如 GENDER=1,2 表示只有選 1 或 2 的人作答。")),
        "attention": c.NumberColumn(t("注意力檢測答案"), width="small", step=1),
        "match": c.SelectboxColumn(t("題目來源"), options=list(SOURCES), format_func=lambda key: t(SOURCES[key])),
        "source_scale": c.TextColumn(t("原量表名稱")),
        "citation": c.TextColumn(t("文獻")),
        "source_url": c.TextColumn(t("來源網址")),
        "permission": c.SelectboxColumn(t("使用許可"), options=list(PERMISSIONS), format_func=lambda key: t(PERMISSIONS[key])),
    }


def questions_step(page: Page, steps: Steps) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    t, state = page.t, st.session_state
    version = state["design-version"]
    st.title(t("寫下每一題"))
    st.markdown(t("一題只問一件事。沿用既有量表時，請在更多欄位填寫出處。"))
    scales = st.data_editor(
        state["design-scales"], key=f"design-table-scales-{version}", num_rows="dynamic", hide_index=True,
        width="stretch", placeholder="",
        column_config={
            "name": st.column_config.TextColumn(t("量尺"), width="small"),
            "options": st.column_config.TextColumn(t("選項，由低到高，用 | 分隔"), width="large"),
        },
    )
    scales = scales.fillna("").astype(str).reset_index(drop=True)
    names = [name for name in scales["name"] if name]
    more = st.toggle(t("顯示更多欄位"), key="design-more", on_change=commit)
    edited = st.data_editor(
        state["design-questions"], key=f"design-table-questions-{version}", num_rows="dynamic", hide_index=True,
        width="stretch", placeholder="", column_order=[*BASIC, *(MORE if more else ())],
        column_config=question_columns(page, names), height=min(35 * (len(state["design-questions"]) + 2) + 3, 635),
    )
    questions = tidy(edited)
    state["design-now"] = (questions, scales)
    roles: dict[str, str] = {}
    constructs = list(dict.fromkeys(name for name in questions["construct"] if name))
    if constructs:
        st.subheader(t("每個構面在研究中的角色"))
        for start in range(0, len(constructs), 4):
            for place, name in zip(st.columns(4), constructs[start:start + 4]):
                roles[name] = place.selectbox(
                    name, list(ROLES), format_func=lambda key: t(ROLES[key]), key=f"design-role-{name}"
                )
    steps.button(2)
    return questions, scales, roles


def consent_step(page: Page, steps: Steps) -> None:
    t = page.t
    st.title(t("受訪者同意前會看到的說明"))
    st.markdown(t("請用問卷的語言填寫，內容要符合實際做法和學校規定。"))
    left, right = st.columns(2, gap="large")
    gap = "" if page.lang.startswith("zh") else " "
    for number, (name, label) in enumerate(CONSENT.items()):
        optional = "" if name in design.CONSENT_REQUIRED else gap + t("（選填）")
        (right if number % 2 else left).text_area(t(label) + optional, key=f"design-consent-{name}", height=110)
    st.text_input(t("結束語（選填）"), key="design-closing")
    steps.button(3)


def place(page: Page, where: str) -> str:
    """Say in the reader's words which part of the page a check is about."""
    t = page.t
    first, _, rest = where.partition(".")
    if first == "consent" and rest in CONSENT:
        return t(CONSENT[rest])
    if first == "scales" and rest:
        return f"{t('量尺')} {rest}"
    known = {
        "model": "構面", "source": "題目來源", "show_if": "只問符合者", "title": "問卷標題（受訪者會看到）",
        "study.purpose": "研究目的", "study.population": "調查對象", "study.ethics": "倫理審查",
        "study.minors": "調查對象包含未成年人", "sections": "題目",
    }
    return t(known[where]) if where in known else where


def points(page: Page, issues: list[dict[str, object]]) -> str:
    told = design.tell(issues, page.lang)
    order = {"error": 0, "warning": 1, "hint": 2}
    rows = "".join(
        f'<li><i class="{entry["severity"]}"></i><b>{html.escape(place(page, str(entry["where"])))}</b>'
        f"<span>{html.escape(str(entry['message']))}</span></li>"
        for entry in sorted(told, key=lambda entry: order[str(entry["severity"])])
    )
    return f'<ul class="points">{rows}</ul>'


def finish_step(page: Page, raw: dict[str, object]) -> None:
    t = page.t
    content = json.dumps(raw, ensure_ascii=False, indent=2).encode("utf-8")
    spec, issues = design.parse(content)
    if spec is not None:
        issues = design.check(spec)
    errors = sum(issue["severity"] == "error" for issue in issues)
    open_points = sum(issue["severity"] == "warning" for issue in issues)
    if not raw["sections"]:
        st.info(t("請先在第 2 步寫下題目。"))
        return
    if errors:
        st.title(t("還有 {count} 個地方要修正", count=errors))
    else:
        st.title(t("可以產生問卷了"))
    if spec is not None:
        told = design.summary(spec)
        st.markdown(
            t("共 {count} 題，粗估 {minutes} 分鐘。請以預試的實際時間為準。", count=told["questions"], minutes=told["estimated_minutes"])
        )
    if errors or open_points:
        st.caption(t("實心紅點必須修正，空心紅點需要你判斷，灰點供參考。"))
    if issues:
        st.html(points(page, issues))
    key = (hashlib.sha256(content).hexdigest(), page.lang)
    with st.container(horizontal=True, gap="small"):
        if spec is not None and not errors:
            agreed = st.checkbox(
                t("我已看過上面 {count} 項提醒，並確認來源授權、同意說明和倫理規定", count=open_points)
                if open_points else t("我已確認來源授權、同意說明和倫理規定"),
                key="design-agreed-" + key[0][:8],
            )
        else:
            agreed = False
    with st.container(horizontal=True, gap="small"):
        if agreed:
            st.download_button(
                t("下載問卷資料夾（ZIP）"),
                remember("design-files", key, lambda: zip_files(output.package_files(spec, issues, page.lang))),
                "questionnaire.zip", "application/zip", type="primary", key="download-design",
            )
        if spec is not None:
            st.download_button(
                t("預覽草稿（Word）"), remember("design-preview", key, lambda: output.questionnaire_docx(spec, draft=True)),
                "questionnaire_draft.docx", key="download-preview",
            )
        st.download_button(
            t("儲存設計檔（JSON）"), content, "questionnaire.json", "application/json", key="download-draft"
        )
    st.caption(t("資料夾內有 Word 問卷、Google Forms 腳本、題目字典和紙本登錄表。"))
    if spec is not None:
        with st.expander(t("已經回收資料？產生對應的題目字典"), key="design-link"):
            match_answers(page, spec)


def match_answers(page: Page, spec: dict[str, object]) -> None:
    """The one bridge to the data page: a codebook whose names fit the collected file."""
    t = page.t
    given = st.file_uploader(t("回收的資料檔"), type=EXTENSIONS, key="design-answers")
    if given is None:
        return
    try:
        sheets = list_sheets(given.name, given.getvalue())
        options = ImportOptions(sheet=sheets[0] if sheets else None)
        result = link.link(spec, read_survey(given.name, given.getvalue(), options))
    except Exception as exc:
        st.error(t("無法讀取資料：{reason}", reason=page.reason(exc)))
        return
    matched = [code for code in result["columns"] if code != link.CONSENT]
    if not matched:
        st.error(t("資料中沒有找到這份問卷的題目。"))
        return
    st.markdown(t("找到 {count} 題。", count=len(matched)))
    left_out = [*result["missing"], *result["unclear"]]
    if left_out:
        st.warning(t("這些題目沒有對應到欄位：{codes}", codes=", ".join(left_out)))
    if result["not_consented"]:
        st.warning(t("有 {count} 列沒有同意參與的紀錄，請依倫理規定處理。", count=len(result["not_consented"])))
    st.download_button(
        t("題目字典（CSV）"), csv_export(result["codebook"]), "codebook.csv", "text/csv", key="download-linked"
    )
    st.caption(t("到「處理資料」匯入同一個檔案，再使用這份題目字典。"))


def show(page: Page) -> None:
    state = st.session_state
    for key, value in (
        ("language", {"zh": "zh-Hant", "zh-CN": "zh-Hans", "ko": "ko"}.get(page.lang, "en")), ("mode", "online"),
        ("ethics", "unknown"), ("minors", False),
    ):
        state.setdefault(f"design-{key}", value)
    if "design-questions" not in state:
        state["design-now"] = (blank_questions(), blank_scales(state["design-language"]))
        commit()
    steps = Steps(page, "design", STEPS)
    tabs = steps.tabs()
    with tabs[0]:
        study_step(page, steps)
    with tabs[1]:
        questions, scales, roles = questions_step(page, steps)
    with tabs[2]:
        consent_step(page, steps)
    with tabs[3]:
        finish_step(page, draft(questions, scales, roles))
