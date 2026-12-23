"""Command line for AI agents and scripts. Every command prints one JSON object."""

from __future__ import annotations

import os

# The matrices here are small; extra threads only compete with each other.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import asdict, fields, replace
from pathlib import Path

import pandas as pd

from . import __version__, codebook, guides, inspection, models, verification
from .answers import Answers
from .cli_guides import (
    answer_command, guide_command, guide_decisions, guide_summary, guide_warnings, model_command, quality_command,
)
from .cli_texts import FILES
from .command import (
    EXIT_CONFIRM, OUTPUT_VERSION, ROW_LIMIT, CommandError, Parser, Result, check_number, check_target, dump, fail,
    import_arguments, known_error, list_files, load, open_record, read_bytes, read_config, run, say, warn,
    write_folder, write_new,
)
from .files import csv_export
from .i18n import Problem, localize_frame, told
from .package import VerificationError, add_verification, package_files
from .reading import Survey
from .review import Review, ReviewOptions, run_config, run_review
from .variables import score_table

LIMITS = (
    ("missing_threshold", 1, 100), ("answered_share", 50, 100), ("run_threshold", 0, 10_000),
    ("minimum_seconds", 0, 1e9), ("score_min_answered", 50, 100),
)


# Settings


def review_file(args: argparse.Namespace) -> tuple[Review, bytes, list[Result], str]:
    """Read everything and run the review. The token ties a confirmation to exactly this."""
    lang, config = args.lang, read_config(args.config, args.lang)
    survey, content, warnings = load(args, config)
    book, book_bytes = None, b""
    try:
        if args.codebook:
            book_bytes = read_bytes(args.codebook, lang)
            book = codebook.parse_codebook(book_bytes, list(survey.frame.columns))
        review = run_review(survey, review_options(args, config["review"], survey, codebook.rows_of(book)), book)
    except CommandError:
        raise
    except Exception as exc:
        raise known_error(exc, lang) from exc
    used = dump(run_config(review), pretty=False)
    digest = hashlib.sha256()
    for part in (__version__.encode(), content, book_bytes, used.encode("utf-8")):
        digest.update(hashlib.sha256(part).digest())
    return review, content, warnings, digest.hexdigest()[:16]


def review_options(
    args: argparse.Namespace, config: dict[str, object], survey: Survey, specs: dict[str, dict[str, object]]
) -> ReviewOptions:
    """Settings from --config, overridden by options on the command line, and checked."""
    lang, settings = args.lang, dict(config)
    given = {item.name: getattr(args, item.name) for item in fields(ReviewOptions)}
    settings |= {name: value for name, value in given.items() if value is not None}
    identifier = settings.get("id_column")
    if not settings.get("items"):
        settings["items"] = [name for name in specs if name != identifier]
        if not specs:
            raise fail("no_items", lang)
    for name in ("items", "rating_items"):
        value = settings.get(name)
        if value is not None and not (isinstance(value, list) and all(isinstance(item, str) for item in value)):
            raise fail("bad_config", lang, reason=name)
    for name, low, high in LIMITS:
        if name in settings:
            check_number(settings[name], name, low, high, lang)
    if settings.get("score_method", "mean") not in {"mean", "sum"}:
        raise fail("bad_config", lang, reason="score_method: mean, sum")
    options = replace(ReviewOptions(items=[]), **{**settings, "items": list(dict.fromkeys(settings["items"]))})
    named = [*options.items, *(options.rating_items or []), *options.time_columns, *([identifier] if identifier else [])]
    if unknown := [str(name) for name in dict.fromkeys(named) if name not in survey.frame.columns]:
        raise fail("unknown_column", lang, columns=", ".join(unknown))
    if identifier in options.items:
        raise fail("id_as_item", lang, column=identifier)
    ends = (options.start_column is not None) + (options.end_column is not None)
    if ends == 1 or (ends and options.duration_column is not None):
        raise fail("bad_time_columns", lang)
    if options.minimum_seconds and not options.time_columns:
        raise fail("no_time_columns", lang)
    return options


