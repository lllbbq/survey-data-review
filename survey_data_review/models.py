"""Guide 3: which research model does this survey serve?

The evidence is limited to names, wording, and design. It leaves out correlations and
test results on purpose: a model chosen after seeing them is not a prior hypothesis.
"""

from __future__ import annotations

import json
import re

import pandas as pd

from . import checks
from .answers import to_number
from .i18n import pick
from .reading import Survey

TYPES = {
    "descriptive": ("描述性調查", "Descriptive survey"),
    "group_comparison": ("組間比較（t 檢定、變異數分析）", "Group comparison (t test, ANOVA)"),
    "correlation": ("相關研究", "Correlational study"),
    "regression": ("迴歸模型", "Regression model"),
    "mediation": ("中介模型", "Mediation model"),
    "moderation": ("調節模型", "Moderation model"),
    "moderated_mediation": ("有調節的中介模型", "Moderated mediation model"),
    "measurement": ("量表發展或驗證（EFA、CFA）", "Scale development or validation (EFA, CFA)"),
    "path_or_sem": ("路徑分析或結構方程模型", "Path analysis or structural equation model"),
    "pre_post": ("前後測設計", "Pre-post design"),
    "longitudinal": ("縱貫研究", "Longitudinal study"),
    "multilevel": ("多層次模型", "Multilevel model"),
    "other": ("其他", "Other"),
    "unknown": ("從資料無法判斷", "Cannot be told from the data"),
}
ROLES = {
    "independent": ("自變數", "Independent"),
    "mediator": ("中介變數", "Mediator"),
    "moderator": ("調節變數", "Moderator"),
    "dependent": ("依變數", "Dependent"),
    "control": ("控制變數", "Control"),
    "group": ("分組變數", "Grouping"),
    "time": ("時間點", "Time point"),
    "factor": ("測量構面", "Factor"),
    "undecided": ("角色未定", "Role undecided"),
}
CONFIDENCE = {
    "low": ("低", "low"), "medium": ("中", "medium"), "high": ("高", "high"),
}
ANSWERS = ("confirmed", "corrected", "undecided", "not-applicable")
# Roles that give each type its meaning.
NEEDED = {
    "group_comparison": {"group", "dependent"},
    "regression": {"independent", "dependent"},
    "mediation": {"independent", "mediator", "dependent"},
    "moderation": {"independent", "moderator", "dependent"},
    "moderated_mediation": {"independent", "mediator", "moderator", "dependent"},
}
TEMPLATE = {
    "type": " | ".join(TYPES),
    "constructs": [
        {"name": "construct name", "role": " | ".join(ROLES), "items": ["column name"]}
    ],
    "paths": [
        {"from": "construct", "to": "construct", "moderator": None, "hypothesis": "H1"}
    ],
    "confidence": " | ".join(CONFIDENCE),
    "reasoning": "what in the names, wording, or design suggests this",
    "alternatives": ["another plausible model"],
}

NUMBERED = re.compile(r"^(?P<stem>.*?)[\s_.\-]*\d+(?:[\s_.\-]*(?:r|rev|\(r\)|역|逆|反))?$", re.IGNORECASE)
GENERIC = re.compile(
    r"^(?:q|qn|question|item|v|var|x|no|문항|질문|문|題|题|題目|题目|問題|问题|問|问|第)?$", re.IGNORECASE
)
TIME_MARK = re.compile(
    r"(?:^|[\s_\-])(?:pre|post|before|after|t[1-9]|wave\s?\d|time\s?\d)(?:$|[\s_\-\d])"
    r"|사전|사후|\d차|前測|前测|後測|后测|第.次",
    re.IGNORECASE,
)
CLUSTER = re.compile(
    r"school|class(?:room)?$|team|department|company|hospital|학교|학급|부서|회사|기관|병원"
    r"|學校|学校|班級|班级|部門|部门|公司|團隊|团队|醫院|医院|機構|机构",
    re.IGNORECASE,
)


class ModelError(ValueError):
    """Explains what is wrong with a model file."""


