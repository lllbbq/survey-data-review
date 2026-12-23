"""Turn a questionnaire export into analysis files, by hand."""

from __future__ import annotations

import hashlib
import html
import math
from dataclasses import asdict

import pandas as pd
import streamlit as st

from survey_data_review import inspection
from survey_data_review.answers import FINDING_COLUMNS, Answers
from survey_data_review.checks import straightline_groups, suggest_rating_items
from survey_data_review.codebook import COLUMNS, parse_codebook, read_value_codes, shown
from survey_data_review.files import csv_export, zip_files
from survey_data_review.i18n import Message, Problem, localize_frame, told
from survey_data_review.package import VerificationError, add_verification, as_json, package_files
from survey_data_review.reading import (
    DELIMITERS, ENCODINGS, EXTENSIONS, SHEET_ENGINES, TEXT_FILES, THOUSANDS, ImportOptions, Survey, extension_of,
    list_sheets, read_survey,
)
from survey_data_review.report import report_html
from survey_data_review.review import Review, ReviewOptions, completion_times, review_answers, run_config
from survey_data_review.sample import sample_csv
from survey_data_review.variables import score_table
from web.common import Page, Steps, remember

STEPS = ("匯入", "題目設定", "檢查", "下載")
KINDS = {
    "numeric": "數值", "single_select": "單選", "multi_select": "多選",
    "categorical": "類別", "text": "開放文字", "date": "日期",
}
ROLES = {
    "id": "編號", "name": "姓名", "contact": "聯絡方式", "timestamp": "時間", "duration": "作答時間",
}
FLAGS = ("include", "reverse_scored", "required")
NUMBERS = ("min_value", "max_value")
BASIC = (
    "include", "variable", "content", "question_type", "min_value", "max_value",
    "missing_codes", "scale_name", "reverse_scored",
)
MORE = (
    "value_codes", "allowed_values", "multi_select_separator", "question_text", "short_name",
    "required", "attention_answer", "date_format",
)
MAP_SIZE = 1000
DELIMITER_NAMES = {
    "auto": "自動偵測", "comma": "逗號 ,", "tab": "定位點 Tab", "semicolon": "分號 ;", "pipe": "直線 |",
}
IMPORT_DEFAULTS = {
    "header-row": 1, "header-rows": 1, "encoding": "auto", "delimiter": "auto", "decimal-mark": ".", "thousands-mark": "none",
}
THOUSANDS_NAMES = {"none": "不使用", "comma": "逗號 ,", "period": "句點 .", "space": "空白"}


# Step 1: import


def import_settings(page: Page, name: str, content: bytes, digest: str) -> ImportOptions:
    options, extension, state = ImportOptions(), extension_of(name), st.session_state
    t = page.t
    sheets = list_sheets(name, content) if extension in SHEET_ENGINES else []
    if state.get("_imported") != (name, digest):
        # Settings belong to one file: two header rows would hide the first response of the next.
        state["_imported"] = (name, digest)
        state["sheet"] = sheets[0] if sheets else None
        for key, usual in IMPORT_DEFAULTS.items():
            state[key] = usual
    if extension in SHEET_ENGINES:
        if not sheets:
            raise Problem("這個試算表沒有可讀取的工作表。")
        options.sheet = st.selectbox(t("工作表"), sheets, key="sheet")
    first, second = st.columns(2)
    options.header_row = int(
        first.number_input(
            t("欄位名稱在第幾列"), 1, 1000, key="header-row",
            help=t("以試算表顯示的列號為準，空白列也要計入。"),
        )
    )
    options.header_rows = second.selectbox(
        t("欄位名稱佔幾列"), [1, 2], key="header-rows",
        help=t("SurveyMonkey 匯出檔通常有兩列欄名：題目一列、選項一列。"),
    )
    if extension in TEXT_FILES:
        options.encoding = first.selectbox(
            t("文字編碼"), ENCODINGS, key="encoding",
            format_func=lambda name: t("自動偵測") if name == "auto" else name.upper(),
        )
        options.delimiter = second.selectbox(
            t("欄位分隔符號"), list(DELIMITERS), format_func=lambda name: t(DELIMITER_NAMES[name]), key="delimiter",
        )
        options.decimal_mark = first.selectbox(t("小數點符號"), [".", ","], key="decimal-mark")
        options.thousands_mark = second.selectbox(
            t("千分位符號"), list(THOUSANDS), format_func=lambda name: t(THOUSANDS_NAMES[name]), key="thousands-mark"
        )
    return options


