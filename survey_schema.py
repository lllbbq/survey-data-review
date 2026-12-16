"""Codebook validation and transparent scale diagnostics for survey data."""

from __future__ import annotations

import io
import math
from datetime import datetime

import pandas as pd

CODEBOOK_COLUMNS = (
    "variable",
    "question_text",
    "question_type",
    "required",
    "allowed_values",
    "multi_select_separator",
    "date_format",
    "min_value",
    "max_value",
    "missing_codes",
    "scale_name",
    "reverse_scored",
)
QUESTION_TYPES = {"numeric", "categorical", "single_select", "multi_select", "text", "date"}
FINDING_COLUMNS = ["資料列位置", "題目欄位", "檢查項目", "待複核原因"]
SCALE_COLUMNS = ["量表", "題目數", "完整作答數", "Cronbach's alpha"]
ITEM_COLUMNS = ["量表", "題目欄位", "反向計分", "修正題目－總分相關", "刪除此題後 alpha"]

CODEBOOK_TEMPLATE = (
    ",".join(CODEBOOK_COLUMNS)
    + "\n"
).encode("utf-8-sig")


def _truth_value(value: object, field: str, variable: str) -> bool:
    text = str(value).strip().casefold()
    if not text:
        return False
    if text in {"true", "yes", "y", "1", "是", "需要", "必答"}:
        return True
    if text in {"false", "no", "n", "0", "否", "不需要", "選答"}:
        return False
    raise ValueError(
        f"{variable} 的 {field} 欄位只接受 true/false、yes/no、1/0 或 是/否。"
    )


def _parse_bound(value: object, field: str, variable: str) -> float | None:
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{variable} 的 {field} 必須是使用句點小數的數字。") from exc
    if not math.isfinite(number):
        raise ValueError(f"{variable} 的 {field} 必須是有限數字。")
    return number


def parse_codebook(
    file_bytes: bytes,
    data_columns: list[str] | None = None,
) -> pd.DataFrame:
    """Read and validate a UTF-8 CSV codebook with stable English field keys."""
    if not file_bytes:
        raise ValueError("題目字典檔是空的。")
    try:
        raw = pd.read_csv(
            io.BytesIO(file_bytes),
            dtype="string",
            keep_default_na=False,
            encoding="utf-8-sig",
        )
    except (
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
    ) as exc:
        raise ValueError("題目字典必須是 UTF-8 編碼的 CSV 檔。") from exc

    raw.columns = [str(column).strip() for column in raw.columns]
    missing_columns = [column for column in ("variable",) if column not in raw.columns]
    if missing_columns:
        raise ValueError("題目字典缺少必要欄位：variable。請下載範本並保留英文欄名。")
    unknown_columns = [column for column in raw.columns if column not in CODEBOOK_COLUMNS]
    if unknown_columns:
        raise ValueError(
            "題目字典含有不支援的欄位：" + ", ".join(unknown_columns)
        )

    codebook = pd.DataFrame(index=raw.index)
    for column in CODEBOOK_COLUMNS:
        codebook[column] = raw[column] if column in raw.columns else ""
    for column in CODEBOOK_COLUMNS:
        codebook[column] = codebook[column].astype("string").str.strip()

    # Ignore fully empty lines while preserving a header-only template.
    populated = codebook["variable"].fillna("").ne("")
    if (codebook.loc[~populated].drop(columns=["variable"]).fillna("").ne("").any().any()):
        raise ValueError("題目字典有資料列未填 variable，請補上欄位名稱或刪除該列。")
    codebook = codebook.loc[populated].copy().reset_index(drop=True)
    if codebook.empty:
        return codebook

    duplicates = codebook.loc[
        codebook["variable"].duplicated(keep=False), "variable"
    ].drop_duplicates().tolist()
    if duplicates:
        raise ValueError("題目字典有重複欄位：" + ", ".join(duplicates))

    known_columns = {str(column) for column in data_columns or []}
    if data_columns is not None:
        unknown_variables = [
            value for value in codebook["variable"].astype(str)
            if value not in known_columns
        ]
        if unknown_variables:
            raise ValueError(
                "題目字典欄位不存在於資料檔：" + ", ".join(unknown_variables)
            )

    normalized_rows: list[dict[str, object]] = []
    for _, source in codebook.iterrows():
        row = {column: str(source[column]).strip() for column in CODEBOOK_COLUMNS}
        variable = row["variable"]
        question_type = row["question_type"].casefold() or "text"
        if question_type not in QUESTION_TYPES:
            raise ValueError(
                f"{variable} 的 question_type 不支援：{row['question_type']}。"
                "請使用 numeric、categorical、single_select、multi_select、text 或 date。"
            )
        row["question_type"] = question_type
        row["required"] = _truth_value(row["required"], "required", variable)
        row["reverse_scored"] = _truth_value(
            row["reverse_scored"], "reverse_scored", variable
        )
        if (
            question_type == "multi_select"
            and row["allowed_values"]
            and not row["multi_select_separator"]
        ):
            raise ValueError(
                f"{variable} 是多選題且設定了 allowed_values，"
                "請在 multi_select_separator 填入原始匯出資料使用的分隔符號。"
            )
        row["min_value"] = _parse_bound(row["min_value"], "min_value", variable)
        row["max_value"] = _parse_bound(row["max_value"], "max_value", variable)
        if (
            row["min_value"] is not None
            and row["max_value"] is not None
            and row["min_value"] > row["max_value"]
        ):
            raise ValueError(f"{variable} 的 min_value 不可大於 max_value。")
        if (row["min_value"] is not None or row["max_value"] is not None) and question_type != "numeric":
            raise ValueError(f"{variable} 設定數值範圍時，question_type 必須是 numeric。")
        if row["reverse_scored"] and (
            not row["scale_name"]
            or row["min_value"] is None
            or row["max_value"] is None
            or question_type != "numeric"
        ):
            raise ValueError(
                f"{variable} 設定 reverse_scored 時，需同時提供量表名稱、數值型態及 min_value/max_value。"
            )
        normalized_rows.append(row)

    return pd.DataFrame(normalized_rows, columns=CODEBOOK_COLUMNS)


