"""Questionnaire design: a separate tool that happens to be installed together.

It uses the data tools for its codebook; the data tools never use or mention it.

The draft is one JSON file. Structural problems stop everything; content errors stop
the final build; warnings go to the researcher; hints ask for a second look.
"""

from __future__ import annotations

from ..i18n import pick
from .draft import LANGUAGES, TEMPLATE, DesignError, construct_of, minutes, parse, questions_of
from .rules import check, decisions, summary, tell
from .text import AGENT_RULES, CONSENT_REQUIRED, INTERVIEW, PRINCIPLES

__all__ = [
    "CONSENT_REQUIRED", "LANGUAGES", "TEMPLATE", "DesignError", "check", "construct_of", "decisions", "minutes", "parse",
    "questions_of", "start_guide", "summary", "tell",
]


def start_guide(lang: str, country: str | None = None) -> dict[str, object]:
    return {
        "ask_researcher": [
            {"id": code, "question": pick((zh, en), lang)} for code, zh, en in INTERVIEW
        ],
        "principles": [
            {
                "stage": stage,
                "advice": pick((zh, en), lang),
                "sources": [{"title": title, "url": url} for title, url in sources],
                **({"country": place} if place else {}),
            }
            for stage, zh, en, sources, place in PRINCIPLES
            if place is None or country is None or place == country
        ],
        "rules": [pick(rule, lang) for rule in AGENT_RULES],
        "template": TEMPLATE,
    }