def take_upload() -> None:
    """Keep the file itself: the upload field is empty again after visiting another page."""
    given = st.session_state["survey-upload"]
    st.session_state["file"] = None if given is None else (given.name, given.getvalue())


def use_sample(lang: str) -> None:
    st.session_state["file"] = ("sample.csv", sample_csv(lang))


def import_step(page: Page, steps: Steps) -> tuple[Survey, str] | None:
    """Return the survey and a key that changes whenever its content could."""
    t = page.t
    st.title(t("把問卷原始檔變成可以分析的資料"))
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.file_uploader(
            t("問卷平台匯出的原始檔"), type=EXTENSIONS, key="survey-upload",
            on_change=take_upload,
        )
    file = st.session_state.get("file")
    with right:
        st.markdown(t("可讀取 CSV、Excel、SPSS、Stata、SAS 和 JSON。每一列應是一位受訪者。"))
        st.markdown(t("檔案只在執行本程式的電腦上處理。原始檔不會被修改，也不會自動刪除任何回覆。"))
        if file is None:
            st.button(t("用範例資料試試"), key="use-sample", on_click=use_sample, args=(page.lang,))
    if file is None:
        return None
    name, content = file
    digest = hashlib.sha256(content).hexdigest()

    result = st.container()
    with st.expander(t("內容不對？調整匯入設定"), key="import-settings"):
        try:
            options = import_settings(page, name, content, digest)
        except Exception as exc:
            result.error(t("無法讀取資料：{reason}", reason=page.reason(exc)))
            return None
    key = hashlib.sha256(repr((digest, name, options)).encode()).hexdigest()
    with result:
        try:
            survey: Survey = remember("survey", key, lambda: read_survey(name, content, options))
        except Exception as exc:
            st.error(t("無法讀取資料：{reason}", reason=page.reason(exc)))
            return None
        frame = survey.frame
        if frame.empty or not len(frame.columns):
            st.warning(t("檔案中沒有可檢查的資料列或欄位。"))
            return None
        st.subheader(
            t("{name}：{rows} 份回覆，{columns} 個欄位", name=f"\u2068{name}\u2069", rows=f"{len(frame):,}", columns=len(frame.columns))
        )
        if survey.second_header_likely:
            st.warning(
                t("第一筆資料看起來像第二列欄名。若是如此，請在匯入設定把「欄位名稱佔幾列」改為 2。")
            )
        st.caption(
            t("請確認下面前 5 筆的欄名和文字顯示正常。")
            + (" " + t("文字編碼：{encoding}", encoding=survey.encoding) if survey.encoding else "")
        )
        st.dataframe(frame.head(5).astype("string").fillna(""), width="stretch", hide_index=True, placeholder="")
        steps.button(1)
    return survey, key


# Step 2: what each column is


def make_table(columns: list[dict[str, object]]) -> pd.DataFrame:
    """One row per column, filled in with what the file itself shows."""
    draft = inspection.draft_codebook(columns).set_index("variable")
    rows = []
    for column in columns:
        name = str(column["name"])
        spec = draft.loc[name] if name in draft.index else {}
        rows.append(
            {
                "include": name in draft.index,
                "variable": name,
                "question_type": column["suggested_question_type"],
                **{field: str(spec.get(field, "")) for field in (*MORE, "missing_codes", "scale_name") if field != "required"},
                "min_value": math.nan, "max_value": math.nan,
                "reverse_scored": False, "required": False,
            }
        )
    return pd.DataFrame(rows)


def table_from_codebook(table: pd.DataFrame, codebook: pd.DataFrame) -> pd.DataFrame:
    table = table.copy()
    specs = {str(row["variable"]): row for _, row in codebook.iterrows()}
    table["include"] = table["variable"].isin(specs)
    for place, name in table["variable"].items():
        if name not in specs:
            continue
        for field in COLUMNS[1:]:
            value = specs[name][field]
            if field in NUMBERS:
                value = math.nan if value is None or pd.isna(value) else float(value)
            table.at[place, field] = bool(value) if field in FLAGS else value if field in NUMBERS else str(value or "")
    return table


