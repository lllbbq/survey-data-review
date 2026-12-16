from __future__ import annotations

import csv
import html
import io
import json
import math
import re
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st
from charset_normalizer import from_bytes
from survey_schema import (
    CODEBOOK_TEMPLATE,
    apply_codebook_missing_codes,
    make_codebook_findings,
    make_scale_diagnostics,
    parse_codebook,
)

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

SUPPORTED_EXTENSIONS = [
    "csv", "tsv", "txt", "xlsx", "xlsm", "xls", "xlsb", "ods",
    "sav", "zsav", "por", "dta", "sas7bdat", "xpt", "json", "jsonl",
]
DELIMITED_EXTENSIONS = {"csv", "tsv", "txt"}
ENCODING_OPTIONS = [
    "自動偵測", "UTF-8", "UTF-8-SIG", "UTF-16", "CP949", "EUC-KR",
    "GB18030", "Big5", "Shift-JIS", "Windows-1252", "Latin-1",
]
DELIMITER_OPTIONS = ["自動偵測", "逗號 ,", "定位點 Tab", "分號 ;", "直線 |"]
THOUSANDS_OPTIONS = ["不使用", "逗號 ,", "句點 .", "空白"]
DELIMITER_VALUES = {
    "逗號 ,": ",",
    "定位點 Tab": "\t",
    "分號 ;": ";",
    "直線 |": "|",
}
ENCODING_CODECS = {
    "UTF-8": "utf-8",
    "UTF-8-SIG": "utf-8-sig",
    "UTF-16": "utf-16",
    "CP949": "cp949",
    "EUC-KR": "euc-kr",
    "GB18030": "gb18030",
    "Big5": "big5",
    "Shift-JIS": "shift_jis",
    "Windows-1252": "cp1252",
    "Latin-1": "latin-1",
}
EXCEL_ENGINES = {
    ".xlsx": "openpyxl",
    ".xlsm": "openpyxl",
    ".xls": "xlrd",
    ".xlsb": "pyxlsb",
    ".ods": "odf",
}


def _delimited_text(
    file_bytes: bytes,
    extension: str,
    encoding_choice: str,
    delimiter_choice: str,
    header_row: int,
    decimal_mark: str,
    thousands_mark: str | None,
) -> tuple[pd.DataFrame, str]:
    candidates: list[str] = []
    if encoding_choice != "自動偵測":
        candidates.append(ENCODING_CODECS.get(encoding_choice, encoding_choice))
    else:
        best = from_bytes(file_bytes).best()
        if best and best.encoding:
            candidates.append(best.encoding)
        candidates.extend(
            [
                "utf_8_sig", "utf_8", "utf_16", "cp949", "euc_kr",
                "gb18030", "big5", "shift_jis", "cp1252",
            ]
        )
    candidates = list(dict.fromkeys(candidates))
    delimiter = DELIMITER_VALUES.get(delimiter_choice)
    if delimiter_choice == "自動偵測":
        delimiter = "\t" if extension == ".tsv" else None

    last_decode_error: UnicodeDecodeError | None = None
    for encoding in candidates:
        try:
            text = file_bytes.decode(encoding)
        except (UnicodeDecodeError, LookupError) as exc:
            if isinstance(exc, UnicodeDecodeError):
                last_decode_error = exc
            continue

        chosen_delimiter = delimiter
        if chosen_delimiter is None:
            try:
                chosen_delimiter = csv.Sniffer().sniff(
                    text[:100_000], delimiters=",\t;|"
                ).delimiter
            except csv.Error:
                chosen_delimiter = ","
        try:
            frame = pd.read_csv(
                io.StringIO(text),
                sep=chosen_delimiter,
                header=header_row - 1,
                dtype="string",
                engine="python",
                keep_default_na=False,
                na_values=[""],
                on_bad_lines="error",
            )
            frame = _infer_safe_numeric_columns(frame, decimal_mark, thousands_mark)
            return frame, encoding
        except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
            raise ValueError(
                "文字檔欄位格式不一致。請確認分隔符號，或在左側手動指定分隔符號。"
            ) from exc

    if last_decode_error is not None:
        raise ValueError(
            "無法解碼這個文字檔。請在左側選擇正確編碼，或先另存為 UTF-8。"
        ) from last_decode_error
    raise ValueError("無法辨識這個文字檔的編碼。")


def _infer_safe_numeric_columns(
    frame: pd.DataFrame,
    decimal_mark: str = ".",
    thousands_mark: str | None = None,
) -> pd.DataFrame:
    """Infer numeric response columns without stripping code-like leading zeroes."""
    converted = frame.copy()
    if thousands_mark == decimal_mark:
        thousands_mark = None
    for column in converted.columns:
        series = converted[column]
        if not (
            pd.api.types.is_object_dtype(series.dtype)
            or isinstance(series.dtype, pd.StringDtype)
        ):
            continue
        raw = series.astype("string").str.strip()
        present = raw.notna() & raw.ne("")
        tokens = raw.loc[present]
        if tokens.empty:
            continue
        normalized = tokens
        if thousands_mark:
            normalized = normalized.str.replace(thousands_mark, "", regex=False)
        if decimal_mark != ".":
            normalized = normalized.str.replace(decimal_mark, ".", regex=False)
        numbers = pd.to_numeric(normalized, errors="coerce")
        has_leading_zero_code = tokens.str.match(r"^[+-]?0\d+$").any()
        has_long_integer_code = tokens.str.match(r"^[+-]?\d{16,}$").any()
        if numbers.notna().all() and not has_leading_zero_code and not has_long_integer_code:
            cleaned = raw
            if thousands_mark:
                cleaned = cleaned.str.replace(thousands_mark, "", regex=False)
            if decimal_mark != ".":
                cleaned = cleaned.str.replace(decimal_mark, ".", regex=False)
            converted[column] = pd.to_numeric(cleaned, errors="coerce")
    return converted


