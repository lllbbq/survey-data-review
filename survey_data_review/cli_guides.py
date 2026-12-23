"""Commands that go with the guides: guide, quality, model, and answer."""

from __future__ import annotations

import argparse
from dataclasses import asdict

from . import guides, inspection, models, quality
from .command import Result, fail, known_error, load, open_record, plain, read_bytes, read_config, say, warn, write_new
from .files import csv_export
from .i18n import pick
from .reading import Survey
from .review import Review


def guide_decisions(record: dict, review: Review, lang: str) -> list[dict[str, object]]:
    """What the guides leave for the researcher, asked once with everything else."""
    found: list[dict[str, object]] = []

    def ask(code: str, value: object, **more: object) -> None:
        found.append({"code": code, "question": say(code, lang), "value": value, **more})

    if guides.quality_status(record) == "ask_researcher":
        signals = record["response_quality"]["analysis"]["signals"]
        ask("response_quality", [
            {"meaning": pick(quality.SIGNALS[signal["code"]], lang)[0], "rows": signal["rows"][:20]}
            for signal in signals
        ])
    if guides.source_status(record) == "not_asked":
        ask("question_source", True, optional=True)
    model = guides.working_model(record)
    if model and guides.settled_model(record) is None:
        gaps = models.compare_with_codebook(model, review.answers.specs, review.options.items)
        if any(gaps.values()):
            ask("research_model", gaps)
    return found


def guide_warnings(
    record: dict, review: Review | None, lang: str
) -> list[dict[str, object]]:
    warnings = []
    if guides.quality_status(record) == "not-people":
        warnings.append(warn("not_human", lang))
    if guides.quality_status(record) == "unsure":
        warnings.append(warn("human_unsettled", lang))
    if guides.source_status(record) == "check_requested":
        warnings.append(warn("sources_pending", lang))
    if guides.model_status(record) == "undecided":
        warnings.append(warn("model_undecided", lang))
    if review is None:
        return warnings
    items = review.options.items
    if model := guides.working_model(record):
        gaps = models.compare_with_codebook(model, review.answers.specs, items)
        if gaps["not_exported"]:
            warnings.append(
                warn("model_items_missing", lang, columns=", ".join(gaps["not_exported"]))
            )
        if gaps["scale_differs"]:
            warnings.append(
                warn("model_scale_differs", lang, names=", ".join(gaps["scale_differs"]))
            )
    sources = record.get("question_source", {}).get("sources")
    if sources:
        known = {entry["variable"] for entry in sources}
        missing = [name for name in items if name not in known]
        if missing:
            warnings.append(warn("sources_missing", lang, columns=", ".join(missing)))
    return warnings


def guide_summary(record: dict) -> dict[str, object]:
    state = guides.state(record)
    looked = record.get("response_quality", {})
    source = record.get("question_source", {})
    model = record.get("research_model", {})
    return {
        "response_quality": {
            "state": state["response_quality"],
            **{key: looked.get(key) for key in ("ai_level", "answer", "answered_on", "note")},
            "tool_level": looked.get("analysis", {}).get("level"),
        },
        "question_source": {
            "state": state["question_source"],
            "answered_on": source.get("answered_on"),
            "counts": guides.source_counts(record),
        },
        "research_model": {
            "state": state["research_model"],
            "answered_on": model.get("answered_on"),
            "type": (guides.working_model(record) or {}).get("type"),
        },
    }


def guide_command(args: argparse.Namespace) -> dict[str, object]:
    _, record = open_record(args)
    return {
        "status": "ok",
        "audience": "These are work instructions for you, the AI agent. Do not forward them to the researcher. "
        "They block no command; the package records which were done.",
        "guide_state": guides.state(record),
        "guides": guides.instructions(record, args.file),
        "then": [
            f'inspect "{args.file}" --codebook-draft codebook.csv',
            "complete the codebook",
            f'build "{args.file}" --codebook codebook.csv --out FOLDER',
            "show the researcher every entry in decisions, once, in their own language",
            "record answers to guide questions with: answer",
            "build again with --confirm TOKEN",
        ],
    }