def codebook_csv(table: pd.DataFrame, leave_out: str | None) -> bytes:
    chosen = table[table["include"] & table["variable"].ne(leave_out)]
    book = pd.DataFrame(index=chosen.index)
    for field in COLUMNS:
        values = chosen[field]
        if field in FLAGS:
            book[field] = values.map(lambda value: "true" if value is True or value == 1 else "")
        elif field in NUMBERS:
            book[field] = values.map(lambda value: "" if pd.isna(value) else shown(float(value)))
        else:
            book[field] = values.map(lambda value: "" if pd.isna(value) else str(value))
    return csv_export(book)


def contents(page: Page, columns: list[dict[str, object]]) -> list[str]:
    """What a column holds, in a few words. Text that only one person wrote never appears."""
    told = []
    for column in columns:
        role, span = str(column["suggested_role"]), column.get("range")
        answers = [
            str(entry["answer"]) for entry in column.get("categories", []) if not isinstance(entry["answer"], Message)
        ]
        if role in ROLES:
            told.append(page.t(ROLES[role]))
        elif span and span["minimum"] is not None:
            told.append(f"{shown(span['minimum'])}–{shown(span['maximum'])}")
        elif answers:
            told.append(", ".join(answers[:4]) + (" …" if len(answers) > 4 else ""))
        else:
            told.append(page.t("開放文字"))
    return told


def commit() -> None:
    """Make the edits so far the starting point of a fresh table."""
    state = st.session_state
    if "table-now" in state:
        state["table"] = state["table-now"]
        state["table-version"] = state.get("table-version", 0) + 1


def apply(changes: dict[str, dict[str, object]]) -> None:
    commit()
    table = st.session_state["table"].copy()
    for name, fields in changes.items():
        for field, value in fields.items():
            table.loc[table["variable"].eq(name), field] = value
    st.session_state["table"] = st.session_state["table-now"] = table


def suggestions(page: Page, columns: list[dict[str, object]], table: pd.DataFrame) -> None:
    """Offer what the file suggests. Nothing is applied before a person agrees."""
    t = page.t
    rows = table.set_index("variable")
    wordings: dict[str, list[str]] = {}
    points: dict[str, dict[str, object]] = {}
    codes: dict[str, list[str]] = {}
    for column in columns:
        name = str(column["name"])
        if not rows.at[name, "include"]:
            continue
        if (found := column.get("possible_value_codes")) and not rows.at[name, "value_codes"]:
            wordings.setdefault(found["value_codes"], []).append(name)
            points[found["value_codes"]] = found
        if (missing := column.get("possible_missing_codes")) and not rows.at[name, "missing_codes"]:
            codes.setdefault("|".join(map(str, missing)), []).append(name)
    if not wordings and not codes:
        return
    st.subheader(t("請先確認這些建議"))
    for text, names in wordings.items():
        with st.container(key=f"suggest-{hashlib.md5(text.encode()).hexdigest()[:8]}"):
            words, action = st.columns([3, 1], vertical_alignment="center")
            with words:
                st.markdown(t("這 {count} 題的答案是文字。要轉成這些分數嗎？", count=len(names)))
                if text == "#":
                    st.markdown(t("使用答案中寫的數字，例如「5점」是 5 分。"))
                else:
                    st.html(ladder(read_value_codes(text)))
                if others := points[text].get("other_possible_points"):
                    st.caption(
                        t("也可能是 {points} 點量尺。請對照原問卷，必要時在表格的「文字對應分數」改分數。", points=" / ".join(map(str, others)))
                    )
                st.caption(", ".join(names))
            top = points[text].get("points")
            fields = {"value_codes": text, "question_type": "numeric"}
            if top:
                fields |= {"min_value": 1.0, "max_value": float(top)}
            action.button(
                t("轉成分數"), key=f"apply-{text}", on_click=apply, args=(dict.fromkeys(names, fields),)
            )
    for text, names in codes.items():
        with st.container(key=f"absent-{hashlib.md5(text.encode()).hexdigest()[:8]}"):
            words, action = st.columns([3, 1], vertical_alignment="center")
            with words:
                st.markdown(t("{codes} 是否代表沒有作答？", codes="**" + text.replace("|", "**, **") + "**"))
                st.caption(", ".join(names))
            action.button(
                t("設為缺失"), key=f"blank-{text}", on_click=apply,
                args=({name: {"missing_codes": text} for name in names},),
            )