def _token(value: object, numeric: bool = False) -> tuple[str, object]:
    """Compare numeric answer codes numerically and other answers as text."""
    if pd.isna(value):
        return ("missing", "")
    text = str(value).strip()
    if not text:
        return ("missing", "")
    if numeric or isinstance(value, (int, float)):
        try:
            number = float(text)
            if math.isfinite(number):
                return ("number", number)
        except (TypeError, ValueError):
            pass
    return ("text", text)


def _missing_mask(
    series: pd.Series,
    missing_codes: str,
    numeric: bool = False,
) -> pd.Series:
    numeric = numeric or pd.api.types.is_numeric_dtype(series.dtype)
    mask = series.isna() | series.astype("string").str.strip().eq("").fillna(False)
    codes = [part.strip() for part in str(missing_codes).split("|") if part.strip()]
    if codes:
        tokens = {_token(code, numeric) for code in codes}
        mask |= series.map(lambda value: _token(value, numeric) in tokens)
    return mask.astype(bool)


def apply_codebook_missing_codes(
    data: pd.DataFrame,
    codebook: pd.DataFrame | None,
) -> pd.DataFrame:
    """Use declared missing codes for summaries while leaving the source frame intact."""
    cleaned = data.copy()
    if codebook is None or codebook.empty:
        return cleaned
    for _, spec in codebook.iterrows():
        variable = str(spec["variable"])
        if variable not in cleaned.columns:
            continue
        missing = _missing_mask(
            cleaned[variable],
            str(spec["missing_codes"]),
            numeric=str(spec["question_type"]) == "numeric",
        )
        cleaned[variable] = cleaned[variable].mask(missing)
    return cleaned


def _invalid_value_mask(series: pd.Series, row: pd.Series, missing: pd.Series) -> pd.Series:
    allowed = [
        part.strip()
        for part in str(row["allowed_values"]).split("|")
        if part.strip()
    ]
    invalid = pd.Series(False, index=series.index, dtype=bool)
    present = ~missing
    numeric_codes = (
        row["question_type"] == "numeric"
        or pd.api.types.is_numeric_dtype(series.dtype)
    )
    if allowed:
        allowed_tokens = {_token(value, numeric_codes) for value in allowed}
        if row["question_type"] == "multi_select":
            separator = str(row["multi_select_separator"])
            if separator:
                def contains_only_allowed(value: object) -> bool:
                    selected = [part.strip() for part in str(value).split(separator)]
                    selected = [part for part in selected if part]
                    return bool(selected) and all(
                        _token(part, numeric_codes) in allowed_tokens for part in selected
                    )

                invalid |= present & ~series.map(contains_only_allowed)
        else:
            invalid |= present & ~series.map(
                lambda value: _token(value, numeric_codes) in allowed_tokens
            )

    if row["question_type"] == "numeric":
        numeric = pd.to_numeric(series, errors="coerce")
        invalid |= present & numeric.isna()
        if row["min_value"] is not None:
            invalid |= present & numeric.lt(float(row["min_value"]))
        if row["max_value"] is not None:
            invalid |= present & numeric.gt(float(row["max_value"]))
    elif row["question_type"] == "date" and str(row["date_format"]).strip():
        date_format = str(row["date_format"]).strip()
        for position in series.index[present]:
            try:
                datetime.strptime(str(series.loc[position]).strip(), date_format)
            except (TypeError, ValueError):
                invalid.loc[position] = True
    return invalid.fillna(False).astype(bool)