def load_table(
    file_name: str,
    file_bytes: bytes,
    sheet_name: str | None = None,
    encoding_choice: str = "自動偵測",
    delimiter_choice: str = "自動偵測",
    header_row: int = 1,
    decimal_mark: str = ".",
    thousands_mark: str | None = None,
) -> tuple[pd.DataFrame, str | None, dict[str, str]]:
    """Load common survey exports from memory and retain statistical-file labels."""
    extension = Path(file_name).suffix.lower()
    metadata_labels: dict[str, str] = {}

    if extension in {f".{item}" for item in DELIMITED_EXTENSIONS}:
        frame, encoding = _delimited_text(
            file_bytes,
            extension,
            encoding_choice,
            delimiter_choice,
            header_row,
            decimal_mark,
            thousands_mark,
        )
        return frame, encoding, metadata_labels

    if extension in EXCEL_ENGINES:
        try:
            frame = pd.read_excel(
                io.BytesIO(file_bytes),
                sheet_name=sheet_name,
                engine=EXCEL_ENGINES[extension],
                header=header_row - 1,
            )
        except ImportError as exc:
            raise ValueError(
                f"讀取 {extension} 需要額外套件；請依 requirements.txt 安裝相依套件。"
            ) from exc
        return frame, None, metadata_labels

    if extension in {".json", ".jsonl"}:
        try:
            frame = pd.read_json(
                io.BytesIO(file_bytes),
                lines=extension == ".jsonl",
                encoding="utf-8",
            )
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError(
                "無法讀取 JSON。請使用 UTF-8 編碼，並確認內容是表格列或 JSON Lines。"
            ) from exc
        return frame, "utf-8", metadata_labels

    reader_names = {
        ".sav": "read_sav",
        ".zsav": "read_sav",
        ".por": "read_por",
        ".dta": "read_dta",
        ".sas7bdat": "read_sas7bdat",
        ".xpt": "read_xport",
    }
    if extension in reader_names:
        try:
            import pyreadstat
        except ImportError as exc:
            raise ValueError(
                "讀取 SPSS、Stata 或 SAS 檔需要 pyreadstat；請依 requirements.txt 安裝。"
            ) from exc
        reader = getattr(pyreadstat, reader_names[extension])
        try:
            frame, metadata = reader(io.BytesIO(file_bytes))
        except Exception as exc:
            raise ValueError(
                f"無法讀取 {extension} 統計資料檔；請確認檔案未損壞或設有密碼。"
            ) from exc
        labels = getattr(metadata, "column_names_to_labels", {}) or {}
        metadata_labels = {
            str(name): str(label)
            for name, label in labels.items()
            if label is not None and str(label).strip()
        }
        if not metadata_labels:
            names = getattr(metadata, "column_names", []) or []
            labels = getattr(metadata, "column_labels", []) or []
            metadata_labels = {
                str(name): str(label)
                for name, label in zip(names, labels)
                if label is not None and str(label).strip()
            }
        return frame, None, metadata_labels

    raise ValueError(f"尚未支援 {extension or '無副檔名'} 格式。")


def list_sheets(file_name: str, file_bytes: bytes) -> list[str]:
    extension = Path(file_name).suffix.lower()
    if extension not in EXCEL_ENGINES:
        return []
    return pd.ExcelFile(
        io.BytesIO(file_bytes), engine=EXCEL_ENGINES[extension]
    ).sheet_names