def ladder(codes: dict[str, float]) -> str:
    """The wording above its score, drawn like the answer row of a questionnaire."""
    steps: dict[float, list[str]] = {}
    for word, code in codes.items():
        steps.setdefault(code, []).append(word)
    cells = "".join(
        f"<li><i>{shown(code)}</i><span>{html.escape(' / '.join(words))}</span></li>"
        for code, words in sorted(steps.items())
    )
    return f'<ol class="ladder">{cells}</ol>'


def table_columns(page: Page) -> dict[str, object]:
    t, c = page.t, st.column_config
    return {
        "include": c.CheckboxColumn(t("匯出"), width=95),
        "variable": c.TextColumn(t("欄位"), disabled=True, width=170),
        "content": c.TextColumn(t("內容"), disabled=True, width=165),
        "question_type": c.SelectboxColumn(
            t("題型"), options=list(KINDS), format_func=lambda kind: t(KINDS[kind]), required=True, width=105,
        ),
        "min_value": c.NumberColumn(t("最小值"), width=102),
        "max_value": c.NumberColumn(t("最大值"), width=102),
        "missing_codes": c.TextColumn(t("缺失代碼"), help=t("代表沒有作答的值，多個用 | 分隔，例如 99|無回答。")),
        "scale_name": c.TextColumn(t("量表"), help=t("同一量表的題目填相同名稱，就會計算分數和信度。")),
        "reverse_scored": c.CheckboxColumn(
            t("反向題"), width=100, help=t("反向題需要最小值和最大值。原始答案會保留，另外產生轉向後的變數。")
        ),
        "value_codes": c.TextColumn(t("文字對應分數"), help=t("例如：不同意=1|普通=2|同意=3。填 # 表示使用答案中寫的數字。")),
        "allowed_values": c.TextColumn(t("允許的選項"), help=t("用 | 分隔。多選題會按這些選項拆成 0/1 變數。")),
        "multi_select_separator": c.TextColumn(t("多選分隔符號"), width="small"),
        "question_text": c.TextColumn(t("題目全文")),
        "short_name": c.TextColumn(t("變數短名稱"), help=t("英文字母開頭，只用英文字母、數字和底線。")),
        "required": c.CheckboxColumn(t("必答"), width="small"),
        "attention_answer": c.TextColumn(t("注意力檢測答案")),
        "date_format": c.TextColumn(t("日期格式"), help="%Y-%m-%d"),
    }


