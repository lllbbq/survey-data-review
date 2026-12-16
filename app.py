from __future__ import annotations

import io
import json
import math

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Survey Data Review", page_icon="🧭", layout="wide")

SAMPLE_CSV = """respondent_id,q1,q2,q3,q4,q5
S001,5,4,5,4,5
S002,1,1,1,1,1
S003,5,,4,,5
S004,2,3,2,4,3
S005,4,4,3,4,2
S006,3,3,3,3,3
S007,5,4,5,4,5
S004,1,2,3,4,5
S009,2,2,2,2,2
S010,5,4,3,2,1
"""


def load_table(
    file_name: str,
    file_bytes: bytes,
    sheet_name: str | None = None,
) -> tuple[pd.DataFrame, str | None]:
    """Read a CSV or one Excel worksheet; CSV encoding is detected by trying common formats."""
    if file_name.lower().endswith(".csv"):
        for encoding in ("utf-8-sig", "cp949", "euc-kr"):
            try:
                return pd.read_csv(io.BytesIO(file_bytes), encoding=encoding), encoding
            except UnicodeDecodeError:
                continue
            except pd.errors.ParserError as exc:
                raise ValueError(
                    "CSV 欄位格式不一致。請確認每一列的分隔符號與欄位數相同。"
                ) from exc
        raise ValueError("無法辨識 CSV 編碼。請另存為 UTF-8、CP949 或 EUC-KR 格式。")

    frame = pd.read_excel(
        io.BytesIO(file_bytes),
        sheet_name=sheet_name,
        engine="openpyxl",
    )
    return frame, None


def normalize_blank_cells(data: pd.DataFrame) -> pd.DataFrame:
    """Treat cells containing only whitespace as missing without changing numeric values."""
    cleaned = data.copy()
    for column in cleaned.columns:
        if pd.api.types.is_object_dtype(cleaned[column].dtype) or isinstance(
            cleaned[column].dtype, pd.StringDtype
        ):
            blank = cleaned[column].map(
                lambda value: isinstance(value, str) and not value.strip()
            )
            cleaned.loc[blank, column] = pd.NA
    return cleaned


def make_review_report(
    data: pd.DataFrame,
    item_columns: list[str],
    id_column: str | None,
    missing_threshold: int,
    minimum_answered_for_straightline: int,
) -> pd.DataFrame:
    """Return row positions and review reasons only; never include source answers."""
    items = data.loc[:, item_columns].reset_index(drop=True)
    answered = items.notna().sum(axis=1)
    missing_count = len(item_columns) - answered
    missing_percent = (missing_count / len(item_columns)) * 100
    same_answer = (items.nunique(axis=1, dropna=True) == 1) & (
        answered >= minimum_answered_for_straightline
    )

    complete = answered == len(item_columns)
    duplicate_response = pd.Series(False, index=items.index)
    if complete.any():
        duplicate_response.loc[complete] = items.loc[complete].duplicated(keep=False)

    duplicate_id = pd.Series(False, index=items.index)
    if id_column:
        normalized_id = (
            data[id_column]
            .reset_index(drop=True)
            .astype("string")
            .str.strip()
            .replace("", pd.NA)
        )
        has_id = normalized_id.notna()
        duplicate_id.loc[has_id] = normalized_id.loc[has_id].duplicated(keep=False)

    rows: list[dict[str, object]] = []
    for position in range(len(items)):
        flags: list[str] = []
        if missing_count.iloc[position] > 0 and missing_percent.iloc[position] >= missing_threshold:
            flags.append(f"缺失比例達 {missing_percent.iloc[position]:.0f}%")
        if same_answer.iloc[position]:
            flags.append("已回答題目均為相同答案")
        if duplicate_response.iloc[position]:
            flags.append("完整題目答案與其他列完全相同")
        if duplicate_id.iloc[position]:
            flags.append("受試者 ID 重複")

        if flags:
            rows.append(
                {
                    "資料列位置": position + 2,
                    "待人工複核原因": "；".join(flags),
                    "缺失比例 (%)": round(float(missing_percent.iloc[position]), 1),
                    "未回答題數": int(missing_count.iloc[position]),
                    "已回答題數": int(answered.iloc[position]),
                }
            )

    return pd.DataFrame(
        rows,
        columns=[
            "資料列位置",
            "待人工複核原因",
            "缺失比例 (%)",
            "未回答題數",
            "已回答題數",
        ],
    )


