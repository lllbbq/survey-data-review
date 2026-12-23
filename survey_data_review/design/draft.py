"""Read a questionnaire draft into one fixed form, or say everything that must be repaired."""

from __future__ import annotations

import json
import math
import re

from .. import models
from .text import CONSENT_FIELDS, RESPONDENT

LANGUAGES = tuple(RESPONDENT)
TYPES = ("scale", "single", "multi", "number", "text", "date")
MODES = ("online", "paper", "interview")
ETHICS = ("approved", "exempt", "not_required", "pending", "unknown")
SOURCES = ("exact", "adapted", "translated", "self_made")
PERMISSIONS = ("obtained", "not_needed", "unknown")
# Rough seconds per question, only to warn about length. A pilot gives the real time.
SECONDS = {"scale": 8, "single": 10, "multi": 15, "number": 10, "date": 10, "text": 45}
READING_SECONDS = 60

TEMPLATE = {
    "title": "title that respondents see",
    "language": " | ".join(LANGUAGES),
    "study": {
        "purpose": "research question", "population": "who answers", "mode": " | ".join(MODES),
        "minors": False, "ethics": " | ".join(ETHICS), "country": "KR",
    },
    "consent": dict.fromkeys(CONSENT_FIELDS, "text that respondents read"),
    "scales": {"agree5": [{"code": 1, "label": "lowest"}, {"code": 5, "label": "highest"}]},
    "sections": [
        {
            "title": "neutral section title",
            "instructions": "optional",
            "questions": [
                {
                    "code": "TR1", "text": "question text", "type": "scale", "scale": "agree5",
                    "required": True, "reverse": False, "attention_answer": None,
                    "source": {
                        "match": " | ".join(SOURCES), "source_scale": "", "citation": "",
                        "source_url": "", "permission": " | ".join(PERMISSIONS), "note": "",
                    },
                },
                {
                    "code": "GENDER", "text": "question text", "type": "single or multi",
                    "options": [{"code": 1, "label": "option", "open": False}],
                    "sensitive": False, "show_if": {"question": "earlier code", "any_of": [1]},
                },
                {"code": "AGE", "text": "question text", "type": "number", "minimum": 19, "maximum": 99},
            ],
        }
    ],
    "model": {**models.TEMPLATE, "constructs": [
        {"name": "construct name", "role": " | ".join(models.ROLES), "items": ["TR1"]}
    ]},
    "closing": "optional thank-you text",
}
CODE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}")


class DesignError(ValueError):
    """The file is not a questionnaire draft at all."""


class _Reader:
    """Collect every structural problem, so a draft can be repaired in one pass."""

    def __init__(self) -> None:
        self.issues: list[dict[str, object]] = []

    def problem(self, where: str, code: str = "schema", **values: object) -> None:
        self.issues.append(
            {"severity": "error", "code": code, "where": where, "values": values, "structural": True}
        )

    def text(self, value: object, where: str, required: bool = True) -> str:
        if value is None and not required:
            return ""
        if not isinstance(value, str) or (required and not value.strip()):
            self.problem(where, expected="text")
            return ""
        return value.strip()

    def label(self, value: object, where: str) -> str:
        text = self.text(value, where)
        if "|" in text or text == "*":
            self.problem(where, expected="text without |")
        return text

    def choice(self, value: object, options: tuple[str, ...], where: str) -> str:
        if value not in options:
            self.problem(where, expected=" | ".join(options))
            return options[0]
        return str(value)

    def flag(self, value: object, where: str, default: bool) -> bool:
        if value is None:
            return default
        if not isinstance(value, bool):
            self.problem(where, expected="true | false")
            return default
        return value

    def number(self, value: object, where: str) -> float | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            self.problem(where, expected="number")
            return None
        return value

    def mapping(self, value: object, where: str, keys: tuple[str, ...]) -> dict:
        if not isinstance(value, dict):
            self.problem(where, expected="object")
            return {}
        extra = sorted(str(key) for key in set(value) - set(keys))
        if extra:
            self.problem(where, expected=f"no key {', '.join(extra)}; allowed: {', '.join(keys)}")
        return value

    def items(self, value: object, where: str, required: bool = True) -> list:
        if value is None and not required:
            return []
        if not isinstance(value, list) or (required and not value):
            self.problem(where, expected="list")
            return []
        return value

    def options(self, value: object, where: str) -> list[dict[str, object]]:
        options = []
        for number, entry in enumerate(self.items(value, where), start=1):
            place = f"{where}[{number}]"
            entry = self.mapping(entry, place, ("code", "label", "open"))
            code = entry.get("code")
            if isinstance(code, bool) or not isinstance(code, int):
                self.problem(f"{place}.code", expected="integer")
                continue
            options.append(
                {
                    "code": code,
                    "label": self.label(entry.get("label"), f"{place}.label"),
                    "open": self.flag(entry.get("open"), f"{place}.open", False),
                }
            )
        codes = [option["code"] for option in options]
        labels = [option["label"] for option in options]
        if options and len(options) < 2:
            self.problem(where, expected="at least 2 options")
        if len(set(codes)) != len(codes) or len(set(labels)) != len(labels):
            self.problem(where, expected="different codes and labels")
        return options