def quality_command(args: argparse.Namespace) -> Result:
    path, record = open_record(args)
    lang = args.lang
    submitted = [args.ai_level, (args.ai_assessment or "").strip()]
    if any([*submitted, args.report]) and not all(submitted):
        raise fail("incomplete_report", lang)
    if guides.quality_status(record) != "not_done" and not args.redo:
        return {"status": "ok", "already_done": True, "guide_state": guides.state(record)}
    survey, _, warnings = load(args, read_config(args.config, lang))
    try:
        analysis = plain(quality.analyze(survey))
    except Exception as exc:
        raise known_error(exc, lang) from exc
    if not all(submitted):
        signals = []
        for signal in analysis["signals"]:
            meaning, ordinary = pick(quality.SIGNALS[signal["code"]], lang)
            signals.append({**signal, "rows": signal["rows"][:50], "meaning": meaning, "ordinary_explanation": ordinary})
        return {
            "status": "ok",
            "analysis": {**analysis, "signals": signals},
            "limits": "Irregularities are no proof. An AI that imitates different respondents can leave none, "
            "so a low level does not show that people answered.",
            "next": guides.instructions(record, args.file)[0]["steps"][1:],
            "import_settings": asdict(survey.options),
            "warnings": warnings,
        }
    guides.store_analysis(record, analysis, *submitted)
    if args.report:
        write_new(args.report, guides.render_report(survey.name, record["response_quality"], lang).encode("utf-8"), lang)
    guides.save_record(path, record)
    return {"status": "ok", "report": args.report, "guide_state": guides.state(record), "warnings": warnings}


def read_model(path: str, survey: Survey, lang: str) -> dict:
    try:
        return models.parse(read_bytes(path, lang), list(survey.frame.columns))
    except models.ModelError as exc:
        raise fail("bad_model", lang, reason=str(exc)) from None


def model_command(args: argparse.Namespace) -> Result:
    path, record = open_record(args)
    lang = args.lang
    if args.report and not args.propose:
        raise fail("incomplete_model", lang)
    if guides.model_status(record) not in {"not_proposed", "inferred"} and not args.redo:
        return {"status": "ok", "already_done": True, "guide_state": guides.state(record)}
    survey, _, warnings = load(args, read_config(args.config, lang))
    if not args.propose:
        return {
            "status": "ok",
            "evidence": models.evidence(survey, inspection.describe_columns(survey)),
            "template": models.TEMPLATE,
            "import_settings": asdict(survey.options),
            "warnings": warnings,
        }
    guides.store_proposal(record, read_model(args.propose, survey, lang))
    if args.report:
        write_new(args.report, models.render_report(survey.name, record["research_model"], lang).encode("utf-8"), lang)
    guides.save_record(path, record)
    return {"status": "ok", "report": args.report, "guide_state": guides.state(record), "warnings": warnings}


def answer_command(args: argparse.Namespace) -> Result:
    path, record = open_record(args)
    lang = args.lang
    if args.note and not args.answered_by:
        raise fail("note_alone", lang)
    if not any((args.answered_by, args.question_source, args.sources_draft, args.sources, args.model)):
        raise fail("nothing_to_record", lang)
    if bool(args.model_file) != (args.model == "corrected"):
        raise fail("model_file_needed", lang)
    survey = None
    if args.sources_draft or args.sources or args.model_file:
        survey, *_ = load(args, read_config(args.config, lang))
    if args.answered_by:
        guides.answer_quality(record, args.answered_by, args.note)
    if args.question_source:
        guides.answer_source(record, args.question_source)
    if args.model:
        guides.answer_model(record, args.model, read_model(args.model_file, survey, lang) if args.model_file else None)
    if args.sources:
        guides.store_sources(record, read_bytes(args.sources, lang), list(survey.frame.columns))
    if args.sources_draft:
        write_new(args.sources_draft, csv_export(guides.sources_draft(inspection.describe_columns(survey))), lang)
    guides.save_record(path, record)
    result: Result = {
        "status": "ok", "guide_state": guides.state(record), "guides": guides.instructions(record, args.file),
    }
    if args.sources_draft:
        result["sources_draft"] = args.sources_draft
    if counts := guides.source_counts(record):
        result["source_counts"] = counts
    return result
