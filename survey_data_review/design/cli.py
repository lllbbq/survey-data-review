"""The ``survey-design`` command. Every call prints one JSON object."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from .. import __version__, design, guides
from ..cli_texts import TEXT
from ..command import (
    EXIT_CONFIRM, OUTPUT_VERSION, ROW_LIMIT, CommandError, Parser, check_target, dump, fail, import_arguments, list_files,
    load, open_record, read_bytes, read_config, run, say, warn, write_folder, write_new,
)
from ..files import csv_export
from . import link, output

# Both commands take their messages from one table; these are needed only here.
TEXT.update({
    "bad_draft": ("問卷草稿無法讀取：{reason}", "The questionnaire draft cannot be read: {reason}"),
    "bad_design": (
        "這不是由 survey-design build 產生的完整資料夾，或內容已被改動：{path}",
        "This is not a complete folder from survey-design build, or it was changed: {path}",
    ),
    "no_match": (
        "資料檔中沒有找到這份問卷的任何題目。請確認檔案和欄名列設定。",
        "The data file has none of this questionnaire's questions. Check the file and the header settings.",
    ),
    "design_missing": (
        "資料中找不到這些題目：{codes}",
        "These questions were not found in the data: {codes}",
    ),
    "design_unclear": (
        "這些題目對應到多個欄位，未自動選擇：{codes}",
        "These questions match several columns, so none was chosen: {codes}",
    ),
    "design_extra": (
        "這些欄位不在問卷設計中：{columns}",
        "These columns are not part of the design: {columns}",
    ),
    "not_consented": (
        "有 {count} 列沒有同意參與的紀錄。分析前請依倫理規定處理；工具不會自動刪除。",
        "{count} rows have no record of consent. Handle them under your ethics rules before the analysis; the tool deletes nothing.",
    ),
    "consent_not_found": (
        "資料中沒有同意欄位，請另外確認每位受訪者都已同意。",
        "The data has no consent column. Check separately that every respondent agreed.",
    ),
})
ROLES = {
    "questionnaire.docx": "Questionnaire for respondents, to print or submit for review",
    "google_forms.gs": "Script that creates the same questionnaire in Google Forms",
    "design_report.md": "Notes for the researcher: constructs, sources, open points, checklist",
    "codebook.csv": "Codebook for data entered with question codes",
    "question_sources.csv": "Academic source of each question",
    "data_entry_template.csv": "Empty table for entering paper answers",
    "questionnaire.json": "The approved design; survey-design link reads it",
    "research_model.json": "Research model approved with the design",
}


def read_draft(args: argparse.Namespace) -> tuple[dict | None, list[dict[str, object]]]:
    try:
        spec, issues = design.parse(read_bytes(args.draft, args.lang))
    except design.DesignError as exc:
        raise fail("bad_draft", args.lang, reason=str(exc)) from None
    return spec, issues if spec is None else design.check(spec)


def design_token(spec: dict) -> str:
    content = json.dumps(spec, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(f"{__version__}\n{content}".encode()).hexdigest()[:16]


def draft_state(spec: dict | None, issues: list[dict[str, object]], lang: str) -> dict[str, object]:
    ready = not any(issue["severity"] == "error" for issue in issues)
    state: dict[str, object] = {"status": "ok" if ready else "not_ready"}
    if spec is not None:
        state["summary"] = design.summary(spec)
    state["issue_counts"] = {
        name: sum(issue["severity"] == name for issue in issues)
        for name in ("error", "warning", "hint")
    }
    state["issues"] = design.tell(issues, lang)
    return state


def start_command(args: argparse.Namespace) -> dict[str, object]:
    return {"status": "ok", **design.start_guide(args.lang, args.country)}


def check_command(args: argparse.Namespace) -> dict[str, object]:
    spec, issues = read_draft(args)
    result = draft_state(spec, issues, args.lang)
    if spec is not None and args.preview:
        write_new(args.preview, output.questionnaire_docx(spec, draft=True), args.lang)
        result["preview"] = args.preview
    if result["status"] == "ok":
        result["decisions"] = design.decisions(spec, issues, args.lang)
        result["confirmation_token"] = design_token(spec)
    return result


def build_command(args: argparse.Namespace) -> dict[str, object]:
    target = Path(args.out)
    check_target(target, args.lang)
    spec, issues = read_draft(args)
    state = draft_state(spec, issues, args.lang)
    if state["status"] == "not_ready":
        return state
    token, agreed = design_token(spec), design.decisions(spec, issues, args.lang)
    if args.confirm is None:
        return {
            "status": "needs_confirmation", "decisions": agreed, "confirmation_token": token,
        }
    if args.confirm != token:
        raise CommandError("stale_token", say("stale_token", args.lang), EXIT_CONFIRM)
    files = output.package_files(spec, issues, args.lang)
    listing = list_files(files, ROLES)
    files["manifest.json"] = dump(
        {
            "output_version": OUTPUT_VERSION, "tool": "survey-design",
            "tool_version": __version__, "kind": "questionnaire_design",
            "confirmation_token": token, "decisions": agreed, "files": listing,
        }
    ).encode("utf-8")
    write_folder(target, files)
    return {
        "status": "ok", "output": str(target), "summary": design.summary(spec),
        "files": [{key: entry[key] for key in ("path", "description")} for entry in listing],
    }


def read_design(folder: str, lang: str) -> dict:
    """Accept only a design that went through confirmation and was not edited since."""
    try:
        manifest = json.loads((Path(folder) / "manifest.json").read_text(encoding="utf-8"))
        content = (Path(folder) / "questionnaire.json").read_bytes()
        known = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
        valid = (
            manifest["kind"] == "questionnaire_design"
            and known["questionnaire.json"] == hashlib.sha256(content).hexdigest()
        )
        spec = design.parse(content)[0] if valid else None
    except (OSError, ValueError, KeyError, TypeError):
        spec = None
    if spec is None:
        raise fail("bad_design", lang, path=folder)
    return spec


def link_command(args: argparse.Namespace) -> dict[str, object]:
    lang = args.lang
    spec = read_design(args.design, lang)
    path, record = open_record(args)
    survey, _, warnings = load(args, read_config(args.config, lang))
    result = link.link(spec, survey)
    columns = {code: name for code, name in result["columns"].items() if code != link.CONSENT}
    if not columns:
        raise fail("no_match", lang)
    write_new(args.codebook, csv_export(result["codebook"]), lang)
    settled = link.settle_guides(record, spec, columns)
    if settled:
        guides.save_record(path, record)
    for code, value in (
        ("design_missing", result["missing"]), ("design_unclear", list(result["unclear"])),
    ):
        if value:
            warnings.append(warn(code, lang, codes=", ".join(value)))
    if result["extra_columns"]:
        warnings.append(warn("design_extra", lang, columns=", ".join(result["extra_columns"])))
    if not result["consent_found"]:
        warnings.append(warn("consent_not_found", lang))
    elif result["not_consented"]:
        warnings.append(
            {
                **warn("not_consented", lang, count=len(result["not_consented"])),
                "rows": result["not_consented"][:ROW_LIMIT],
            }
        )
    return {
        "status": "ok", "codebook": args.codebook, "matched_columns": result["columns"],
        "settled_guides": settled, "guide_state": guides.state(record),
        "import_settings": asdict(survey.options), "warnings": warnings,
    }


def build_parser() -> Parser:
    parser = Parser(
        prog="survey-design",
        description="Check a questionnaire draft and write the questionnaire. Prints JSON.",
        epilog="Exit codes: 0 done, 1 input problem, 2 wrong usage, 3 the researcher must confirm.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    steps = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    spoken = Parser(add_help=False)
    spoken.add_argument("--lang", choices=("zh", "en"), default="zh", help="language of messages and notes")
    spoken.add_argument("--pretty", action="store_true", help="indent the JSON for people")
    start = steps.add_parser("start", parents=[spoken], help="what to ask the researcher, design advice, and the draft format")
    start.add_argument("--country", metavar="CODE", help="also show advice for this country, such as KR; others are left out")
    start.set_defaults(run=start_command)
    check = steps.add_parser("check", parents=[spoken], help="check a questionnaire draft")
    check.add_argument("draft", help="questionnaire draft as JSON")
    check.add_argument("--preview", metavar="DOCX", help="write a marked draft for the researcher to this new file")
    check.set_defaults(run=check_command)
    make = steps.add_parser("build", parents=[spoken], help="write the questionnaire and its companion files")
    make.add_argument("draft", help="questionnaire draft as JSON")
    make.add_argument("--out", required=True, help="new or empty folder")
    make.add_argument("--confirm", metavar="TOKEN", help="confirmation_token, once the researcher has approved the decisions")
    make.set_defaults(run=build_command)
    join = steps.add_parser("link", parents=[import_arguments()], help="match collected data to its design and write the codebook")
    join.add_argument("--design", required=True, metavar="FOLDER", help="folder written by build")
    join.add_argument("--codebook", required=True, metavar="CSV", help="write the codebook for this data to this new file")
    join.set_defaults(run=link_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build_parser, argv)


if __name__ == "__main__":
    raise SystemExit(main())