def evidence(survey: Survey, columns: list[dict[str, object]]) -> dict[str, object]:
    items = [column for column in columns if column["suggested_role"] == "item"]
    names = [str(column["name"]) for column in items]
    groups: dict[str, list[str]] = {}
    for name in names:
        if " - " in name:
            stem = name.split(" - ", 1)[0].strip()
        else:
            match = NUMBERED.match(name)
            stem = match["stem"].strip() if match else ""
        if stem and not GENERIC.match(stem):
            groups.setdefault(stem, []).append(name)
    groups = {stem: members for stem, members in groups.items() if len(members) >= 2}

    frame = pd.DataFrame(index=survey.frame.index)
    for column in items:
        name = column["name"]
        frame[name] = (
            to_number(survey.frame[name])
            if column["suggested_question_type"] == "numeric"
            else survey.frame[name]
        )
    rating = checks.suggest_rating_items(frame, names)
    grouped = {name for members in groups.values() for name in members}
    background = [
        {
            "name": column["name"], "label": column["label"],
            "distinct": column["distinct"], "type": column["suggested_question_type"],
        }
        for column in items
        if column["name"] not in rating
        and column["name"] not in grouped
        and column["suggested_question_type"] != "text"
    ]

    def informative(column: dict[str, object]) -> bool:
        if column["label"] and column["label"] != column["name"]:
            return True
        match = NUMBERED.match(str(column["name"]))
        return not (match and GENERIC.match(match["stem"].strip()))

    named = sum(informative(column) for column in items if column["name"] in rating)
    return {
        "rows": len(survey.frame),
        "items": [{"name": column["name"], "label": column["label"]} for column in items],
        "rating_items": rating,
        "groups_from_names": groups,
        "background_items": background,
        "time_markers": [name for name in names if TIME_MARK.search(name)],
        "cluster_items": [name for name in names if CLUSTER.search(name)],
        # Q1, Q2, ... say nothing about what is measured.
        "names_show_content": bool(rating) and named >= len(rating) / 2,
    }


def _text(value: object, field: str, required: bool = True) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise ModelError(field)
    return value.strip()


def _choice(value: object, known: dict[str, object], field: str) -> str:
    if not isinstance(value, str) or value not in known:
        raise ModelError(f"{field}: " + " | ".join(known))
    return value


def _entries(raw: dict, field: str, keys: set[str]) -> list[tuple[str, dict]]:
    """The entries of one list, each with a name for its place."""
    found = [(f"{field}[{number}]", entry) for number, entry in enumerate(raw.get(field, []), start=1)]
    for where, entry in found:
        if not isinstance(entry, dict) or set(entry) - keys:
            raise ModelError(where)
    return found


def _constructs(raw: dict, data_columns: list[str]) -> list[dict[str, object]]:
    constructs = []
    for where, entry in _entries(raw, "constructs", {"name", "role", "items"}):
        role, items = _choice(entry.get("role"), ROLES, f"{where}.role"), entry.get("items", [])
        if not isinstance(items, list) or not items:
            raise ModelError(f"{where}.items")
        if missing := [str(item) for item in items if item not in data_columns]:
            raise ModelError(f"{where}.items: {', '.join(missing)}")
        name = " ".join(_text(entry.get("name"), f"{where}.name").split())
        constructs.append({"name": name, "role": role, "items": list(dict.fromkeys(items))})
    if len({entry["name"] for entry in constructs}) != len(constructs):
        raise ModelError("constructs: duplicate name")
    return constructs


def _paths(raw: dict, names: list[str]) -> list[dict[str, object]]:
    paths = []
    for where, entry in _entries(raw, "paths", {"from", "to", "moderator", "hypothesis"}):
        for field in ("from", "to", "moderator"):
            if entry.get(field) not in names and (field != "moderator" or entry.get(field) is not None):
                raise ModelError(f"{where}.{field}")
        if entry["from"] == entry["to"]:
            raise ModelError(where)
        paths.append({
            "from": entry["from"], "to": entry["to"], "moderator": entry.get("moderator"),
            "hypothesis": _text(entry.get("hypothesis"), f"{where}.hypothesis", False),
        })
    return paths


def _check_type(kind: str, constructs: list[dict[str, object]], paths: list[dict[str, object]]) -> None:
    """Whether the model holds what its type is about."""
    if lacking := NEEDED.get(kind, set()) - {entry["role"] for entry in constructs}:
        raise ModelError(f"type {kind}: role {', '.join(sorted(lacking))}")
    if kind in {"moderation", "moderated_mediation"} and not any(path["moderator"] for path in paths):
        raise ModelError(f"type {kind}: paths.moderator")
    if kind == "path_or_sem" and not paths:
        raise ModelError(f"type {kind}: paths")


def parse(content: bytes, data_columns: list[str]) -> dict[str, object]:
    """Check a model file and return it in one fixed form."""
    try:
        raw = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ModelError("JSON") from None
    if not isinstance(raw, dict):
        raise ModelError("JSON object")
    if unknown := sorted(set(raw) - set(TEMPLATE)):
        raise ModelError(", ".join(unknown))
    kind = _choice(raw.get("type"), TYPES, "type")
    confidence = _choice(raw.get("confidence", "low"), CONFIDENCE, "confidence")
    for field in ("constructs", "paths", "alternatives"):
        if not isinstance(raw.get(field, []), list):
            raise ModelError(field)
    constructs = _constructs(raw, data_columns)
    paths = _paths(raw, [entry["name"] for entry in constructs])
    _check_type(kind, constructs, paths)
    return {
        "type": kind,
        "constructs": constructs,
        "paths": paths,
        "confidence": confidence,
        "reasoning": _text(raw.get("reasoning"), "reasoning"),
        "alternatives": [_text(item, "alternatives") for item in raw.get("alternatives", [])],
    }