def make_codebook_findings(
    data: pd.DataFrame,
    codebook: pd.DataFrame,
    header_row: int = 1,
) -> pd.DataFrame:
    """Return row locations and rule names, without copying any participant answers."""
    rows: list[dict[str, object]] = []
    for _, spec in codebook.iterrows():
        variable = str(spec["variable"])
        if variable not in data.columns:
            continue
        values = data[variable].reset_index(drop=True)
        missing = _missing_mask(
            values,
            str(spec["missing_codes"]),
            numeric=str(spec["question_type"]) == "numeric",
        )
        checks: list[tuple[str, pd.Series, str]] = []
        if bool(spec["required"]):
            checks.append(("必答欄位缺漏", missing, "必答欄位沒有有效答案"))
        invalid = _invalid_value_mask(values, spec, missing)
        if invalid.any():
            checks.append(
                (
                    "選項／數值規格",
                    invalid,
                    "答案不符合題目字典設定的選項或數值範圍",
                )
            )
        for check_name, mask, reason in checks:
            for position in mask[mask].index:
                rows.append(
                    {
                        "資料列位置": int(position + header_row + 1),
                        "題目欄位": variable,
                        "檢查項目": check_name,
                        "待複核原因": reason,
                    }
                )
    return pd.DataFrame(rows, columns=FINDING_COLUMNS)


def _alpha(frame: pd.DataFrame) -> float | None:
    count = frame.shape[1]
    if count < 2 or frame.shape[0] < 2:
        return None
    variances = frame.var(axis=0, ddof=1)
    total_variance = frame.sum(axis=1).var(ddof=1)
    if not math.isfinite(float(total_variance)) or total_variance <= 0:
        return None
    value = (count / (count - 1)) * (
        1 - float(variances.sum()) / float(total_variance)
    )
    return float(value) if math.isfinite(value) else None


def make_scale_diagnostics(
    data: pd.DataFrame,
    codebook: pd.DataFrame,
    selected_columns: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate alpha and item diagnostics only for explicitly mapped scales."""
    scale_summary: list[dict[str, object]] = []
    item_summary: list[dict[str, object]] = []
    if codebook.empty or "scale_name" not in codebook.columns:
        return pd.DataFrame(columns=SCALE_COLUMNS), pd.DataFrame(columns=ITEM_COLUMNS)

    selected = set(str(column) for column in selected_columns or data.columns)
    mapped = codebook.loc[
        codebook["scale_name"].astype(str).str.strip().ne("")
        & codebook["variable"].astype(str).isin(selected)
    ]
    for scale_name, group in mapped.groupby("scale_name", sort=False):
        specs = [row for _, row in group.iterrows() if str(row["variable"]) in data.columns]
        if len(specs) < 2 or any(spec["question_type"] != "numeric" for spec in specs):
            continue
        coded = pd.DataFrame(index=data.index)
        for spec in specs:
            variable = str(spec["variable"])
            values = pd.to_numeric(data[variable], errors="coerce").astype(float)
            missing = _missing_mask(
                data[variable],
                str(spec["missing_codes"]),
                numeric=str(spec["question_type"]) == "numeric",
            )
            invalid = _invalid_value_mask(data[variable], spec, missing)
            values.loc[missing | invalid] = float("nan")
            if bool(spec["reverse_scored"]):
                values = float(spec["min_value"]) + float(spec["max_value"]) - values
            coded[variable] = values

        complete = coded.dropna()
        scale_alpha = _alpha(complete)
        scale_summary.append(
            {
                "量表": str(scale_name),
                "題目數": len(specs),
                "完整作答數": len(complete),
                "Cronbach's alpha": scale_alpha,
            }
        )
        for variable, spec in zip(coded.columns, specs):
            remaining = coded.drop(columns=[variable]).dropna()
            item_total = None
            if len(complete) >= 2 and len(specs) >= 2:
                item_total = complete[variable].corr(
                    complete.drop(columns=[variable]).sum(axis=1)
                )
                if pd.isna(item_total) or not math.isfinite(float(item_total)):
                    item_total = None
                else:
                    item_total = float(item_total)
            item_alpha = _alpha(remaining) if len(specs) >= 3 else None
            item_summary.append(
                {
                    "量表": str(scale_name),
                    "題目欄位": str(variable),
                    "反向計分": bool(spec["reverse_scored"]),
                    "修正題目－總分相關": item_total,
                    "刪除此題後 alpha": item_alpha,
                }
            )

    return (
        pd.DataFrame(scale_summary, columns=SCALE_COLUMNS),
        pd.DataFrame(item_summary, columns=ITEM_COLUMNS),
    )