# Results


def decisions(review: Review, record: dict, lang: str) -> list[Result]:
    """Choices that change the data and belong to the researcher."""
    options, answers = review.options, review.answers
    specs = {item: spec for item, spec in answers.specs.items() if item in options.items}

    def given(field: str) -> dict[str, object]:
        return {item: spec[field] for item, spec in specs.items() if spec[field]}

    def grouped(field: str) -> dict[str, list[str]]:
        groups: dict[str, list[str]] = {}
        for item, value in given(field).items():
            groups.setdefault(str(value), []).append(item)
        return groups

    values: dict[str, object] = {
        "items": options.items,
        "columns_left_out": [name for name in review.survey.frame.columns if name not in options.items],
        "no_codebook": review.codebook is None,
        "missing_codes": given("missing_codes"),
        "scales": grouped("scale_name"),
        "reverse_items": list(given("reverse_scored")),
        "value_codes": grouped("value_codes"),
        "scoring": review.scales.scores and {
            "scales": list(review.scales.scores), "method": options.score_method,
            "minimum_answered_percent": 100 if options.score_method == "sum" else options.score_min_answered,
        },
        "multi_select": {
            item: [option or "*" for option, _ in parts] for item, parts in answers.choices.items() if item in specs
        },
        "attention_checks": given("attention_answer"),
        "text_as_missing": [item for item in specs if answers.unreadable(item).any()],
        "code_or_wording": [item for item in specs if answers.entered.get(item) == "unclear"],
        "outside_rules": outside_rules(review, list(specs)),
        "review_rules": {
            **{name: getattr(options, name) for name in ("missing_threshold", "answered_share", "run_threshold", "minimum_seconds")},
            "same_answer_groups": review.groups,
        },
    }
    found = [{"code": code, "question": say(code, lang), "value": value} for code, value in values.items() if value]
    return found + guide_decisions(record, review, lang)


def outside_rules(review: Review, items: list[str]) -> dict[str, Result]:
    """Answers that break a rule of the codebook but stay in the analysis files, such as 55 for 5."""
    found, numbers = {}, review.survey.row_numbers
    for item in items:
        wrong = review.answers.invalid(item) & ~review.answers.unreadable(item)
        if rows := [row for row, hit in zip(numbers, wrong) if hit]:
            found[item] = {"count": len(rows), "rows": rows[:20]}
    return found


def review_warnings(review: Review, lang: str) -> list[Result]:
    items, specs = review.options.items, review.answers.specs
    warnings: list[Result] = [
        {"code": "mixed_answers", "column": item, "message": told(note, lang)}
        for item, note in review.notices.itertuples(index=False)
    ]
    warnings += [
        {"code": "scale_note", "scale": scale, "message": told(note, lang)}
        for scale, note in review.scales.notes.itertuples(index=False)
    ]
    described = {
        str(entry["name"]): entry
        for entry in inspection.describe_columns(replace(review.survey, frame=review.survey.frame[items]))
    }
    kinds = {item: specs[item]["question_type"] if item in specs else described[item]["suggested_question_type"] for item in items}

    def about(code: str, names: list[str]) -> None:
        if names:
            warnings.append(warn(code, lang, columns=", ".join(names)))

    about("labels_without_codes", [
        item for item, entry in described.items()
        if "possible_value_codes" in entry and not (item in specs and specs[item]["value_codes"])
    ])
    about("personal_items", [
        item for item, entry in described.items() if entry["suggested_role"] in {"id", "name", "contact"}
    ])
    about("choices_unsplit", [
        item for item, spec in specs.items()
        if item in items and spec["question_type"] == "multi_select" and item not in review.answers.choices
    ])
    about("open_text", [
        item for item, entry in described.items()
        if entry["suggested_role"] == "item" and entry["stored_as"] == "text" and kinds[item] == "text"
    ])
    suspects = {item: inspection.possible_missing_codes(review.answers.prepared[item]) for item in items}
    if told_codes := [f"{item} = {', '.join(map(str, codes))}" for item, codes in suspects.items() if codes]:
        warnings.append(warn("possible_missing", lang, codes="; ".join(told_codes)))
    if review.options.run_threshold and not review.settings["longest_run_items"]:
        warnings.append(warn("run_unchecked", lang))
    if review.durations is not None and (unread := int(review.durations.isna().sum())):
        warnings.append(warn("time_unreadable", lang, count=unread))
    return warnings