def normalize_blank_cells(data: pd.DataFrame) -> pd.DataFrame:
    """Treat cells containing only whitespace as missing without changing answers."""
    cleaned = data.copy()
    for column in cleaned.columns:
        if (
            pd.api.types.is_object_dtype(cleaned[column].dtype)
            or isinstance(cleaned[column].dtype, pd.StringDtype)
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
    header_row: int = 1,
    codebook_findings: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return row positions and review reasons only; never include source answers."""
    items = data.loc[:, item_columns].reset_index(drop=True)
    answered = items.notna().sum(axis=1)
    missing_count = len(item_columns) - answered
    missing_percent = (missing_count / len(item_columns)) * 100
    if len(item_columns) >= 3:
        same_answer = (items.nunique(axis=1, dropna=True) == 1) & (
            answered >= minimum_answered_for_straightline
        )
    else:
        same_answer = pd.Series(False, index=items.index)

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
    codebook_reasons: dict[int, list[str]] = {}
    if codebook_findings is not None and not codebook_findings.empty:
        for _, finding in codebook_findings.iterrows():
            row_number = int(finding["資料列位置"])
            description = f"{finding['題目欄位']}（{finding['檢查項目']}）"
            codebook_reasons.setdefault(row_number, []).append(description)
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
        row_number = position + header_row + 1
        if row_number in codebook_reasons:
            flags.append("題目規格待複核：" + "、".join(codebook_reasons[row_number]))
        if flags:
            rows.append(
                {
                    "資料列位置": row_number,
                    "待人工複核原因": "；".join(flags),
                    "缺失比例 (%)": round(float(missing_percent.iloc[position]), 1),
                    "未回答題數": int(missing_count.iloc[position]),
                    "已回答題數": int(answered.iloc[position]),
                }
            )
    return pd.DataFrame(
        rows,
        columns=[
            "資料列位置", "待人工複核原因", "缺失比例 (%)", "未回答題數", "已回答題數"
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
            float(frequencies.iloc[0] / answer_count * 100) if answer_count else 0.0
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
            "題目欄位", "已回答", "缺失", "缺失比例 (%)",
            "不同非缺失答案數", "最常見答案比例 (%)",
        ],
    )


def make_descriptive_tables(
    data: pd.DataFrame,
    item_columns: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build full descriptive rows and non-numeric response frequencies."""
    summary_rows: list[dict[str, object]] = []
    frequency_rows: list[dict[str, object]] = []
    row_count = len(data)
    for position, column in enumerate(item_columns):
        values = data.iloc[:, data.columns.get_loc(column)]
        is_numeric = (
            pd.api.types.is_numeric_dtype(values.dtype)
            and not pd.api.types.is_bool_dtype(values.dtype)
        )
        missing = values.isna()
        answered = values.loc[~missing]
        row: dict[str, object] = {
            "題目欄位": str(column),
            "型態": "數值" if is_numeric else "文字／類別",
            "已回答": int(answered.shape[0]),
            "缺失": int(missing.sum()),
            "缺失比例 (%)": round(float(missing.mean() * 100), 2) if row_count else 0.0,
            "平均數": None,
            "標準差": None,
            "中位數": None,
            "最小值": None,
            "最大值": None,
        }
        if is_numeric:
            numeric = pd.to_numeric(answered, errors="coerce").dropna()
            row.update(
                {
                    "已回答": int(len(numeric)),
                    "缺失": int(row_count - len(numeric)),
                    "缺失比例 (%)": round(
                        float((row_count - len(numeric)) / row_count * 100), 2
                    ) if row_count else 0.0,
                    "平均數": float(numeric.mean()) if len(numeric) else None,
                    "標準差": float(numeric.std(ddof=1)) if len(numeric) > 1 else None,
                    "中位數": float(numeric.median()) if len(numeric) else None,
                    "最小值": float(numeric.min()) if len(numeric) else None,
                    "最大值": float(numeric.max()) if len(numeric) else None,
                }
            )
            if numeric.nunique(dropna=True) <= 30:
                counts = numeric.value_counts(dropna=True).sort_index()
                total = int(counts.sum())
                for value, count in counts.items():
                    frequency_rows.append(
                        {
                            "題目欄位": str(column),
                            "答案類別": str(value),
                            "次數": int(count),
                            "比例 (%)": round(float(count / total * 100), 2)
                            if total
                            else 0.0,
                        }
                    )
        else:
            response_text = answered.astype("string")
            counts = response_text.value_counts(dropna=True)
            total = int(counts.sum())
            for value, count in counts.items():
                frequency_rows.append(
                    {
                        "題目欄位": str(column),
                        "答案類別": str(value),
                        "次數": int(count),
                        "比例 (%)": round(float(count / total * 100), 2) if total else 0.0,
                    }
                )
        summary_rows.append(row)
    summary_columns = [
        "題目欄位", "型態", "已回答", "缺失", "缺失比例 (%)",
        "平均數", "標準差", "中位數", "最小值", "最大值",
    ]
    frequency_columns = ["題目欄位", "答案類別", "次數", "比例 (%)"]
    return (
        pd.DataFrame(summary_rows, columns=summary_columns),
        pd.DataFrame(frequency_rows, columns=frequency_columns),
    )


def make_html_report(
    input_name: str,
    data: pd.DataFrame,
    profile: pd.DataFrame,
    descriptive: pd.DataFrame,
    frequencies: pd.DataFrame,
    review_report: pd.DataFrame,
    settings: dict[str, object],
    codebook_findings: pd.DataFrame | None = None,
    scale_summary: pd.DataFrame | None = None,
    item_diagnostics: pd.DataFrame | None = None,
    codebook: pd.DataFrame | None = None,
) -> bytes:
    """Render a portable HTML report without embedding individual response rows."""
    def render_table(frame: pd.DataFrame) -> str:
        if frame.empty:
            return "<p>目前沒有可列出的項目。</p>"
        return frame.to_html(index=False, border=0, escape=True, classes="data-table")

    flags_section = (
        render_table(review_report)
        if not review_report.empty
        else "<p>依目前設定，沒有資料列觸發複核標記。</p>"
    )
    codebook_findings_section = (
        render_table(codebook_findings)
        if codebook_findings is not None and not codebook_findings.empty
        else "<p>沒有題目字典規則觸發複核；未套用的欄位不在此檢查範圍。</p>"
    )
    scale_section = (
        render_table(scale_summary)
        if scale_summary is not None and not scale_summary.empty
        else "<p>未提供至少兩題的數值量表設定。</p>"
    )
    item_section = (
        render_table(item_diagnostics)
        if item_diagnostics is not None and not item_diagnostics.empty
        else "<p>沒有可計算的量表題目診斷。</p>"
    )
    codebook_spec_section = (
        render_table(codebook)
        if codebook is not None and not codebook.empty
        else "<p>本次分析未套用題目字典。</p>"
    )
    settings_text = html.escape(json.dumps(settings, ensure_ascii=False, indent=2))
    title = html.escape(Path(input_name).name)
    page = f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>問卷資料描述報告</title>
<style>
body {{ font-family: system-ui, sans-serif; color: #182230; margin: 2rem auto; padding: 0 1rem; max-width: 1100px; line-height: 1.55; }}
h1, h2 {{ color: #124a72; }}
.note {{ background: #fff7e6; border-left: 4px solid #d89100; padding: .8rem 1rem; }}
.data-table {{ border-collapse: collapse; width: 100%; margin: 1rem 0 2rem; font-size: .92rem; }}
.data-table th, .data-table td {{ border: 1px solid #d8dee8; padding: .5rem; text-align: left; }}
.data-table th {{ background: #edf3f8; }}
pre {{ white-space: pre-wrap; background: #f4f6f8; padding: 1rem; }}
@media print {{ body {{ max-width: none; }} }}
</style>
</head>
<body>
<h1>問卷資料描述報告</h1>
<p><strong>輸入檔：</strong>{title}<br>
<strong>資料列：</strong>{len(data):,}<br>
<strong>題目欄位：</strong>{len(profile):,}<br>
<strong>待人工複核列：</strong>{len(review_report):,}</p>
<div class="note">此報告呈現描述性統計與複核線索，不判定答卷效度、不自動排除個案，也不取代研究者的資料分析計畫。</div>
<h2>題目缺失與作答概況</h2>
{render_table(profile)}
<h2>描述統計</h2>
{render_table(descriptive)}
<h2>非數值答案類別次數</h2>
{render_table(frequencies)}
<h2>待人工複核清單</h2>
{flags_section}
<h2>題目字典檢查明細</h2>
{codebook_findings_section}
<h2>本次題目字典設定</h2>
{codebook_spec_section}
<h2>量表信度摘要</h2>
<p>Cronbach's alpha 僅為描述性診斷，受題數、樣本與量尺設定影響；沒有通用門檻可單獨判定量表品質。</p>
{scale_section}
<h2>量表題目診斷</h2>
{item_section}
<h2>重現設定</h2>
<pre>{settings_text}</pre>
<h2>判讀提醒</h2>
<ul>
<li>相同作答可能合理；缺失與重複標記都需要配合問卷及資料蒐集流程複核。</li>
<li>匯入後請核對反向題、量尺編碼、缺失值定義、權重及抽樣設計。</li>
<li>此報告不包含逐筆答案；分析套件中的 CSV 會包含所選題目的逐筆答案。</li>
</ul>
</body>
</html>"""
    return page.encode("utf-8")


def _r_string(values: list[str]) -> str:
    return "c(" + ", ".join(json.dumps(value, ensure_ascii=False) for value in values) + ")"


def _spss_label(value: str) -> str:
    safe = re.sub(r"[\r\n\t]+", " ", str(value))
    return "'" + safe.replace("'", "''") + "'"


def _make_python_script(numeric_names: list[str]) -> str:
    return f'''"""Descriptive survey summaries for analysis_data_Python.csv.
Run with: python analysis_python.py
"""
from pathlib import Path
import pandas as pd

folder = Path(__file__).resolve().parent
data_path = folder / "analysis_data_Python.csv"
numeric_names = {numeric_names!r}
data = pd.read_csv(data_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)

summary_rows = []
frequency_rows = []
for name in data.columns:
    raw = data[name].astype("string")
    missing = raw.isna() | raw.str.strip().eq("")
    valid = raw[~missing]
    row = {{
        "variable": name,
        "n": int((~missing).sum()),
        "missing": int(missing.sum()),
        "missing_percent": round(float(missing.mean() * 100), 2) if len(raw) else 0.0,
        "mean": None,
        "sd": None,
        "median": None,
        "minimum": None,
        "maximum": None,
    }}
    if name in numeric_names:
        numeric = pd.to_numeric(raw.mask(missing), errors="coerce").dropna()
        row.update({{
            "n": int(len(numeric)),
            "missing": int(len(raw) - len(numeric)),
            "missing_percent": round(float((len(raw) - len(numeric)) / len(raw) * 100), 2) if len(raw) else 0.0,
            "mean": float(numeric.mean()) if len(numeric) else None,
            "sd": float(numeric.std(ddof=1)) if len(numeric) > 1 else None,
            "median": float(numeric.median()) if len(numeric) else None,
            "minimum": float(numeric.min()) if len(numeric) else None,
            "maximum": float(numeric.max()) if len(numeric) else None,
        }})
        if numeric.nunique(dropna=True) <= 30:
            counts = numeric.value_counts(dropna=True).sort_index()
            total = int(counts.sum())
            for value, count in counts.items():
                frequency_rows.append({{
                    "variable": name,
                    "value": value,
                    "n": int(count),
                    "percent": round(float(count / total * 100), 2) if total else 0.0,
                }})
    else:
        counts = valid.value_counts(dropna=True)
        total = int(counts.sum())
        for value, count in counts.items():
            frequency_rows.append({{
                "variable": name,
                "value": value,
                "n": int(count),
                "percent": round(float(count / total * 100), 2) if total else 0.0,
            }})
    summary_rows.append(row)

pd.DataFrame(summary_rows).to_csv(folder / "analysis_summary_python.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(frequency_rows, columns=["variable", "value", "n", "percent"]).to_csv(
    folder / "analysis_frequencies_python.csv", index=False, encoding="utf-8-sig"
)
print("Saved analysis_summary_python.csv and analysis_frequencies_python.csv")
'''


def _make_r_script(numeric_names: list[str]) -> str:
    return f'''# Descriptive survey summaries for analysis_data_R.csv.
# Run with: Rscript analysis_R.R, or open and run in RStudio.
args <- commandArgs(trailingOnly = FALSE)
file_arg <- grep("^--file=", args, value = TRUE)
folder <- if (length(file_arg)) dirname(normalizePath(sub("^--file=", "", file_arg[1]))) else getwd()
data_path <- file.path(folder, "analysis_data_R.csv")
if (!file.exists(data_path)) data_path <- file.choose()
numeric_names <- {_r_string(numeric_names)}
data <- read.csv(data_path, check.names = FALSE, colClasses = "character",
                 na.strings = "", fileEncoding = "UTF-8-BOM")

summary_rows <- list()
frequency_rows <- list()
for (name in names(data)) {{
  raw <- data[[name]]
  missing <- is.na(raw) | !nzchar(trimws(raw))
  if (name %in% numeric_names) {{
    x <- suppressWarnings(as.numeric(raw))
    missing <- missing | is.na(x)
    valid <- x[!missing]
    summary_rows[[length(summary_rows) + 1L]] <- data.frame(
      variable = name, n = length(valid), missing = sum(missing),
      missing_percent = if (length(raw)) mean(missing) * 100 else 0,
      mean = if (length(valid)) mean(valid) else NA_real_,
      sd = if (length(valid) > 1L) sd(valid) else NA_real_,
      median = if (length(valid)) median(valid) else NA_real_,
      minimum = if (length(valid)) min(valid) else NA_real_,
      maximum = if (length(valid)) max(valid) else NA_real_
    )
    if (length(unique(valid)) <= 30L && length(valid)) {{
      tab <- table(valid, useNA = "no")
      frequency_rows[[length(frequency_rows) + 1L]] <- data.frame(
        variable = name, value = names(tab), n = as.integer(tab),
        percent = as.numeric(tab) / sum(tab) * 100,
        stringsAsFactors = FALSE
      )
    }}
  }} else {{
    valid <- raw[!missing]
    tab <- table(valid, useNA = "no")
    if (length(tab)) {{
      frequency_rows[[length(frequency_rows) + 1L]] <- data.frame(
        variable = name, value = names(tab), n = as.integer(tab),
        percent = as.numeric(tab) / sum(tab) * 100,
        stringsAsFactors = FALSE
      )
    }}
    summary_rows[[length(summary_rows) + 1L]] <- data.frame(
      variable = name, n = length(valid), missing = sum(missing),
      missing_percent = if (length(raw)) mean(missing) * 100 else 0,
      mean = NA_real_, sd = NA_real_, median = NA_real_,
      minimum = NA_real_, maximum = NA_real_
    )
  }}
}}
summary <- if (length(summary_rows)) do.call(rbind, summary_rows) else data.frame()
frequencies <- if (length(frequency_rows)) do.call(rbind, frequency_rows) else
  data.frame(variable = character(), value = character(), n = integer(), percent = numeric())
write.csv(summary, file.path(folder, "analysis_summary_R.csv"), row.names = FALSE, fileEncoding = "UTF-8")
write.csv(frequencies, file.path(folder, "analysis_frequencies_R.csv"), row.names = FALSE, fileEncoding = "UTF-8")
cat("Saved analysis_summary_R.csv and analysis_frequencies_R.csv\\n")
'''


def _make_matlab_script(numeric_names: list[str]) -> str:
    numeric_cell = "{" + ", ".join("'" + name + "'" for name in numeric_names) + "}"
    return f'''% Descriptive survey summaries for analysis_data_MATLAB.csv.
% Run this script from MATLAB; it reads files beside this script.
folder = fileparts(mfilename('fullpath'));
dataFile = fullfile(folder, 'analysis_data_MATLAB.csv');
numericVars = {numeric_cell};
opts = detectImportOptions(dataFile, 'Encoding', 'UTF-8');
allVars = opts.VariableNames;
categoricalVars = setdiff(allVars, numericVars, 'stable');
if ~isempty(categoricalVars)
    opts = setvartype(opts, categoricalVars, 'string');
end
T = readtable(dataFile, opts);
nVars = width(T);
summaryRows = cell(nVars, 9);
frequencyRows = {{}};
nFrequency = 0;
for i = 1:nVars
    name = string(T.Properties.VariableNames{{i}});
    x = T.(T.Properties.VariableNames{{i}});
    if isnumeric(x)
        missing = isnan(x);
        valid = x(~missing);
        if isempty(valid), avg = NaN; med = NaN; low = NaN; high = NaN; else
            avg = mean(valid); med = median(valid); low = min(valid); high = max(valid);
        end
        if numel(valid) > 1, spread = std(valid, 0); else, spread = NaN; end
        nValid = numel(valid);
        if ~isempty(valid) && numel(unique(valid)) <= 30
            [uniqueValues, ~, group] = unique(valid);
            counts = accumarray(group, 1);
            for j = 1:numel(uniqueValues)
                nFrequency = nFrequency + 1;
                frequencyRows(nFrequency, :) = {{char(name), char(string(uniqueValues(j))), counts(j), counts(j) / nValid * 100}};
            end
        end
    else
        x = string(x);
        missing = ismissing(x) | strlength(strtrim(x)) == 0;
        valid = x(~missing);
        nValid = numel(valid);
        avg = NaN; spread = NaN; med = NaN; low = NaN; high = NaN;
        if ~isempty(valid)
            [uniqueValues, ~, group] = unique(valid);
            counts = accumarray(group, 1);
            for j = 1:numel(uniqueValues)
                nFrequency = nFrequency + 1;
                frequencyRows(nFrequency, :) = {{char(name), char(uniqueValues(j)), counts(j), counts(j) / nValid * 100}};
            end
        end
    end
    nMissing = sum(missing);
    pctMissing = 0;
    if height(T) > 0, pctMissing = nMissing / height(T) * 100; end
    summaryRows(i, :) = {{char(name), nValid, nMissing, pctMissing, avg, spread, med, low, high}};
end
summary = cell2table(summaryRows, 'VariableNames', {{'variable','n','missing','missing_percent','mean','sd','median','minimum','maximum'}});
writetable(summary, fullfile(folder, 'analysis_summary_matlab.csv'), 'Encoding', 'UTF-8');
if isempty(frequencyRows)
    frequencies = table(string.empty(0,1), string.empty(0,1), zeros(0,1), zeros(0,1), ...
        'VariableNames', {{'variable','value','n','percent'}});
else
    frequencies = cell2table(frequencyRows, 'VariableNames', {{'variable','value','n','percent'}});
end
writetable(frequencies, fullfile(folder, 'analysis_frequencies_matlab.csv'), 'Encoding', 'UTF-8');
disp("Saved descriptive summaries and category frequencies.");
'''


def make_analysis_bundle(
    data: pd.DataFrame,
    item_columns: list[str],
    metadata_labels: dict[str, str] | None = None,
    review_report: pd.DataFrame | None = None,
    input_name: str = "Survey data",
    review_settings: dict[str, object] | None = None,
    codebook: pd.DataFrame | None = None,
    codebook_findings: pd.DataFrame | None = None,
    scale_summary: pd.DataFrame | None = None,
    item_diagnostics: pd.DataFrame | None = None,
) -> bytes:
    """Create per-software CSVs, a full descriptive report, and runnable scripts."""
    metadata_labels = metadata_labels or {}
    aliases = [f"v{position:04d}" for position in range(1, len(item_columns) + 1)]
    selected = data.loc[:, item_columns].copy()
    numeric_aliases: list[str] = []
    dictionary_rows: list[dict[str, str]] = []
    spss_variables: list[str] = []
    spss_labels: list[str] = []
    categorical_aliases: list[str] = []
    frequency_aliases: list[str] = []

    for position, (original, alias) in enumerate(zip(item_columns, aliases)):
        series = selected.iloc[:, position]
        is_numeric = (
            pd.api.types.is_numeric_dtype(series.dtype)
            and not pd.api.types.is_bool_dtype(series.dtype)
        )
        if is_numeric:
            numeric_aliases.append(alias)
            if series.nunique(dropna=True) <= 30:
                frequency_aliases.append(alias)
            spss_format = "F40.10"
            data_type = "numeric"
        else:
            categorical_aliases.append(alias)
            frequency_aliases.append(alias)
            values = series.dropna().astype(str)
            width = max(1, min(32767, max((len(value) for value in values), default=1)))
            spss_format = f"A{width}"
            data_type = "categorical"
        dictionary_rows.append(
            {
                "analysis_variable": alias,
                "original_column_name": str(original),
                "variable_label": metadata_labels.get(str(original), ""),
                "data_type": data_type,
            }
        )
        label = metadata_labels.get(str(original)) or str(original)
        spss_variables.append(f"  {alias} {spss_format}")
        spss_labels.append(f" {alias} {_spss_label(label)}")

    selected.columns = aliases
    csv_bytes = selected.to_csv(index=False, na_rep="").encode("utf-8-sig")
    amos_positions = [
        position
        for position in range(len(item_columns))
        if aliases[position] in numeric_aliases
    ]
    amos_frame = selected.iloc[:, amos_positions].copy()
    amos_csv_bytes = (
        amos_frame.to_csv(index=False, na_rep="").encode("utf-8")
        if amos_frame.shape[1]
        else b""
    )
    dictionary = pd.DataFrame(dictionary_rows).to_csv(index=False).encode("utf-8-sig")
    summary_data = apply_codebook_missing_codes(data, codebook)
    profile = make_variable_profile(summary_data, item_columns)
    descriptive, frequencies = make_descriptive_tables(summary_data, item_columns)
    flags = review_report if review_report is not None else pd.DataFrame()
    settings = review_settings or {
        "schema_version": 3,
        "row_count": int(len(data)),
        "item_columns": [str(column) for column in item_columns],
        "automatic_exclusions": False,
    }
    report_html = make_html_report(
        input_name,
        data,
        profile,
        descriptive,
        frequencies,
        flags,
        settings,
        codebook_findings,
        scale_summary,
        item_diagnostics,
        codebook,
    )
    schema = {
        "schema_version": 3,
        "encoding": "UTF-8 with BOM",
        "data_file": "analysis_data.csv",
        "AMOS_data_file": "analysis_data_AMOS.csv",
        "row_count": int(len(data)),
        "id_values_included": False,
        "selected_variables": dictionary_rows,
        "numeric_variables": numeric_aliases,
        "categorical_variables": categorical_aliases,
        "AMOS_numeric_variables": [
            aliases[position] for position in amos_positions
        ],
        "scope": "Selected questionnaire columns only; no automatic exclusions.",
        "codebook_variable_count": int(len(codebook)) if codebook is not None else 0,
        "configured_scale_count": int(
            codebook["scale_name"].astype(str).str.strip().replace("", pd.NA).dropna().nunique()
        ) if codebook is not None and not codebook.empty else 0,
    }
    schema_bytes = json.dumps(schema, ensure_ascii=False, indent=2).encode("utf-8")
    spss_frequency_block = (
        "FREQUENCIES VARIABLES=\n" + " ".join(frequency_aliases) + "\n /ORDER=ANALYSIS.\n"
        if frequency_aliases
        else ""
    )
    spss_descriptives_block = (
        "DESCRIPTIVES VARIABLES=\n" + " ".join(numeric_aliases)
        + "\n /STATISTICS=MEAN STDDEV MIN MAX.\n"
        if numeric_aliases
        else ""
    )
    spss_script = f"""* Set the SPSS working directory to this extracted folder before running.
SET DECIMAL DOT.
GET DATA
 /TYPE=TXT
 /FILE='analysis_data_SPSS.csv'
 /ENCODING='UTF8'
 /DELCASE=LINE
 /DELIMITERS=","
 /QUALIFIER='"'
 /ARRANGEMENT=DELIMITED
 /FIRSTCASE=2
 /VARIABLES=
{chr(10).join(spss_variables)}
.
CACHE.
EXECUTE.
VARIABLE LABELS
{chr(10).join(spss_labels)}
.
{spss_descriptives_block}{spss_frequency_block}SAVE OUTFILE='analysis_data.sav' /COMPRESSED.
"""
    readme = """Survey analysis package

The separate R, Python, SPSS, and MATLAB CSV files contain the same selected items.
The AMOS CSV keeps numeric source columns only; text answers are not recoded. If the
AMOS file is empty, no selected item was stored as numeric in the input.

The HTML report is a complete descriptive data-quality report for the selected items.
It includes item missingness, numeric summaries, text-category frequencies, review flags,
and the settings used. It does not fit a statistical or SEM model.

Files:
- analysis_data.csv: shared copy of the selected questionnaire columns.
- analysis_data_R.csv: UTF-8 CSV for R.
- analysis_data_Python.csv: UTF-8 CSV for Python.
- analysis_data_SPSS.csv: UTF-8 CSV for SPSS.
- analysis_data_AMOS.csv: numeric-only UTF-8 CSV for AMOS observed data.
- analysis_data_MATLAB.csv: UTF-8 CSV for MATLAB.
- variable_dictionary.csv: safe names mapped to the original Unicode column names.
- analysis_schema.json: variable types and package metadata; no response values.
- survey_data_report.html: full descriptive report; open in a browser or print to PDF.
- variable_profile.csv, descriptive_summary.csv, categorical_frequencies.csv: report tables.
- review_flags.csv and review_settings.json: review findings and reproducibility settings.
- questionnaire_codebook.csv: supplied question definitions, when provided.
- codebook_findings.csv: row locations and rule names only; no answer values.
- scale_reliability.csv and scale_item_diagnostics.csv: mapped-scale diagnostics, when available.
- analysis_python.py: descriptive summaries and categorical frequencies.
- analysis_R.R: descriptive summaries and categorical frequencies.
- analysis_spss.sps: imports the CSV, runs descriptives/frequencies, and saves a SAV copy.
- analysis_matlab.m: descriptive summaries and categorical frequencies.

Run each script with its software from this folder. The SPSS syntax expects its working
directory to be this folder. Generated summaries are descriptive only. Review missing
values, scale coding, reverse-coded items, survey design, weighting, and analysis choices
before drawing conclusions. No responses are excluded automatically.

The CSV contains the selected item responses. It intentionally excludes the ID column
chosen in the review interface. Store and share the package under the same protections
as the original participant data. A Unicode column dictionary is included; analysis
software names are ASCII to improve cross-platform compatibility.
"""
    files = {
        "analysis_data.csv": csv_bytes,
        "analysis_data_R.csv": csv_bytes,
        "analysis_data_Python.csv": csv_bytes,
        "analysis_data_SPSS.csv": csv_bytes,
        "analysis_data_AMOS.csv": amos_csv_bytes,
        "analysis_data_MATLAB.csv": csv_bytes,
        "variable_dictionary.csv": dictionary,
        "analysis_schema.json": schema_bytes,
        "survey_data_report.html": report_html,
        "variable_profile.csv": profile.to_csv(index=False).encode("utf-8-sig"),
        "descriptive_summary.csv": descriptive.to_csv(index=False).encode("utf-8-sig"),
        "categorical_frequencies.csv": frequencies.to_csv(index=False).encode("utf-8-sig"),
        "review_flags.csv": flags.to_csv(index=False).encode("utf-8-sig"),
        "questionnaire_codebook.csv": (
            codebook.to_csv(index=False).encode("utf-8-sig")
            if codebook is not None else CODEBOOK_TEMPLATE
        ),
        "codebook_findings.csv": (
            codebook_findings.to_csv(index=False).encode("utf-8-sig")
            if codebook_findings is not None
            else pd.DataFrame(columns=["資料列位置", "題目欄位", "檢查項目", "待複核原因"])
            .to_csv(index=False).encode("utf-8-sig")
        ),
        "scale_reliability.csv": (
            scale_summary.to_csv(index=False).encode("utf-8-sig")
            if scale_summary is not None else b""
        ),
        "scale_item_diagnostics.csv": (
            item_diagnostics.to_csv(index=False).encode("utf-8-sig")
            if item_diagnostics is not None else b""
        ),
        "review_settings.json": json.dumps(
            settings, ensure_ascii=False, indent=2
        ).encode("utf-8"),
        "analysis_python.py": _make_python_script(numeric_aliases).encode("utf-8"),
        "analysis_R.R": _make_r_script(numeric_aliases).encode("utf-8"),
        "analysis_spss.sps": b"\xef\xbb\xbf" + spss_script.encode("utf-8"),
        "analysis_matlab.m": _make_matlab_script(numeric_aliases).encode("utf-8"),
        "README.txt": readme.encode("utf-8"),
    }
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
        for name, content in files.items():
            zipped.writestr(name, content)
    return archive.getvalue()


def main() -> None:
    st.set_page_config(page_title="Survey Data Review", page_icon="🧭", layout="wide")
    st.title("Survey Data Review")
    st.caption(
        "匯入問卷星、Google Forms 等平台匯出的原始回覆；保留多語文字，"
        "檢視資料並匯出統計軟體可用檔案。"
    )
    st.info(
        "原始檔只在執行中的應用記憶體內處理。檢查結果不會自動刪除資料或判定答卷無效。"
        "分析套件會包含你選定題目的逐筆作答，下載前請確認資料保護方式。"
    )
    st.download_button(
        "下載合成範例資料（CSV）",
        data=SAMPLE_CSV.encode("utf-8-sig"),
        file_name="sample_survey.csv",
        mime="text/csv",
        help="僅含虛構作答，可用來試用各種複核標記。",
    )
    st.download_button(
        "下載題目字典範本（CSV）",
        data=CODEBOOK_TEMPLATE,
        file_name="survey-codebook-template.csv",
        mime="text/csv",
        help="可定義必答欄位、選項、有效範圍、缺失代碼和量表反向題。",
    )
    uploaded = st.file_uploader(
        "選擇問卷資料檔",
        type=SUPPORTED_EXTENSIONS,
        help="支援常見問卷平台的 CSV、Excel、SPSS 匯出檔，以及其他常見統計與表格格式。",
    )
    if uploaded is None:
        st.markdown(
            """
            **可讀取的常見格式**

            CSV、TSV、TXT、XLSX、XLSM、XLS、XLSB、ODS、SPSS SAV/ZSAV/POR、
            Stata DTA、SAS7BDAT/XPT，以及 JSON/JSONL。

            文字檔可自動偵測或手動指定常見編碼與分隔符號。每列應代表一位受訪者，
            可指定欄名所在列，跳過平台匯出的說明列。Unicode 多語欄名與作答會保留原文，
            不會翻譯。不同軟體版本、密碼保護、複雜巢狀 JSON 或特殊匯出格式可能需要先另存為上述支援格式。
            """
        )
        st.stop()

    file_bytes = uploaded.getvalue()
    extension = Path(uploaded.name).suffix.lower()
    encoding_choice = "自動偵測"
    delimiter_choice = "自動偵測"
    decimal_mark = "."
    thousands_mark: str | None = None
    header_row = 1
    if (
        extension in {f".{item}" for item in DELIMITED_EXTENSIONS}
        or extension in EXCEL_ENGINES
    ):
        with st.sidebar:
            st.header("匯入設定")
            header_row = st.number_input(
                "欄位名稱所在列（從 1 開始）",
                min_value=1,
                max_value=1000,
                value=1,
                step=1,
                help="可跳過問卷平台匯出檔表頭前的說明列。",
            )
            if extension in {f".{item}" for item in DELIMITED_EXTENSIONS}:
                encoding_choice = st.selectbox("文字編碼", ENCODING_OPTIONS)
                delimiter_choice = st.selectbox(
                    "欄位分隔符號",
                    DELIMITER_OPTIONS,
                    index=1 if extension == ".tsv" else 0,
                )
                decimal_choice = st.selectbox(
                    "小數點符號",
                    ["句點 .", "逗號 ,"],
                    help="部分地區使用逗號作小數點；請依匯出格式選擇。",
                )
                decimal_mark = "," if decimal_choice == "逗號 ," else "."
                thousands_choice = st.selectbox(
                    "千分位符號",
                    THOUSANDS_OPTIONS,
                    help="如資料使用千分位符號，請選擇；不能與小數點符號相同。",
                )
                thousands_mark = {
                    "逗號 ,": ",",
                    "句點 .": ".",
                    "空白": " ",
                }.get(thousands_choice)

    sheet_name: str | None = None
    if extension in EXCEL_ENGINES:
        try:
            sheet_names = list_sheets(uploaded.name, file_bytes)
            if not sheet_names:
                st.error("這個試算表沒有可讀取的工作表。")
                st.stop()
            sheet_name = st.selectbox("選擇工作表", sheet_names)
        except Exception as exc:
            st.error(f"無法讀取試算表：{exc}")
            st.stop()

    try:
        frame, detected_encoding, metadata_labels = load_table(
            uploaded.name,
            file_bytes,
            sheet_name,
            encoding_choice,
            delimiter_choice,
            int(header_row),
            decimal_mark,
            thousands_mark,
        )
        frame = normalize_blank_cells(frame)
    except Exception as exc:
        st.error(f"無法讀取資料：{exc}")
        st.stop()

    if frame.empty or len(frame.columns) == 0:
        st.warning("檔案中沒有可檢查的資料列或欄位。")
        st.stop()
    st.write(f"已載入 **{len(frame):,}** 列、**{len(frame.columns):,}** 個欄位。")
    if detected_encoding:
        st.caption(f"文字編碼：{detected_encoding}（自動偵測可能有誤，請核對欄位與文字是否正確）")
    if metadata_labels:
        st.caption(f"已保留 {len(metadata_labels):,} 個統計檔案中的變數標籤。")

    with st.sidebar:
        st.header("檢查設定")
        id_choices = ["不檢查 ID", *list(frame.columns)]
        chosen_id = st.selectbox("受試者 ID 欄位（選填）", id_choices)
        id_column = None if chosen_id == "不檢查 ID" else chosen_id
        item_options = [column for column in frame.columns if column != id_column]
        item_columns = st.multiselect(
            "選擇要檢查與分析的題目欄位",
            options=item_options,
            help="只會匯出你選定的題目欄位；受試者 ID 欄不會放進分析套件。",
        )
        codebook_upload = st.file_uploader(
            "題目字典（選填，CSV）",
            type=["csv"],
            key="survey-codebook-upload",
            help=(
                "使用範本中的英文欄名；選項與缺失代碼用 | 分隔。"
                "多選題請填 multi_select_separator；日期可填 date_format。"
                "字典缺失碼會套用於報告，匯出 CSV 保留原始值；不會自動排除答案。"
            ),
        )
        missing_threshold = st.slider(
            "缺失比例標記門檻（%）", min_value=1, max_value=100, value=20
        )
        if len(item_columns) >= 3:
            default_minimum = min(
                len(item_columns), max(3, math.ceil(len(item_columns) * 0.8))
            )
            minimum_answered = st.slider(
                "判斷相同作答模式所需的最少已答題數",
                min_value=3,
                max_value=len(item_columns),
                value=default_minimum,
            )
        else:
            minimum_answered = max(1, len(item_columns))

    if not item_columns:
        st.info("請在左側選擇至少一個題目欄位，以查看概況或產生分析套件。")
        st.stop()
    codebook: pd.DataFrame | None = None
    if codebook_upload is not None:
        try:
            codebook = parse_codebook(codebook_upload.getvalue(), list(frame.columns))
        except ValueError as exc:
            st.error(f"題目字典無法使用：{exc}")
            st.stop()
        mapped_selected = set(codebook["variable"].astype(str)) & set(
            str(column) for column in item_columns
        )
        unmapped_selected = [
            str(column) for column in item_columns
            if str(column) not in mapped_selected
        ]
        st.success(f"已讀取 {len(codebook):,} 個題目／欄位規格。")
        if unmapped_selected:
            st.caption(
                f"{len(unmapped_selected):,} 個已選題目未寫入字典，因此不會執行題目規格檢查或量表診斷。"
            )
    if len(item_columns) < 3:
        st.caption("少於 3 題時不執行相同作答模式標記；其他複核與分析功能仍可使用。")

    codebook_findings = (
        make_codebook_findings(frame, codebook, int(header_row))
        if codebook is not None
        else pd.DataFrame(
            columns=["資料列位置", "題目欄位", "檢查項目", "待複核原因"]
        )
    )
    scale_summary, item_diagnostics = (
        make_scale_diagnostics(frame, codebook, item_columns)
        if codebook is not None
        else (
            pd.DataFrame(columns=["量表", "題目數", "完整作答數", "Cronbach's alpha"]),
            pd.DataFrame(
                columns=[
                    "量表", "題目欄位", "反向計分",
                    "修正題目－總分相關", "刪除此題後 alpha",
                ]
            ),
        )
    )
    analysis_frame = apply_codebook_missing_codes(frame, codebook)
    report = make_review_report(
        data=analysis_frame,
        item_columns=item_columns,
        id_column=id_column,
        missing_threshold=missing_threshold,
        minimum_answered_for_straightline=minimum_answered,
        header_row=int(header_row),
        codebook_findings=codebook_findings,
    )
    profile = make_variable_profile(analysis_frame, item_columns)
    first_metric, second_metric, third_metric = st.columns(3)
    first_metric.metric("資料列", f"{len(frame):,}")
    second_metric.metric("標記待複核", f"{len(report):,}")
    third_metric.metric("題目欄位", f"{len(item_columns):,}")

    st.subheader("題目欄位概況")
    st.caption("以下只顯示彙總數字；最常見答案比例是描述統計，不代表品質判斷。")
    st.dataframe(profile, use_container_width=True, hide_index=True)

    st.subheader("待人工複核清單")
    st.caption(
        f"資料列位置依第 {int(header_row)} 列欄名計算；報告只列位置與原因，不含作答內容。"
    )
    if report.empty:
        st.success("依目前設定，沒有資料列觸發複核標記。這不代表資料已通過完整品質或效度檢驗。")
    else:
        st.dataframe(report, use_container_width=True, hide_index=True)
        st.download_button(
            "下載複核清單（CSV）",
            data=report.to_csv(index=False).encode("utf-8-sig"),
            file_name="survey-data-review-flags.csv",
            mime="text/csv",
        )

    st.subheader("題目字典規則明細")
    st.caption(
        "明細只列原始檔資料列位置、欄位與規則，不複製受訪者答案；請回到原始檔人工核對。"
    )
    if codebook is None:
        st.info("上傳題目字典後，可檢查必答設定、允許選項及數值範圍。")
    elif codebook_findings.empty:
        st.success("目前沒有題目字典規則觸發標記；這只代表符合已設定規則。")
    else:
        st.dataframe(codebook_findings, use_container_width=True, hide_index=True)
        st.download_button(
            "下載題目規格複核明細（CSV）",
            data=codebook_findings.to_csv(index=False).encode("utf-8-sig"),
            file_name="survey-codebook-findings.csv",
            mime="text/csv",
        )

    st.subheader("量表信度摘要")
    st.caption(
        "只有明確設定相同量表名稱的數值題目才會計算；反向題依字典範圍反向計分。"
        "Cronbach's alpha 和題目相關是描述性診斷，需配合研究設計解讀。"
    )
    if scale_summary.empty:
        st.info("填寫至少兩個數值題目的 scale_name 後，這裡會顯示量表摘要。")
    else:
        st.dataframe(scale_summary, use_container_width=True, hide_index=True)
        st.dataframe(item_diagnostics, use_container_width=True, hide_index=True)

    settings = {
        "schema_version": 3,
        "input_format": extension.lstrip("."),
        "worksheet": sheet_name,
        "header_row": int(header_row),
        "decimal_mark": decimal_mark,
        "thousands_mark": thousands_mark,
        "text_encoding": detected_encoding,
        "row_count": int(len(frame)),
        "item_columns": item_columns,
        "id_column": id_column,
        "missing_threshold_percent": int(missing_threshold),
        "minimum_answered_for_same_answer_pattern": int(minimum_answered),
        "flagged_row_count": int(len(report)),
        "codebook_enabled": codebook is not None,
        "codebook_variable_count": int(len(codebook)) if codebook is not None else 0,
        "codebook_findings_count": int(len(codebook_findings)),
        "configured_scale_count": int(len(scale_summary)),
        "automatic_exclusions": False,
    }
    st.download_button(
        "下載複核設定（JSON）",
        data=json.dumps(settings, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="survey-data-review-settings.json",
        mime="application/json",
        help="設定檔含欄位名稱與門檻，不含作答內容或受試者 ID 值。",
    )

    descriptive, frequencies = make_descriptive_tables(analysis_frame, item_columns)
    report_html = make_html_report(
        uploaded.name,
        frame,
        profile,
        descriptive,
        frequencies,
        report,
        settings,
        codebook_findings,
        scale_summary,
        item_diagnostics,
        codebook,
    )
    st.subheader("完整描述報告")
    st.caption("報告可離線開啟或列印成 PDF；包含缺失概況、描述統計、類別次數、複核清單與設定。")
    st.download_button(
        "下載完整資料報告（HTML）",
        data=report_html,
        file_name="survey-data-report.html",
        mime="text/html",
    )

    st.subheader("R、Python、SPSS、AMOS、MATLAB 匯出")
    st.markdown(
        "ZIP 內含各軟體可匯入的 CSV、AMOS 數值欄 CSV、Unicode 欄位字典、完整報告，"
        "以及 R、Python、SPSS、MATLAB 的描述統計腳本。欄名會轉為安全英數名稱。"
    )
    st.warning(
        "此套件包含你選定題目的逐筆答案。它不包含所選 ID 欄位；下載後請依原始資料等級保護。"
    )
    bundle = make_analysis_bundle(
        frame,
        item_columns,
        metadata_labels,
        review_report=report,
        input_name=uploaded.name,
        review_settings=settings,
        codebook=codebook,
        codebook_findings=codebook_findings,
        scale_summary=scale_summary,
        item_diagnostics=item_diagnostics,
    )
    consent = st.checkbox("我已確認下載套件會包含所選題目的逐筆作答")
    st.download_button(
        "下載五軟體資料套件（ZIP）",
        data=bundle,
        file_name="survey-analysis-package.zip",
        mime="application/zip",
        disabled=not consent,
    )

    with st.expander("分析與判讀限制"):
        st.markdown(
            """
            - 描述統計和複核標記都不代表答卷有效性，也不會自動排除個案。
            - 數值欄以原始數值計算平均數、標準差、中位數與範圍；文字欄列出類別次數。
            - AMOS CSV 只包含原始資料已存成數字的欄位；文字答案需由研究者決定編碼。
            - AMOS 模型、測量路徑和估計設定不會由本工具猜測；請在 AMOS 中依研究設計設定。
            - 匯出前請確認反向題、選項編碼、量尺型態、抽樣設計、權重與缺失值規則。
            - SPSS 語法會讀取同一資料夾的 CSV；執行前把 SPSS 工作目錄設為 ZIP 解壓資料夾。
            - 專有格式版本、密碼保護、特殊標籤與廠商自訂封裝不保證可讀取；如內容看起來亂碼，請手動改編碼或另存 UTF-8。
            """
        )


if __name__ == "__main__":
    main()