def diagram(model: dict) -> str:
    """Mermaid source; a moderator points at the outcome of the path it changes."""
    ids = {entry["name"]: f"c{number}" for number, entry in enumerate(model["constructs"])}

    def label(text: str) -> str:
        return '"' + re.sub(r"\s+", " ", text).replace('"', "#quot;") + '"'

    lines = ["flowchart LR"]
    lines += [f"  {ids[name]}[{label(name)}]" for name in ids]
    for path in model["paths"]:
        arrow = f"-->|{label(path['hypothesis'])}|" if path["hypothesis"] else "-->"
        lines.append(f"  {ids[path['from']]} {arrow} {ids[path['to']]}")
        if path["moderator"]:
            note = label(f"× {path['from']}")
            lines.append(f"  {ids[path['moderator']]} -.->|{note}| {ids[path['to']]}")
    return "\n".join(lines)


def describe(model: dict, lang: str) -> list[str]:
    zh = lang.startswith("zh")
    lines = [f"**{pick(TYPES[model['type']], lang)}**", ""]
    if model["constructs"]:
        lines += (
            ["| 變數或構面 | 角色 | 題目 |", "|---|---|---|"] if zh
            else ["| Variable or construct | Role | Items |", "|---|---|---|"]
        )
        for entry in model["constructs"]:
            cells = [entry["name"], pick(ROLES[entry["role"]], lang), ", ".join(entry["items"])]
            lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |")
        lines.append("")
    for path in model["paths"]:
        text = f"- {path['hypothesis'] + ': ' if path['hypothesis'] else ''}{path['from']} → {path['to']}"
        if path["moderator"]:
            text += f"（由「{path['moderator']}」調節）" if zh else f" (moderated by {path['moderator']})"
        lines.append(text)
    if model["paths"]:
        lines += ["", "```mermaid", diagram(model), "```", ""]
    return lines


def render_report(name: str, part: dict, lang: str) -> str:
    zh = lang.startswith("zh")
    proposal, answer = part["proposal"], part.get("answer")
    if part.get("origin") == "design":
        lines = [
            "# " + ("研究模型" if zh else "Research model"), "",
            (
                "> 這個模型在設計問卷時由研究者確認。" if zh else
                "> The researcher confirmed this model when the questionnaire was designed."
            ),
            "", f"- {'檔案' if zh else 'File'}: {name}", "", *describe(part["model"], lang),
        ]
        return "\n".join(lines).rstrip() + "\n"
    lines = [
        "# " + ("研究模型判斷" if zh else "Research model"), "",
        (
            "> AI 只根據題目名稱、內容和研究設計推測，沒有查看變數之間的相關或檢定結果。推測只用來核對量表設定，實際模型由研究者決定。"
            if zh else
            "> The AI inferred this from item names, wording, and design only, without looking at correlations or "
            "test results. It only serves to check the scales in the codebook; the researcher decides the actual model."
        ),
        "", f"- {'檔案' if zh else 'File'}: {name}", "",
        "## " + ("AI 的推測" if zh else "What the AI infers"), "",
        *describe(proposal, lang), "",
        f"- {'把握程度' if zh else 'Confidence'}: {pick(CONFIDENCE[proposal['confidence']], lang)}",
        f"- {'理由' if zh else 'Reasoning'}: {proposal['reasoning']}",
    ]
    if proposal["alternatives"]:
        joined = ("；" if zh else "; ").join(proposal["alternatives"])
        lines.append(f"- {'其他可能' if zh else 'Alternatives'}: {joined}")
    if answer is None:
        lines += ["", "研究者尚未確認這個推測。" if zh else "The researcher has not confirmed this inference."]
        return "\n".join(lines) + "\n"
    lines += ["", "## " + ("研究者的回答" if zh else "The researcher's answer"), ""]
    label = {
        "confirmed": ("確認無誤", "Confirmed"),
        "corrected": ("已更正", "Corrected"),
        "undecided": ("尚未決定", "Not decided yet"),
        "not-applicable": ("沒有研究模型，或不適用", "No model, or not applicable"),
    }[answer]
    lines += [f"**{pick(label, lang)}** ({part['answered_on']})", ""]
    if answer == "corrected":
        lines += describe(part["model"], lang)
    return "\n".join(lines).rstrip() + "\n"


def compare_with_codebook(model: dict, specs: dict[str, dict[str, object]], items: list[str]) -> dict[str, list[str]]:
    """Items the package lacks, and constructs that the codebook scales split or mix."""
    used = [item for entry in model["constructs"] for item in entry["items"]]
    scales: dict[str, set[str]] = {}
    for item, spec in specs.items():
        if spec["scale_name"]:
            scales.setdefault(str(spec["scale_name"]), set()).add(item)

    def differs(members: set[str]) -> bool:
        touching = [scale for scale in scales.values() if scale & members]
        return len(members) >= 2 and bool(touching) and members not in touching

    return {
        "not_exported": [item for item in dict.fromkeys(used) if item not in items],
        "scale_differs": [entry["name"] for entry in model["constructs"] if differs(set(entry["items"]))],
    }