def _question(read: _Reader, raw: object, where: str, scales: dict) -> dict[str, object]:
    raw = read.mapping(
        raw, where,
        ("code", "text", "type", "scale", "options", "required", "reverse", "sensitive",
         "source", "show_if", "attention_answer", "minimum", "maximum"),
    )
    code = raw.get("code")
    if not isinstance(code, str) or not CODE.fullmatch(code):
        read.problem(f"{where}.code", expected="letters, digits, _ (starts with a letter)")
        code = where
    kind = read.choice(raw.get("type"), TYPES, f"{where}.type")
    question: dict[str, object] = {
        "code": code,
        "text": read.text(raw.get("text"), f"{where}.text"),
        "type": kind,
        "required": read.flag(raw.get("required"), f"{where}.required", kind != "text"),
        "reverse": read.flag(raw.get("reverse"), f"{where}.reverse", False),
        "sensitive": read.flag(raw.get("sensitive"), f"{where}.sensitive", False),
        "scale": None, "options": [], "minimum": None, "maximum": None,
        "attention_answer": None, "show_if": None, "source": None,
    }
    if kind == "scale":
        name = raw.get("scale")
        if not isinstance(name, str) or name not in scales:
            read.problem(f"{where}.scale", "unknown_scale", value=name)
        else:
            question["scale"], question["options"] = name, scales[name]
    elif kind in {"single", "multi"}:
        question["options"] = read.options(raw.get("options"), f"{where}.options")
    if kind == "number":
        low = read.number(raw.get("minimum"), f"{where}.minimum")
        high = read.number(raw.get("maximum"), f"{where}.maximum")
        if low is not None and high is not None and low > high:
            read.problem(where, expected="minimum <= maximum")
        question["minimum"], question["maximum"] = low, high
    elif raw.get("minimum") is not None or raw.get("maximum") is not None:
        read.problem(where, expected="minimum and maximum only for type number")
    if question["reverse"] and kind != "scale":
        read.problem(f"{where}.reverse", expected="reverse only for type scale")
    answer = raw.get("attention_answer")
    if answer is not None:
        if isinstance(answer, bool) or answer not in [option["code"] for option in question["options"]]:
            read.problem(f"{where}.attention_answer", expected="one of the option codes")
        question["attention_answer"] = answer
    source = raw.get("source")
    if source is not None:
        fields = ("match", "source_scale", "citation", "source_url", "permission", "note")
        source = read.mapping(source, f"{where}.source", fields)
        match = read.choice(source.get("match"), SOURCES, f"{where}.source.match")
        question["source"] = {
            "match": match,
            **{
                name: read.text(source.get(name), f"{where}.source.{name}", False)
                for name in ("source_scale", "citation", "source_url", "note")
            },
            "permission": read.choice(
                source.get("permission", "not_needed" if match == "self_made" else "unknown"),
                PERMISSIONS, f"{where}.source.permission",
            ),
        }
    return question