def make_variable_profile(
    data: pd.DataFrame,
    item_columns: list[str],
) -> pd.DataFrame:
    """Summarize selected item columns without exposing their answer values."""
    items = data.loc[:, item_columns]
    row_count = len(data)
    rows: list[dict[str, object]] = []

    for position, column in enumerate(item_columns):
        values = items.iloc[:, position].dropna()
        answer_count = len(values)
        frequencies = values.value_counts(dropna=True)
        most_common_share = (
            float(frequencies.iloc[0] / answer_count * 100)
            if answer_count
            else 0.0
        )
        missing_count = row_count - answer_count
        rows.append(
            {
                "題目欄位": column,
                "已回答": answer_count,
                "缺失": missing_count,
                "缺失比例 (%)": round(missing_count / row_count * 100, 1),
                "不同非缺失答案數": int(values.nunique(dropna=True)),
                "最常見答案比例 (%)": round(most_common_share, 1),
            }
        )

    return pd.DataFrame(
        rows,
        columns=[
            "題目欄位",
            "已回答",
            "缺失",
            "缺失比例 (%)",
            "不同非缺失答案數",
            "最常見答案比例 (%)",
        ],
    )


st.title("Survey Data Review")
st.caption("問卷資料的初步檢視工具：標記線索，保留研究者判斷。")
st.info(
    "檔案只在執行中的應用記憶體內處理；本工具不會自動刪除資料或判定答卷無效。"
    "請把每個標記當作複核線索，並依你的研究計畫與方法作決定。"
)
st.download_button(
    "下載合成範例資料（CSV）",
    data=SAMPLE_CSV.encode("utf-8-sig"),
    file_name="sample_survey.csv",
    mime="text/csv",
    help="僅含虛構作答，可用來試用各種複核標記。",
)
uploaded = st.file_uploader(
    "選擇問卷資料檔",
    type=["csv", "xlsx"],
    help="支援 CSV 與 XLSX。建議先移除姓名、電話等直接識別資訊。",
)

if uploaded is None:
    st.markdown(
        """
        **目前可檢查**

        - 題目缺失比例達到你設定的門檻
        - 多個題目出現完全相同的作答模式
        - 完整題目答案完全重複
        - 受試者 ID 重複（選填）

        開始前請先準備每列一位受試者、第一列為欄位名稱的 CSV 或 Excel 檔。
        """
    )
    st.stop()

file_bytes = uploaded.getvalue()
sheet_name: str | None = None
if uploaded.name.lower().endswith(".xlsx"):
    try:
        workbook = pd.ExcelFile(io.BytesIO(file_bytes), engine="openpyxl")
        if not workbook.sheet_names:
            st.error("這個 Excel 工作簿沒有可讀取的工作表。")
            st.stop()
        sheet_name = st.selectbox("選擇工作表", workbook.sheet_names)
    except Exception as exc:
        st.error(f"無法讀取 Excel 工作簿：{exc}")
        st.stop()

try:
    frame, detected_encoding = load_table(uploaded.name, file_bytes, sheet_name)
    frame = normalize_blank_cells(frame)
except Exception as exc:
    st.error(f"無法讀取資料：{exc}")
    st.stop()

if frame.empty or len(frame.columns) == 0:
    st.warning("檔案中沒有可檢查的資料列或欄位。")
    st.stop()

