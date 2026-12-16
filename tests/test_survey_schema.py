from __future__ import annotations

import pandas as pd
import pytest

from survey_schema import (
    CODEBOOK_COLUMNS,
    make_codebook_findings,
    make_scale_diagnostics,
    parse_codebook,
)


def codebook_csv(rows: list[dict[str, object]]) -> bytes:
    return pd.DataFrame(rows, columns=CODEBOOK_COLUMNS).to_csv(
        index=False
    ).encode("utf-8-sig")


def test_codebook_keeps_multilingual_labels_and_normalizes_rules() -> None:
    parsed = parse_codebook(
        codebook_csv(
            [
                {
                    "variable": "Q1",
                    "question_text": "您對服務的滿意度？",
                    "question_type": "NUMERIC",
                    "required": "是",
                    "allowed_values": "1|2|3|4|5",
                    "min_value": "1",
                    "max_value": "5",
                    "scale_name": "滿意度量表",
                }
            ]
        ),
        ["Q1"],
    )
    assert parsed.loc[0, "question_text"] == "您對服務的滿意度？"
    assert parsed.loc[0, "question_type"] == "numeric"
    assert bool(parsed.loc[0, "required"])
    assert parsed.loc[0, "min_value"] == 1.0


def test_codebook_flags_required_missing_sentinels_and_invalid_numeric_answers() -> None:
    data = pd.DataFrame(
        {"Q1": [None, "99", "not-a-number", "6", "4"]}
    )
    codebook = parse_codebook(
        codebook_csv(
            [
                {
                    "variable": "Q1",
                    "question_type": "numeric",
                    "required": "true",
                    "min_value": "1",
                    "max_value": "5",
                    "missing_codes": "99",
                }
            ]
        ),
        ["Q1"],
    )

    findings = make_codebook_findings(data, codebook, header_row=2)

    assert findings["資料列位置"].tolist() == [3, 4, 5, 6]
    assert findings["檢查項目"].tolist() == [
        "必答欄位缺漏",
        "必答欄位缺漏",
        "選項／數值規格",
        "選項／數值規格",
    ]
    assert "not-a-number" not in findings.to_string()
    assert "99" not in findings.to_string()


def test_codebook_flags_values_outside_explicit_category_set() -> None:
    data = pd.DataFrame({"Q1": ["同意", "不同意", "不確定"]})
    codebook = parse_codebook(
        codebook_csv(
            [
                {
                    "variable": "Q1",
                    "question_text": "是否同意？",
                    "question_type": "single_select",
                    "allowed_values": "同意|不同意",
                }
            ]
        ),
        ["Q1"],
    )

    findings = make_codebook_findings(data, codebook)

    assert findings["資料列位置"].tolist() == [4]
    assert findings.iloc[0]["題目欄位"] == "Q1"


def test_categorical_codes_keep_leading_zeroes_distinct() -> None:
    data = pd.DataFrame({"region_code": ["01", "1"]})
    codebook = parse_codebook(
        codebook_csv(
            [
                {
                    "variable": "region_code",
                    "question_type": "categorical",
                    "allowed_values": "01",
                }
            ]
        ),
        ["region_code"],
    )

    findings = make_codebook_findings(data, codebook)

    assert findings["資料列位置"].tolist() == [3]


def test_multiselect_and_configured_date_format_are_validated_explicitly() -> None:
    data = pd.DataFrame(
        {
            "choices": ["A;B", "B;not-an-option", "A;"],
            "visit_date": ["2026-12-15", "15/12/2026", "2026-01-03"],
        }
    )
    codebook = parse_codebook(
        codebook_csv(
            [
                {
                    "variable": "choices",
                    "question_type": "multi_select",
                    "allowed_values": "A|B|C",
                    "multi_select_separator": ";",
                },
                {
                    "variable": "visit_date",
                    "question_type": "date",
                    "date_format": "%Y-%m-%d",
                },
            ]
        ),
        list(data.columns),
    )

    findings = make_codebook_findings(data, codebook)

    assert findings["資料列位置"].tolist() == [3, 3]
    assert set(findings["題目欄位"]) == {"choices", "visit_date"}


def test_multiselect_with_allowed_options_requires_source_separator() -> None:
    with pytest.raises(ValueError, match="multi_select_separator"):
        parse_codebook(
            codebook_csv(
                [
                    {
                        "variable": "choices",
                        "question_type": "multi_select",
                        "allowed_values": "A|B|C",
                    }
                ]
            ),
            ["choices"],
        )


def test_codebook_rejects_duplicate_unknown_and_unusable_reverse_scoring() -> None:
    duplicate = codebook_csv(
        [{"variable": "Q1"}, {"variable": "Q1"}]
    )
    with pytest.raises(ValueError, match="重複欄位"):
        parse_codebook(duplicate, ["Q1"])

    unknown = codebook_csv([{"variable": "missing_column"}])
    with pytest.raises(ValueError, match="不存在於資料檔"):
        parse_codebook(unknown, ["Q1"])

    reverse_without_range = codebook_csv(
        [{"variable": "Q1", "scale_name": "S", "reverse_scored": "yes"}]
    )
    with pytest.raises(ValueError, match="min_value/max_value"):
        parse_codebook(reverse_without_range, ["Q1"])


def test_scale_diagnostics_reverse_explicitly_mapped_items() -> None:
    data = pd.DataFrame(
        {
            "Q1": [1, 2, 3, 4],
            "Q2": [4, 3, 2, 1],
            "Q3": [4, 3, 2, 1],
        }
    )
    codebook = parse_codebook(
        codebook_csv(
            [
                {
                    "variable": "Q1",
                    "question_type": "numeric",
                    "min_value": "1",
                    "max_value": "4",
                    "scale_name": "Service",
                },
                {
                    "variable": "Q2",
                    "question_type": "numeric",
                    "min_value": "1",
                    "max_value": "4",
                    "scale_name": "Service",
                    "reverse_scored": "yes",
                },
                {
                    "variable": "Q3",
                    "question_type": "numeric",
                    "min_value": "1",
                    "max_value": "4",
                    "scale_name": "Service",
                    "reverse_scored": "yes",
                },
            ]
        ),
        list(data.columns),
    )

    scales, items = make_scale_diagnostics(data, codebook, list(data.columns))

    assert scales.loc[0, "題目數"] == 3
    assert scales.loc[0, "完整作答數"] == 4
    assert scales.loc[0, "Cronbach's alpha"] == pytest.approx(1.0)
    reverse_rows = items.loc[items["題目欄位"].isin(["Q2", "Q3"])]
    assert reverse_rows["反向計分"].all()
    assert reverse_rows["修正題目－總分相關"].tolist() == pytest.approx([1.0, 1.0])
    assert items["刪除此題後 alpha"].tolist() == pytest.approx([1.0, 1.0, 1.0])


def test_header_only_template_is_a_valid_empty_codebook() -> None:
    codebook = parse_codebook(
        (",".join(CODEBOOK_COLUMNS) + "\n").encode("utf-8-sig"),
        ["Q1"],
    )
    assert codebook.empty


def test_empty_codebook_file_has_a_clear_validation_error() -> None:
    with pytest.raises(ValueError, match="UTF-8"):
        parse_codebook(b"\n", ["Q1"])