def _condition(read: _Reader, raw: object, where: str, earlier: dict) -> dict | None:
    if raw is None:
        return None
    raw = read.mapping(raw, where, ("question", "any_of"))
    asked = raw.get("question")
    target = earlier.get(asked) if isinstance(asked, str) else None
    codes = raw.get("any_of")
    known = {option["code"] for option in target["options"]} if target else set()
    if not known or not isinstance(codes, list) or not codes or not set(map(str, codes)) <= set(map(str, known)):
        read.problem(where, "bad_condition")
        return None
    return {"question": asked, "any_of": codes}


def parse(content: bytes) -> tuple[dict | None, list[dict[str, object]]]:
    """Return the draft in one fixed form, or None with everything that must be repaired."""
    try:
        raw = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise DesignError("JSON") from None
    if not isinstance(raw, dict):
        raise DesignError("JSON object")
    read = _Reader()
    raw = read.mapping(raw, "file", tuple(TEMPLATE))
    study = read.mapping(raw.get("study"), "study", tuple(TEMPLATE["study"]))
    minors = study.get("minors")
    if not isinstance(minors, bool):
        read.problem("study.minors", expected="true | false")
    consent = read.mapping(raw.get("consent"), "consent", CONSENT_FIELDS)
    raw_scales = raw.get("scales") or {}
    if not isinstance(raw_scales, dict):
        read.problem("scales", expected="object")
        raw_scales = {}
    scales = {
        str(name): read.options(options, f"scales.{name}") for name, options in raw_scales.items()
    }
    spec: dict[str, object] = {
        "title": read.text(raw.get("title"), "title"),
        "language": read.choice(raw.get("language"), LANGUAGES, "language"),
        "study": {
            "purpose": read.text(study.get("purpose"), "study.purpose"),
            "population": read.text(study.get("population"), "study.population"),
            "mode": read.choice(study.get("mode"), MODES, "study.mode"),
            "minors": bool(minors),
            "ethics": read.choice(study.get("ethics"), ETHICS, "study.ethics"),
            "country": read.text(study.get("country"), "study.country", False),
        },
        "consent": {
            name: read.text(consent.get(name), f"consent.{name}", False) for name in CONSENT_FIELDS
        },
        "scales": scales,
        "sections": [],
        "closing": read.text(raw.get("closing"), "closing", False),
    }
    earlier: dict[str, dict] = {}
    for number, section in enumerate(read.items(raw.get("sections"), "sections"), start=1):
        where = f"sections[{number}]"
        section = read.mapping(section, where, ("title", "instructions", "questions"))
        questions = []
        for position, entry in enumerate(
            read.items(section.get("questions"), f"{where}.questions"), start=1
        ):
            place = f"{where}.questions[{position}]"
            question = _question(read, entry, place, scales)
            condition = entry.get("show_if") if isinstance(entry, dict) else None
            question["show_if"] = _condition(read, condition, f"{place}.show_if", earlier)
            if question["code"] in earlier or question["code"] == "CONSENT":
                read.problem(f"{place}.code", "duplicate_code", value=question["code"])
            earlier[str(question["code"])] = question
            questions.append(question)
        spec["sections"].append(
            {
                "title": read.text(section.get("title"), f"{where}.title"),
                "instructions": read.text(section.get("instructions"), f"{where}.instructions", False),
                "questions": questions,
            }
        )
    model = raw.get("model")
    spec["model"] = None
    if model is not None:
        try:
            spec["model"] = models.parse(
                json.dumps(model, ensure_ascii=False).encode("utf-8"), list(earlier)
            )
        except models.ModelError as exc:
            read.problem("model", "bad_model", reason=str(exc))
    return (None if read.issues else spec), read.issues


def questions_of(spec: dict) -> list[dict]:
    return [question for section in spec["sections"] for question in section["questions"]]


def minutes(spec: dict) -> int:
    seconds = READING_SECONDS + sum(SECONDS[question["type"]] for question in questions_of(spec))
    return max(1, round(seconds / 60))


def construct_of(spec: dict) -> dict[str, str]:
    """Constructs that can be scored: at least two rating items."""
    found: dict[str, str] = {}
    kinds = {question["code"]: question["type"] for question in questions_of(spec)}
    for entry in (spec["model"] or {}).get("constructs", []):
        rated = [item for item in entry["items"] if kinds[item] == "scale"]
        if len(rated) >= 2:
            found.update(dict.fromkeys(rated, entry["name"]))
    return found