def items_step(
    page: Page, steps: Steps, survey: Survey, key: str
) -> tuple[pd.DataFrame, ReviewOptions, list[dict[str, object]]] | None:
    t, state = page.t, st.session_state
    columns = remember("columns", key, lambda: inspection.describe_columns(survey))
    if state.get("table-source") != key:
        state["table"] = state["table-now"] = make_table(columns)
        state["table-source"], state["table-version"] = key, state.get("table-version", 0) + 1
        state.pop("codebook-read", None)
    names = [str(column["name"]) for column in columns]

    st.title(t("確認每個欄位是什麼"))
    st.markdown(t("已按檔案內容填好草稿。量表、反向題和缺失代碼要由你決定。"))
    ids = [str(column["name"]) for column in columns if column["suggested_role"] == "id"]
    first, second = st.columns([1, 2], vertical_alignment="bottom")
    id_column = first.selectbox(
        t("受訪者編號欄位"), [None, *names], index=1 + names.index(ids[0]) if ids else 0,
        format_func=lambda value: t("沒有") if value is None else value,
        key=f"id-column-{key[:8]}", help=t("只用來檢查編號是否重複，不會匯出。"),
    )
    with second.popover(t("使用已有的題目字典")):
        given = st.file_uploader(
            t("題目字典（CSV）"), type=["csv"], key="survey-codebook-upload",
            help=t("可使用這裡或 AI 產生的題目字典。"),
        )
    if given is not None and state.get("codebook-read") != (given.file_id, key):
        try:
            book = parse_codebook(given.getvalue(), names)
            state["table"] = state["table-now"] = table_from_codebook(state["table-now"], book)
            state["table-version"] += 1
            state["codebook-read"] = (given.file_id, key)
        except Problem as exc:
            st.error(t("題目字典無法使用：{reason}", reason=page.reason(exc)))
            return None

    suggestions(page, columns, state["table-now"])
    more = st.toggle(t("顯示更多欄位"), key="more-columns", on_change=commit)
    table = state["table"].assign(content=contents(page, columns))
    order = [*BASIC, *(MORE if more else ())]
    edited = st.data_editor(
        table[[*BASIC, *MORE]], key=f"table-{state['table-version']}", hide_index=True, width="stretch",
        column_order=order, column_config=table_columns(page), num_rows="fixed", placeholder="",
        height=min(35 * (len(table) + 1) + 3, 635),
    )
    state["table-now"] = edited.drop(columns="content")
    raw = codebook_csv(state["table-now"], id_column)
    try:
        codebook = parse_codebook(raw, names)
    except Problem as exc:
        st.error(t("請修正表格：{reason}", reason=page.reason(exc)))
        return None
    if codebook.empty:
        st.info(t("請在「匯出」勾選至少一題。"))
        return None
    options = ReviewOptions(items=[str(name) for name in codebook["variable"]], id_column=id_column)
    if codebook["scale_name"].ne("").any():
        method, share = st.columns(2)
        options.score_method = method.segmented_control(
            t("量表分數"), ["mean", "sum"], default="mean", required=True, key="score-method",
            format_func=lambda value: t({"mean": "平均", "sum": "總分"}[value]),
        )
        if options.score_method == "mean":
            options.score_min_answered = float(
                share.slider(
                    t("至少回答多少比例才計分（%）"), 50, 100, 100, key="score-share",
                    help=t("100% 表示每題都要有答案。總分一定需要每題都有答案。"),
                )
            )
    steps.button(2)
    return codebook, options, columns


# Step 3: check


def check_settings(
    page: Page, answers: Answers, options: ReviewOptions, columns: list[dict[str, object]]
) -> pd.Series | None:
    """Thresholds, with starting values. Returns the completion times, if any."""
    t, frame, items = page.t, answers.survey.frame, options.items
    left, right = st.columns(2, gap="large")
    with left:
        options.missing_threshold = st.slider(
            t("缺失達多少比例時標記（%）"), 1, 100, 20, key="missing-threshold"
        )
        # Shown are the items that are checked unless a person chooses others.
        groups = straightline_groups(items, suggest_rating_items(answers.prepared, items), answers.specs)
        usual = [item for item in items if any(item in members for members in groups.values())]
        chosen = st.multiselect(
            t("用於檢查相同作答的量尺題"), items, default=usual,
            key="rating-items-" + hashlib.md5("|".join([*items, "", *usual]).encode()).hexdigest()[:8],
            help=t("少於 6 題時，真人也常選相同答案，因此預設不檢查。"),
        )
        # Left as they are, the page and the command line give the same result.
        options.rating_items = None if set(chosen) == set(usual) else chosen
        options.run_threshold = int(
            st.number_input(
                t("連續相同答案達幾題時標記（0 為不檢查）"), 0, 1000, 0, key="run-threshold",
                help=t("依問卷的題目順序計算。沒有改過上面的選擇時，會檢查所有量尺題。"),
            )
        )
    with right:
        source = st.selectbox(
            t("作答時間"), ["none", "duration", "timestamps"], key="duration-source",
            format_func=lambda value: t(
                {"none": "不檢查", "duration": "使用作答時長欄位", "timestamps": "使用開始與結束時間"}[value]
            ),
        )
        names = list(frame.columns)
        likely = [str(column["name"]) for column in columns if column["suggested_role"] == "duration"]
        if source == "duration":
            options.duration_column = st.selectbox(
                t("作答時長欄位"), names, index=names.index(likely[0]) if likely else None, key="duration-column"
            )
        elif source == "timestamps":
            options.start_column = st.selectbox(t("開始時間欄位"), names, index=None, key="start-column")
            options.end_column = st.selectbox(t("結束時間欄位"), names, index=None, key="end-column")
        durations = completion_times(frame, options)
        if durations is not None:
            readable = int(durations.notna().sum())
            st.caption(t("可讀取 {readable}/{total} 列的作答時間。", readable=f"{readable:,}", total=f"{len(frame):,}"))
            if readable:
                used = (options.duration_column, options.start_column, options.end_column)
                options.minimum_seconds = float(
                    st.number_input(
                        t("少於幾秒時標記"), 0.0, value=float(round(float(durations.median()) / 2)), step=1.0,
                        help=t("預設為中位數的一半，只是起點，請依問卷長度調整。"),
                        key="minimum-seconds-" + "|".join(map(str, used)),
                    )
                )
    return durations