def limited(rows: list[Result]) -> Result:
    return {"total": len(rows), "truncated": len(rows) > ROW_LIMIT, "rows": rows[:ROW_LIMIT]}


def review_summary(review: Review, lang: str) -> Result:
    flags = localize_frame(review.flags, lang)
    scored = score_table(review, lang)
    return {
        "rows": len(review.survey.frame),
        "items": len(review.options.items),
        "row_numbers_refer_to": "spreadsheet_row" if review.survey.is_sheet else "record_number",
        "flag_counts": Counter(code for codes in review.flag_codes for code in codes),
        "flagged_rows": limited([
            {"row": row, "codes": codes, "reasons": reasons}
            for row, codes, reasons in zip(flags.iloc[:, 0], review.flag_codes, flags.iloc[:, 1])
        ]),
        "codebook_findings": limited([
            {"row": row, "column": item, "check": rule}
            for row, item, _, _, rule in review.findings.itertuples(index=False)
        ]),
        "scales": [
            dict(zip(("scale", "items", "complete_rows", "cronbach_alpha"), row))
            for row in review.scales.reliability.itertuples(index=False)
        ],
        "scale_scores": [
            {
                "scale": row["量表"], "variable": row["變數名稱"], "method": row["計分方式"],
                "scored_rows": row["有分數列數"], "unscored_rows": row["無分數列數"],
                "mean": row["平均數"], "sd": row["標準差"],
            }
            for row in scored.to_dict("records")
        ],
    }


# Commands


def inspect_command(args: argparse.Namespace) -> Result:
    _, record = open_record(args)
    survey, content, warnings = load(args, read_config(args.config, args.lang))
    columns = inspection.describe_columns(survey)
    if args.codebook_draft:
        write_new(args.codebook_draft, csv_export(inspection.draft_codebook(columns)), args.lang)
    return {
        "status": "ok",
        "source": {
            "name": survey.name,
            "sha256": hashlib.sha256(content).hexdigest(),
            "rows": len(survey.frame),
            "columns": len(survey.frame.columns),
            "text_encoding": survey.encoding,
        },
        "import_settings": asdict(survey.options),
        "columns": columns,
        "codebook_draft": args.codebook_draft,
        "guide_state": guides.state(record),
        "warnings": warnings + guide_warnings(record, None, args.lang),
    }


def validate_command(args: argparse.Namespace) -> Result:
    _, record = open_record(args)
    review, _, warnings, token = review_file(args)
    return {
        "status": "ok",
        "summary": review_summary(review, args.lang),
        "decisions": decisions(review, record, args.lang),
        "confirmation_token": token,
        "guide_state": guides.state(record),
        "settings": run_config(review),
        "warnings": warnings + guide_warnings(record, review, args.lang) + review_warnings(review, args.lang),
    }


