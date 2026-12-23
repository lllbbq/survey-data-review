"""What both pages share: language, style, steps, and values that survive a click."""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import streamlit as st

from survey_data_review.i18n import (
    LANGUAGES, RIGHT_TO_LEFT, Problem, localize_frame, match_language, translate,
)

WEB = Path(__file__).parent
# Buttons, uploads, and tables cannot be written back; everything else is kept.
NOT_KEPT = (
    "next-", "apply-", "blank-", "download-", "use-", "table-", "step-", "survey-upload", "survey-codebook-upload",
    "design-table-", "design-upload", "design-answers",
)


class Page:
    """The interface language and the few helpers that need it."""

    def __init__(self) -> None:
        state = st.session_state
        if "language" not in state:
            state["language"] = match_language(st.context.locale)
        self.lang: str = state["language"]

    def t(self, message: str, **values: object) -> str:
        return translate(message, self.lang, **values)

    def reason(self, error: Exception) -> str:
        return error.message.told(self.lang) if isinstance(error, Problem) else type(error).__name__

    def table(self, frame: pd.DataFrame, **config: object) -> None:
        shown = localize_frame(frame, self.lang)
        st.dataframe(shown, width="stretch", hide_index=True, placeholder="", column_config=config or None)


def remember(slot: str, key: object, make: Callable[[], object]) -> object:
    """Keep one result per slot, so that a click does not calculate everything again."""
    kept = st.session_state.get(f"_{slot}")
    if kept is None or kept[0] != key:
        kept = (key, make())
        st.session_state[f"_{slot}"] = kept
    return kept[1]


def keep_values() -> None:
    """Streamlit forgets the fields of a page that is not shown; writing them back prevents it."""
    state = st.session_state
    for key in list(state):
        if isinstance(key, str) and not key.startswith(("_", *NOT_KEPT)):
            state[key] = state[key]


@st.cache_data
def stylesheet() -> str:
    font = base64.b64encode((WEB / "barlow-condensed-600.woff2").read_bytes()).decode()
    return (WEB / "style.css").read_text(encoding="utf-8").replace("FONT_DATA", font)


def dress(page: Page) -> None:
    """Load the style, the reading direction, and the few words Streamlit cannot translate."""
    words = {
        "--word-browse": page.t("選擇檔案"),
        "--word-drop": page.t("或把檔案拖到這裡"),
    }
    texts = " ".join(f"{name}: {json.dumps(text, ensure_ascii=False)};" for name, text in words.items())
    # Each script has its own shapes for the same characters.
    fonts = {
        "zh": '"PingFang TC", "Microsoft JhengHei", "Noto Sans CJK TC", ',
        "zh-CN": '"PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", ',
        "ja": '"Hiragino Sans", "Yu Gothic UI", "Noto Sans CJK JP", ',
        "ko": '"Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans CJK KR", ',
    }
    texts += f' --text: {fonts.get(page.lang, "")}system-ui, "Segoe UI", "Noto Sans", sans-serif;'
    layout = " .stApp { direction: rtl; }" if page.lang in RIGHT_TO_LEFT else ""
    if page.lang == "ko":
        # Korean is read in whole words.
        layout = " .stApp { word-break: keep-all; }"
    st.html(f"<style>{stylesheet()} :root {{ {texts} }}{layout}</style>")


def header(page: Page, links: list[tuple[object, str]], here: object, change: Callable[[], None]) -> None:
    left, middle, right = st.columns([5, 4, 2], vertical_alignment="center", gap="medium")
    left.html(
        '<div class="brand"><span class="dots" aria-hidden="true"><i></i><i></i><i></i><i class="on"></i><i></i></span>'
        "<span>Survey Data Review</span></div>"
    )
    with middle.container(horizontal=True, horizontal_alignment="right", key="nav"):
        for number, (target, name) in enumerate(links):
            with st.container(key="nav-here" if target is here else f"nav-{number}", width="content"):
                st.page_link(target, label=page.t(name))
    right.selectbox(
        "Language", list(LANGUAGES), format_func=LANGUAGES.get, key="language",
        on_change=change, label_visibility="collapsed",
    )
    st.session_state["_language"] = page.lang


class Steps:
    """Numbered steps. All of them run, so nothing typed in one is lost in another."""

    def __init__(self, page: Page, slot: str, names: tuple[str, ...]) -> None:
        self.page, self.slot, self.names = page, slot, names
        st.session_state.setdefault("_steps", {})[slot] = names

    def key(self, lang: str) -> str:
        return f"step-{self.slot}-{lang}"

    def tabs(self) -> list:
        return st.tabs([self.page.t(name) for name in self.names], key=self.key(self.page.lang), on_change="rerun")

    def go(self, step: int) -> None:
        lang = st.session_state["language"]
        st.session_state[self.key(lang)] = translate(self.names[step], lang)
        st.session_state["_moved"] = st.session_state.get("_moves", 0) + 1

    def button(self, step: int) -> None:
        name = self.page.t(self.names[step])
        st.button(
            self.page.t("下一步：{step}", step=name), type="primary", key=f"next-{self.slot}-{step}",
            on_click=self.go, args=(step,),
        )


def start_at_top() -> None:
    """Show the heading of the next step; the button that leads there is at the bottom of the page."""
    moves = st.session_state.pop("_moved", None)
    if moves is None:
        return
    st.session_state["_moves"] = moves
    # The number makes each script a new one, because the browser runs the same one only once.
    st.html(
        f"<script>/* {moves} */ document.querySelector('[data-testid=stMain]')?.scrollTo(0, 0)</script>",
        unsafe_allow_javascript=True,
    )


def stay_on_step() -> None:
    """Keep the open step when the interface language changes."""
    state = st.session_state
    before, now = state.get("_language", "zh"), state["language"]
    for slot, names in state.get("_steps", {}).items():
        current = state.get(f"step-{slot}-{before}")
        told = [translate(name, before) for name in names]
        if current in told:
            state[f"step-{slot}-{now}"] = translate(names[told.index(current)], now)