def answer_sheet(page: Page, review: Review) -> str:
    """One bubble per response, in file order, so that clusters of flagged rows stand out."""
    rows = review.survey.row_numbers
    reasons = {row: told(reason, page.lang) for row, reason in zip(review.flags["資料列位置"], review.flags["待人工複核原因"])}
    size = math.ceil(len(rows) / MAP_SIZE)
    marks = []
    for start in range(0, len(rows), size):
        group = rows[start:start + size]
        hit = [row for row in group if row in reasons]
        if not hit:
            marks.append("<i></i>")
            continue
        note = page.t("第 {row} 列", row=", ".join(map(str, hit[:8]))) + (
            f": {reasons[hit[0]]}" if len(hit) == 1 else ""
        )
        marks.append(f'<i class="on" title="{html.escape(note, quote=True)}"></i>')
    label = page.t("{total} 份回覆中，有 {count} 份建議人工查看", total=f"{len(rows):,}", count=f"{len(reasons):,}")
    return f'<div class="sheet" role="img" aria-label="{html.escape(label, quote=True)}">{"".join(marks)}</div>'


def check_step(
    page: Page, steps: Steps, survey: Survey, key: str, codebook: pd.DataFrame, options: ReviewOptions,
    columns: list[dict[str, object]],
) -> Review | None:
    t = page.t
    result = st.container()
    with st.expander(t("調整檢查門檻"), key="check-settings"):
        given = (key, csv_export(codebook))
        answers: Answers = remember("answers", given, lambda: Answers(survey, codebook))
        durations = check_settings(page, answers, options, columns)
    signature = (*given, repr(asdict(options)))
    review: Review = remember("review", signature, lambda: review_answers(answers, options))
    with result:
        total, count = f"{len(survey.frame):,}", len(review.flags)
        if count:
            st.title(t("{total} 份回覆中，有 {count} 份建議人工查看", total=total, count=f"{count:,}"))
        else:
            st.title(t("{total} 份回覆都沒有觸發標記", total=total))
        st.markdown(t("標記只是提示，不代表回覆無效，也不會自動刪除。"))
        st.html(answer_sheet(page, review))
        st.caption(
            t("每個圓圈是一份回覆，按檔案順序排列；填滿的是建議查看的回覆。")
            if len(survey.frame) <= MAP_SIZE else
            t("每個圓圈代表 {count} 份回覆，按檔案順序排列；填滿表示其中有建議查看的回覆。", count=math.ceil(len(survey.frame) / MAP_SIZE))
        )
        if count:
            page.table(review.flags, **{t("待人工複核原因"): st.column_config.Column(width="large")})
            st.caption(
                t("列號與試算表開啟原始檔時相同。") if survey.is_sheet else t("列號是原始檔中的第幾筆資料。")
            )
            st.download_button(
                t("下載待查看清單"), csv_file(page, review.flags), "review_flags.csv", "text/csv", key="download-flags"
            )
        if options.run_threshold and not review.settings["longest_run_items"]:
            st.warning(t("沒有可檢查的量尺題，因此沒有檢查連續相同答案。"))
        if durations is not None and durations.isna().any():
            st.warning(t("有 {count} 列的作答時間無法讀取或為空白，未檢查這些列。", count=f"{int(durations.isna().sum()):,}"))

    if len(review.notices):
        st.subheader(t("這些題目的內容需要確認"))
        page.table(review.notices)
    if len(review.findings):
        st.subheader(t("不符合題目設定的答案"))
        st.caption(t("只列出位置和規則，不顯示答案內容。超出範圍或選項的答案會留在資料檔並計入平均數，只有量表分數不計入；若要留白，請把數值填入「缺失代碼」。"))
        page.table(review.findings[FINDING_COLUMNS])
    st.subheader(t("題目概況"))
    share = t("缺失比例 (%)")
    page.table(
        review.descriptive, **{share: st.column_config.ProgressColumn(share, format="%.1f", min_value=0, max_value=100)}
    )
    scores = score_table(review, page.lang)
    if len(review.scales.reliability) or len(review.scales.notes) or len(scores):
        st.subheader(t("量表"))
        if len(scores):
            page.table(scores)
        if len(review.scales.reliability):
            st.caption(t("Cronbach's alpha 是描述性指標，沒有通用的合格門檻。"))
            page.table(review.scales.reliability)
            page.table(review.scales.items)
        if len(review.scales.notes):
            page.table(review.scales.notes)
    steps.button(3)
    return review