def build_command(args: argparse.Namespace) -> Result:
    lang, target = args.lang, Path(args.out)
    check_target(target, lang)
    _, record = open_record(args)
    review, content, warnings, token = review_file(args)
    warnings += guide_warnings(record, review, lang) + review_warnings(review, lang)
    if open_guides := guides.not_done(record):
        warnings.append(warn("guides_not_done", lang, names=", ".join(open_guides)))
    agreed = decisions(review, record, lang)
    if args.confirm is None:
        return {
            "status": "needs_confirmation",
            "decisions": agreed,
            "confirmation_token": token,
            "guide_state": guides.state(record),
            "warnings": warnings,
        }
    if args.confirm != token:
        raise CommandError("stale_token", say("stale_token", lang), EXIT_CONFIRM)

    files = package_files(review, lang)
    files.update(guides.package_files(record, review.survey.name, lang))
    files["run_config.json"] = dump(run_config(review)).encode("utf-8")
    try:
        checked = add_verification(files, review)
    except VerificationError as exc:
        raise fail("verification_failed", lang, checks=str(exc)) from None
    listing = list_files(files, FILES)
    passed = {"passed": True, "checks": len(checked["checks"])}
    files["manifest.json"] = dump({
        "output_version": OUTPUT_VERSION,
        "tool": "survey-data-review",
        "tool_version": __version__,
        "source": {"name": review.survey.name, "sha256": hashlib.sha256(content).hexdigest()},
        "rows": len(review.survey.frame),
        "items": len(review.options.items),
        "rows_excluded": 0,
        "verification": passed,
        "confirmation_token": token,
        "guides": guide_summary(record),
        "guides_not_done": open_guides,
        "decisions": agreed,
        "warnings": warnings,
        "files": listing,
    }).encode("utf-8")
    write_folder(target, files)
    return {
        "status": "ok",
        "output": str(target),
        "verification": {**passed, "not_checked": checked["not_checked"]},
        "manifest": str(target / "manifest.json"),
        "summary": review_summary(review, lang),
        "files": [
            {key: entry[key] for key in ("path", "description", "contains_individual_answers")} for entry in listing
        ],
        "warnings": warnings,
    }


def as_packaged(survey: Survey, files: dict[str, bytes]) -> pd.DataFrame:
    """The source as the package's codebook reads it: 1,3 may be a number or two choices."""
    try:
        book = codebook.parse_codebook(files["questionnaire_codebook.csv"], list(survey.frame.columns))
    except (KeyError, Problem):
        # A lost or edited codebook is reported by the other checks.
        return survey.frame
    return Answers(survey, book).survey.frame