st.write(f"已載入 **{len(frame):,}** 列、**{len(frame.columns):,}** 個欄位。")
if detected_encoding:
    st.caption(f"CSV 編碼：{detected_encoding}")

with st.sidebar:
    st.header("檢查設定")
    id_choices = ["不檢查 ID", *list(frame.columns)]
    chosen_id = st.selectbox("受試者 ID 欄位（選填）", id_choices)
    id_column = None if chosen_id == "不檢查 ID" else chosen_id
    item_options = [column for column in frame.columns if column != id_column]
    item_columns = st.multiselect(
        "選擇要檢查的題目欄位",
        options=item_options,
        help="請只選問卷題目；不要選 ID、時間戳記或其他識別欄位。",
    )

    if len(item_columns) >= 3:
        missing_threshold = st.slider(
            "缺失比例標記門檻（%）",
            min_value=1,
            max_value=100,
            value=20,
        )
        default_minimum = min(len(item_columns), max(3, math.ceil(len(item_columns) * 0.8)))
        minimum_answered = st.slider(
            "判斷相同作答模式所需的最少已答題數",
            min_value=3,
            max_value=len(item_columns),
            value=default_minimum,
        )

if len(item_columns) < 3:
    st.warning("請在左側至少選擇 3 個題目欄位，再產生複核清單。")
    st.stop()

report = make_review_report(
    data=frame,
    item_columns=item_columns,
    id_column=id_column,
    missing_threshold=missing_threshold,
    minimum_answered_for_straightline=minimum_answered,
)
profile = make_variable_profile(frame, item_columns)

first_metric, second_metric, third_metric = st.columns(3)
first_metric.metric("資料列", f"{len(frame):,}")
second_metric.metric("標記待複核", f"{len(report):,}")
third_metric.metric("題目欄位", f"{len(item_columns):,}")

st.subheader("題目欄位概況")
st.caption(
    "以下只顯示彙總數字，不顯示作答內容。最常見答案比例是描述性統計，"
    "不代表該題或答卷有問題。"
)
st.dataframe(profile, use_container_width=True, hide_index=True)

st.subheader("待人工複核清單")
st.caption("列位置以第一列為欄位名稱計算；報告只列位置與原因，不含作答內容。")
if report.empty:
    st.success("依目前設定，沒有資料列觸發複核標記。這不代表資料已通過完整品質或效度檢驗。")
else:
    st.dataframe(report, use_container_width=True, hide_index=True)
    csv_bytes = report.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "下載複核清單（CSV）",
        data=csv_bytes,
        file_name="survey-data-review-flags.csv",
        mime="text/csv",
    )

settings = {
    "schema_version": 1,
    "input_format": "xlsx" if uploaded.name.lower().endswith(".xlsx") else "csv",
    "worksheet": sheet_name,
    "row_count": int(len(frame)),
    "item_columns": item_columns,
    "id_column": id_column,
    "missing_threshold_percent": int(missing_threshold),
    "minimum_answered_for_same_answer_pattern": int(minimum_answered),
    "flagged_row_count": int(len(report)),
    "automatic_exclusions": False,
}
settings_bytes = json.dumps(settings, ensure_ascii=False, indent=2).encode("utf-8")
st.download_button(
    "下載複核設定（JSON）",
    data=settings_bytes,
    file_name="survey-data-review-settings.json",
    mime="application/json",
    help="設定檔含欄位名稱與門檻，不含作答內容或受試者 ID 值。",
)

with st.expander("判讀限制"):
    st.markdown(
        """
        - 相同作答不必然代表低品質；量表設計、題目內容與受試者特徵都可能造成此模式。
        - 完全重複的題目答案只表示所選欄位相同，不能單獨證明是重複受試者。
        - ID 重複、缺失比例與列位置標記都需要依資料蒐集流程複核。
        - 本工具不計算信度、效度或樣本排除決策，也不會修改原始資料。
        """
    )