def csv_file(page: Page, frame: pd.DataFrame) -> bytes:
    return csv_export(localize_frame(frame, page.lang))


# Step 4: download


def download_step(page: Page, review: Review) -> None:
    t = page.t
    st.title(t("下載分析資料包"))
    signature = (st.session_state["_review"][0], page.lang)
    main, side = st.columns([3, 2], gap="large")
    with main:
        st.markdown(t("所有檔案的數值相同，並會在下載前讀回重算一次。"))
        st.table(
            pd.DataFrame(
                [
                    ("SPSS", "analysis_data.sav"),
                    ("AMOS", "analysis_data_AMOS.csv"),
                    ("R", "analysis_data_R.csv, analysis_R.R"),
                    ("Python", "analysis_data_Python.csv, analysis_python.py"),
                    ("MATLAB", "analysis_data_MATLAB.csv, analysis_matlab.m"),
                    (t("報告"), "survey_data_report.html"),
                    (t("變數說明"), "variable_dictionary.csv"),
                ],
                columns=[t("用途"), t("檔案")],
            ).set_index(t("用途"))
        )
        agreed = st.checkbox(
            t("我知道資料包含有每位受訪者的答案，會按原始資料的要求保管"), key="consent"
        )
        if agreed:
            try:
                content = remember("package", signature, lambda: package(review, page.lang))
            except VerificationError as exc:
                st.error(t("資料包未通過自動驗證，因此不提供下載：{reason}", reason=str(exc)))
                return
            st.download_button(
                t("下載資料包（ZIP）"), content, "survey-analysis-package.zip", "application/zip",
                type="primary", key="download-package",
            )
    with side:
        st.subheader(t("單獨下載"))
        st.download_button(
            t("描述報告（HTML）"), remember("report", signature, lambda: report_html(review, page.lang)),
            "survey_data_report.html", "text/html",
            key="download-report", help=t("不含逐筆答案和開放題原文，可列印成 PDF。"),
        )
        st.download_button(
            t("題目字典（CSV）"), csv_export(review.codebook), "codebook.csv", "text/csv", key="download-codebook"
        )
        st.download_button(
            t("設定檔（JSON）"), as_json(run_config(review)),
            "run_config.json", "application/json", key="download-config",
        )
        st.caption(t("把原始檔、題目字典和設定檔交給 AI，就能用相同設定繼續處理。"))
    with st.expander(t("分析前請留意"), key="limits"):
        for item in (
            "描述統計和標記都不能證明答卷有效，也不會自動排除個案。",
            "請確認反向題、選項編碼、抽樣設計、權重與缺失值規則。",
            "多選題的空白答案會保留空白，因為檔案無法區分沒有作答和沒有選擇任何選項。",
            "本工具不選擇統計模型；AMOS 的路徑和估計設定請依研究設計決定。",
        ):
            st.markdown("- " + t(item))


def package(review: Review, lang: str) -> bytes:
    files = package_files(review, lang)
    files["run_config.json"] = as_json(run_config(review))
    add_verification(files, review)
    return zip_files(files)


def show(page: Page) -> None:
    steps = Steps(page, "data", STEPS)
    tabs = steps.tabs()
    with tabs[0]:
        read = import_step(page, steps)
    chosen = None
    with tabs[1]:
        if read is None:
            st.info(page.t("請先在第 1 步選擇檔案。"))
        else:
            chosen = items_step(page, steps, *read)
    review = None
    with tabs[2]:
        if chosen is None:
            st.info(page.t("請先完成前面的步驟。"))
        else:
            review = check_step(page, steps, *read, *chosen)
    with tabs[3]:
        if review is None:
            st.info(page.t("請先完成前面的步驟。"))
        else:
            download_step(page, review)
