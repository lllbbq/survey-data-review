"""Work instructions for AI agents, and the record of what came of them.

The guides are for the agent alone and stop nothing: the web page never shows them, and
every command runs without them. A question reaches the researcher only when there is
something to ask, together with the other decisions before a build. The record lies beside
the data file and is tied to its hash, so nothing is asked twice about the same data.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import models
from .files import csv_export, unmark
from .i18n import pick
from .quality import LEVELS, SIGNALS

RECORD_VERSION = 2
AI_LEVELS = LEVELS
ANSWERS = ("people", "not-people", "unsure")
MATCHES = ("exact", "adapted", "translated", "self_made", "not_found")
SOURCE_COLUMNS = (
    "variable", "question_text", "source_scale", "citation", "source_url", "match", "note",
)
LEVEL_NAMES = {
    "insufficient": ("資料不足，無法判斷", "not enough data to tell"),
    "low": ("低", "low"),
    "moderate": ("中", "moderate"),
    "high": ("高", "high"),
}
PARTS = {
    "rating_answers": ("量尺題答案", "rating answers"),
    "open_text": ("開放題文字", "open-ended text"),
    "timing": ("作答時間", "timing"),
    "identifiers": ("受試者編號或 IP", "respondent IDs or IP addresses"),
}


class GuideError(ValueError):
    """The code names a message in the command line's text table."""

    def __init__(self, code: str, **values: object) -> None:
        super().__init__(code)
        self.code, self.values = code, values


def record_path(data_path: Path) -> Path:
    return data_path.with_name(data_path.name + ".guides.json")


def load_record(data_path: Path, source_hash: str) -> dict:
    """Return the record for exactly this data, or a blank one."""
    blank = {"record_version": RECORD_VERSION, "source_sha256": source_hash}
    path = record_path(data_path)
    if not path.exists():
        return blank
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        version = record["record_version"]
    except (ValueError, KeyError, TypeError):
        raise GuideError("bad_record", path=path.name) from None
    current = version == RECORD_VERSION and record.get("source_sha256") == source_hash
    return record if current else blank