def verify_command(args: argparse.Namespace) -> Result:
    """Check a package again later, for example after it was copied or handed over."""
    lang, folder = args.lang, Path(args.package)
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        listed = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
        source_hash = manifest["source"]["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        raise fail("not_a_package", lang, path=args.package) from None
    files = {
        path.name: path.read_bytes() for path in folder.iterdir()
        if path.is_file() and path.name in listed
    }
    changed = sorted(
        name for name, known in listed.items()
        if name not in files or hashlib.sha256(files[name]).hexdigest() != known
    )
    extra = sorted(
        path.name for path in folder.iterdir() if path.name not in {*listed, "manifest.json"}
    )
    source = None
    if args.source:
        if hashlib.sha256(read_bytes(args.source, lang)).hexdigest() != source_hash:
            raise fail("other_source", lang)
        args.file = args.source
        source = as_packaged(load(args, read_config(str(folder / "run_config.json"), lang))[0], files)
    result = verification.verify(files, source)
    passed = bool(result["passed"]) and not changed
    return {
        "status": "ok" if passed else "failed", "passed": passed,
        "changed_or_missing_files": changed, "files_not_in_package": extra,
        "checks": result["checks"], "not_checked": result["not_checked"],
    }


def build_parser() -> Parser:
    parser = Parser(
        prog="survey-data-review",
        description="Review questionnaire exports and build analysis files. Prints JSON.",
        epilog="AI agents: start with guide FILE, which returns work instructions for you. "
        "Exit codes: 0 done, 1 input problem, 2 wrong usage, 3 the researcher must confirm. "
        "Output never quotes open-ended answers or whole responses.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    shared = import_arguments()
    rules = Parser(add_help=False)
    group = rules.add_argument_group("review")
    group.add_argument("--codebook", help="codebook CSV; its variables are the default items")
    group.add_argument("--item", dest="items", action="append", help="item to export; repeat for more")
    group.add_argument("--id-column", help="checked for repeats and never exported")
    group.add_argument("--rating-item", dest="rating_items", action="append", help="item checked for identical answers; repeat for more")
    group.add_argument("--missing-threshold", type=int, help="flag rows missing at least this percent (default 20)")
    group.add_argument("--answered-share", type=int, help="percent answered before judging identical answers (default 80)")
    group.add_argument("--run-threshold", type=int, help="flag this many identical answers in a row (default 0, off)")
    group.add_argument("--duration-column")
    group.add_argument("--start-column")
    group.add_argument("--end-column")
    group.add_argument("--score-method", choices=("mean", "sum"), help="how scales are scored (default mean)")
    group.add_argument("--score-min-answered", type=float, help="percent of items a mean score needs (default 100)")
    group.add_argument("--minimum-seconds", type=float, help="flag faster completions (default 0, off)")

    guide = commands.add_parser("guide", parents=[shared], help="AI agents start here: what to do with this file")
    guide.set_defaults(run=guide_command)
    look = commands.add_parser("quality", parents=[shared], help="guide 1: look for irregular answers and record your judgment")
    look.add_argument("--ai-level", choices=guides.AI_LEVELS, help="your own judgment")
    look.add_argument("--ai-assessment", metavar="TEXT", help="your reasoning, without quoting answers")
    look.add_argument("--report", metavar="MD", help="also write a report to this new file")
    look.add_argument("--redo", action="store_true", help="look again although a judgment is recorded")
    look.set_defaults(run=quality_command)
    model = commands.add_parser("model", parents=[shared], help="guide 3: infer the research model from item wording and design")
    model.add_argument("--propose", metavar="JSON", help="submit the model you infer, following the template")
    model.add_argument("--report", metavar="MD", help="also write a report to this new file")
    model.add_argument("--redo", action="store_true", help="propose again although the question is answered")
    model.set_defaults(run=model_command)
    answer = commands.add_parser("answer", parents=[shared], help="record what the researcher answered")
    answer.add_argument("--answered-by", choices=guides.ANSWERS, help="guide 1: did real people answer?")
    answer.add_argument("--note", help="the researcher's explanation")
    answer.add_argument("--question-source", choices=("check", "skip"), help="guide 2: check the academic source of the questions?")
    answer.add_argument("--sources-draft", metavar="CSV", help="write a source table to fill in to this new file")
    answer.add_argument("--sources", metavar="CSV", help="record the completed source table")
    answer.add_argument("--model", choices=models.ANSWERS, help="guide 3: what the researcher said about the model")
    answer.add_argument("--model-file", metavar="JSON", help="the model as the researcher corrected it")
    answer.set_defaults(run=answer_command)

    again = commands.add_parser("verify", help="check a finished package again")
    again.add_argument("package", help="folder written by build")
    again.add_argument("--source", help="also compare with the original data file")
    again.add_argument("--lang", choices=("zh", "en"), default="zh", help="language of messages")
    again.add_argument("--pretty", action="store_true", help="indent the JSON for people")
    again.set_defaults(
        run=verify_command, sheet=None, encoding=None, delimiter=None, header_row=None,
        header_rows=None, decimal_mark=None, thousands_mark=None,
    )
    inspect = commands.add_parser("inspect", parents=[shared], help="describe columns; optionally draft a codebook")
    inspect.add_argument("--codebook-draft", metavar="CSV", help="write a codebook draft to this new file")
    inspect.set_defaults(run=inspect_command)
    validate = commands.add_parser("validate", parents=[shared, rules], help="run every check without writing files")
    validate.set_defaults(run=validate_command)
    build = commands.add_parser("build", parents=[shared, rules], help="write the analysis package")
    build.add_argument("--out", required=True, help="new or empty folder")
    build.add_argument("--confirm", metavar="TOKEN", help="confirmation_token, once the researcher has approved the decisions")
    build.set_defaults(run=build_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build_parser, argv)


if __name__ == "__main__":
    raise SystemExit(main())
