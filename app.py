"""Web pages: the data tools and, apart from them, questionnaire design."""

from __future__ import annotations

import streamlit as st

from web import data_page, design_page
from web.common import Page, dress, header, keep_values, start_at_top, stay_on_step


def change_language() -> None:
    stay_on_step()
    save_tables()


def save_tables() -> None:
    data_page.commit()
    design_page.commit()


def main() -> None:
    st.set_page_config(page_title="Survey Data Review", page_icon="◉", layout="wide")
    page = Page()
    keep_values()
    data = st.Page(lambda: data_page.show(page), title="Data", url_path="data", default=True)
    design = st.Page(lambda: design_page.show(page), title="Design", url_path="design")
    chosen = st.navigation([data, design], position="hidden")
    if st.session_state.get("_page") != chosen.url_path:
        # A table loses its edits when its page is left, unless they become its content.
        save_tables()
        st.session_state["_page"] = chosen.url_path
    dress(page)
    header(page, [(data, "處理資料"), (design, "設計問卷")], chosen, change_language)
    chosen.run()
    start_at_top()


if __name__ == "__main__":
    main()