def save_record(data_path: Path, record: dict) -> None:
    path = record_path(data_path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


# Guide 1: how do the answers look as a whole?


def quality_status(record: dict) -> str:
    part = record.get("response_quality")
    if not part:
        return "not_done"
    if part.get("answer"):
        return part["answer"]
    clear = combined_level(part["analysis"]["level"], part["ai_level"]) in {"moderate", "high"}
    return "ask_researcher" if clear else "nothing_unusual"


def combined_level(tool_level: str, ai_level: str) -> str:
    return max(tool_level, ai_level, key=LEVELS.index)


def store_analysis(record: dict, analysis: dict, ai_level: str, assessment: str) -> dict:
    record["response_quality"] = {
        "analysis": analysis,
        "ai_level": ai_level,
        "ai_assessment": assessment.strip(),
        "analyzed_on": date.today().isoformat(),
    }
    return record


def answer_quality(record: dict, answer: str, note: str | None) -> dict:
    part = record.get("response_quality")
    if not part:
        raise GuideError("analyze_first")
    part.update(answer=answer, answered_on=date.today().isoformat())
    part.pop("note", None)
    if note and note.strip():
        part["note"] = note.strip()
    return record


def render_report(name: str, part: dict, lang: str) -> str:
    """A short report for the researcher. It names rows, never answers."""
    zh = lang.startswith("zh")
    analysis = part["analysis"]
    index = 0 if zh else 1

    def names(parts: list[str]) -> str:
        return ("、" if zh else ", ").join(pick(PARTS[item], lang) for item in parts)

    lines = [
        "# " + ("作答品質檢查" if zh else "Response quality check"),
        "",
        (
            "> 這份報告列出作答中的異常，例如互相重複或彼此無關的答案。它**不能判斷**答案是否由 AI 代填："
            "能力較強的 AI 可以模仿不同受訪者而不留下異常，因此「低」只表示沒有看到這些異常。"
            if zh else
            "> This report lists irregularities, such as answers that repeat each other or are unrelated. It **cannot tell** "
            "whether an AI filled in the survey: a capable AI can imitate different respondents without leaving any, "
            "so \"low\" only means that none of these was seen."
        ),
        "",
        f"- {'檔案' if zh else 'File'}: {name}",
        f"- {'回覆數' if zh else 'Responses'}: {analysis['rows']}",
        f"- {'分析日期' if zh else 'Analyzed on'}: {part['analyzed_on']}",
        f"- {'工具發現的異常' if zh else 'Irregularities found by the tool'}: **{pick(LEVEL_NAMES[analysis['level']], lang)}**",
        f"- {'AI 的判斷' if zh else 'Judgment of the AI'}: **{pick(LEVEL_NAMES[part['ai_level']], lang)}**",
        "",
        "## " + ("AI 的說明" if zh else "What the AI found"),
        "",
        part["ai_assessment"],
        "",
        "## " + ("發現的異常" if zh else "Irregularities"),
        "",
    ]
    if analysis["signals"]:
        lines += (
            ["| 程度 | 異常 | 也可能是因為 | 資料列 |", "|---|---|---|---|"] if zh
            else ["| Strength | Irregularity | Could also be | Rows |", "|---|---|---|---|"]
        )
        strengths = {"strong": ("明顯", "clear"), "notice": ("輕微", "slight")}
        for signal in analysis["signals"]:
            meaning, ordinary = SIGNALS[signal["code"]][index]
            rows = signal["rows"]
            shown = ", ".join(map(str, rows[:20])) + (" …" if len(rows) > 20 else "")
            lines.append(
                f"| {pick(strengths[signal['strength']], lang)} | {meaning} | {ordinary} | {shown or '—'} |"
            )
    else:
        lines.append("沒有發現異常。" if zh else "Nothing irregular was found.")
    lines += ["", f"- {'已檢查' if zh else 'Checked'}: {names(analysis['checked']) or '—'}"]
    if analysis["not_checked"]:
        lines.append(
            f"- {'資料不足，未檢查' if zh else 'Not checked, too little data'}: {names(analysis['not_checked'])}"
        )
    for item, size in analysis.get("partly_checked", {}).items():
        lines.append(
            f"- {pick(PARTS[item], lang)}：回覆較多，相似程度只在每 {size:,} 份連續回覆之內比對。" if zh
            else f"- {pick(PARTS[item], lang).capitalize()}: with this many responses, likeness was compared within every {size:,} responses in a row only."
        )
    if answer := part.get("answer"):
        label = {
            "people": ("由真人填寫", "Answered by real people"),
            "not-people": ("不是，或部分不是真人填寫", "Not, or not all, answered by real people"),
            "unsure": ("不確定", "Not sure"),
        }[answer]
        lines += [
            "", "## " + ("研究者的回答" if zh else "The researcher's answer"), "",
            f"**{pick(label, lang)}** ({part['answered_on']})",
        ]
        if part.get("note"):
            lines += ["", f"{'研究者的說明' if zh else 'Note from the researcher'}: {part['note']}"]
    return "\n".join(lines) + "\n"


# Guide 2: do the questions come from published scales?


def source_status(record: dict) -> str:
    part = record.get("question_source")
    if not part:
        return "not_asked"
    if part["choice"] == "skip":
        return "declined"
    return "checked" if part.get("sources") else "check_requested"


def answer_source(record: dict, choice: str) -> dict:
    record["question_source"] = {"choice": choice, "answered_on": date.today().isoformat()}
    return record


def sources_draft(columns: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                **dict.fromkeys(SOURCE_COLUMNS, ""),
                "variable": column["name"],
                "question_text": column["label"] or column["name"],
            }
            for column in columns
            if column["suggested_role"] == "item"
        ],
        columns=list(SOURCE_COLUMNS),
    )


def store_sources(record: dict, content: bytes, data_columns: list[str]) -> dict:
    if record.get("question_source", {}).get("choice") != "check":
        raise GuideError("check_first")
    try:
        rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline="")))
    except (UnicodeDecodeError, csv.Error):
        raise GuideError("bad_sources", reason="UTF-8 CSV") from None
    if not rows or set(rows[0]) != set(SOURCE_COLUMNS):
        raise GuideError("bad_sources", reason=", ".join(SOURCE_COLUMNS))
    cleaned: list[dict[str, str]] = []
    for number, row in enumerate(rows, start=2):
        entry = {name: unmark((row[name] or "").strip()) for name in SOURCE_COLUMNS}
        if entry["variable"] not in data_columns:
            raise GuideError("bad_sources", reason=f"row {number}: variable")
        if entry["match"] not in MATCHES:
            raise GuideError("bad_sources", reason=f"row {number}: match = {' | '.join(MATCHES)}")
        # A claimed source must be something the researcher can open and check.
        if entry["match"] in {"exact", "adapted", "translated"} and not (
            entry["source_scale"] and entry["citation"]
            and entry["source_url"].startswith(("https://", "http://"))
        ):
            raise GuideError(
                "bad_sources", reason=f"row {number}: source_scale, citation, source_url"
            )
        cleaned.append(entry)
    names = [entry["variable"] for entry in cleaned]
    if len(set(names)) != len(names):
        raise GuideError("bad_sources", reason="variable: duplicate")
    record["question_source"]["sources"] = cleaned
    record["question_source"]["checked_on"] = date.today().isoformat()
    return record


def source_counts(record: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for entry in record.get("question_source", {}).get("sources", []):
        counts[entry["match"]] = counts.get(entry["match"], 0) + 1
    return counts


# Guide 3: which research model does the survey serve?


def model_status(record: dict) -> str:
    part = record.get("research_model")
    if not part:
        return "not_proposed"
    return part.get("answer", "inferred")


def store_proposal(record: dict, proposal: dict) -> dict:
    record["research_model"] = {
        "proposal": proposal, "proposed_on": date.today().isoformat(),
    }
    return record


def answer_model(record: dict, answer: str, corrected: dict | None) -> dict:
    part = record.get("research_model")
    if not part:
        raise GuideError("propose_first")
    if (answer == "corrected") != (corrected is not None):
        raise GuideError("model_file_needed")
    if answer == "confirmed" and part["proposal"]["type"] == "unknown":
        raise GuideError("unknown_model")
    part.pop("model", None)
    part.update(answer=answer, answered_on=date.today().isoformat())
    if answer in {"confirmed", "corrected"}:
        part["model"] = part["proposal"] if corrected is None else corrected
    return record


def settled_model(record: dict) -> dict | None:
    return record.get("research_model", {}).get("model")


def working_model(record: dict) -> dict | None:
    """What the researcher settled, or else what the agent inferred."""
    part = record.get("research_model", {})
    if part.get("answer") in {"undecided", "not-applicable"}:
        return None
    return part.get("model") or part.get("proposal")


# What the agent should do, and what is left for the researcher


def state(record: dict) -> dict[str, str]:
    return {
        "response_quality": quality_status(record),
        "question_source": source_status(record),
        "research_model": model_status(record),
    }


def not_done(record: dict) -> list[str]:
    """Guides nobody worked through. The package says so instead of refusing to be built."""
    waiting = {"not_done", "ask_researcher", "not_asked", "check_requested", "not_proposed"}
    return [name for name, status in state(record).items() if status in waiting]


def instructions(record: dict, file: str) -> list[dict[str, object]]:
    """Steps for the agent. They are in English because only the agent reads them."""
    quoted, now = f'"{file}"', state(record)
    guides: list[dict[str, object]] = []
    if now["response_quality"] == "not_done":
        guides.append({
            "guide": 1, "id": "response_quality", "state": "not_done",
            "goal": "Judge whether the answers as a whole look irregular.",
            "steps": [
                f"quality {quoted}: read the irregularities, their ordinary explanations, and what was not checked.",
                "Judge for yourself. An irregularity is no proof, and a low level does not show that people answered. Do not quote answers.",
                f'quality {quoted} --ai-level low|moderate|high|insufficient --ai-assessment "your reasoning" [--report report.md]',
                "Say nothing to the researcher when the level is low. When it is moderate or high, the question appears among the decisions before the build.",
            ],
        })
    if now["question_source"] == "check_requested":
        guides.append({
            "guide": 2, "id": "question_source", "state": "check_requested",
            "goal": "Find the academic source of each question.",
            "steps": [
                f"answer {quoted} --sources-draft sources.csv: a table to fill in. If columns are only Q1, Q2, ask for the questionnaire first.",
                "Search for each question's source, open it, and compare the wording. Enter not_found when nothing is found. Never guess or invent a reference.",
                f"answer {quoted} --sources sources.csv",
                "A question without a source is not invalid; it may be self-made.",
            ],
        })
    elif now["question_source"] == "not_asked":
        guides.append({
            "guide": 2, "id": "question_source", "state": "not_asked",
            "goal": "Offer to check whether the questions come from published scales.",
            "steps": [
                "Do not ask separately. The question appears among the decisions before the build, and the researcher may ignore it.",
                f"If the researcher answers: answer {quoted} --question-source check|skip",
            ],
        })
    if now["research_model"] == "not_proposed":
        guides.append({
            "guide": 3, "id": "research_model", "state": "not_proposed",
            "goal": "Infer the research model, to check that the scales in the codebook fit it.",
            "steps": [
                f"model {quoted}: item names, groups, design clues, and the template.",
                "Infer from wording and design only. Do not compute correlations or tests to pick a model. Use type unknown when you cannot tell.",
                f"model {quoted} --propose model.json [--report model.md]",
                "Do not ask the researcher to confirm it. The build asks only when the model and the codebook disagree.",
                f"If the researcher corrects it: answer {quoted} --model corrected --model-file corrected.json",
            ],
        })
    return guides


def package_files(record: dict, name: str, lang: str) -> dict[str, bytes]:
    """Only what was actually done; the manifest names the rest."""
    files: dict[str, bytes] = {}
    if part := record.get("response_quality"):
        files["response_quality.md"] = render_report(name, part, lang).encode("utf-8")
    if part := record.get("research_model"):
        files["research_model.md"] = models.render_report(name, part, lang).encode("utf-8")
    if model := settled_model(record):
        files["research_model.json"] = (
            json.dumps(model, ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
    if sources := record.get("question_source", {}).get("sources"):
        files["question_sources.csv"] = csv_export(
            pd.DataFrame(sources, columns=list(SOURCE_COLUMNS))
        )
    return files
