"""One HTML file that describes the data without individual or open-ended answers."""

from __future__ import annotations

import html
import json

import pandas as pd

from .answers import FINDING_COLUMNS
from .i18n import HTML_LANGUAGE, RIGHT_TO_LEFT, localize_frame, translate
from .review import Review
from .scripts import template
from .variables import score_table

PAGE = """<!doctype html>
<html lang="{language}" dir="{direction}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
{style}</style>
</head>
<body>
<h1>{title}</h1>
<p>{facts}</p>
<div class="note">{note}</div>
{sections}
<h2>{settings_title}</h2>
<pre>{settings}</pre>
<h2>{reminders_title}</h2>
<ul>
{reminders}
</ul>
</body>
</html>"""
REMINDERS = (
    "相同作答可能合理；缺失與重複標記都需要配合問卷及資料蒐集流程複核。",
    "匯入後請核對反向題、量尺編碼、缺失值定義、權重及抽樣設計。",
    "此報告不列出逐筆作答或開放題原文；分享前仍請檢查檔名、題目名稱與答案類別是否含個人資訊。",
    "分析套件中的 CSV 會包含所選題目的逐筆答案。",
)


def report_html(review: Review, lang: str = "zh") -> bytes:
    nothing = "目前沒有可列出的項目。"
    # title, note, table, what to say when it is empty
    sections: list[tuple[str, str, pd.DataFrame | None, str]] = [
        ("匯入提醒", "", review.notices, "沒有發現會影響題目型態的內容。"),
        ("題目缺失與作答概況", "", review.profile, nothing),
        ("描述統計", "", review.descriptive, nothing),
        ("答案類別次數", "開放題原文、只出現一次的文字答案，以及類似電話或編號的大數值不會列出。", review.frequencies, nothing),
        ("待人工複核清單", "", review.flags, "依目前設定，沒有資料列觸發複核標記。"),
        ("題目字典檢查明細", "", review.findings[FINDING_COLUMNS], "沒有題目字典規則觸發複核；未套用的欄位不在此檢查範圍。"),
        ("本次題目字典設定", "", review.codebook, "本次分析未套用題目字典。"),
        (
            "量表信度摘要",
            "Cronbach's alpha 僅為描述性診斷，受題數、樣本與量尺設定影響；沒有通用門檻可單獨判定量表品質。",
            review.scales.reliability, "未提供至少兩題的數值量表設定。",
        ),
        ("量表分數", "分數依下表的方式計算，反向題已先轉向。", score_table(review, lang), "沒有可計分的量表。"),
        ("量表計算說明", "", review.scales.notes, "沒有需要說明的量表。"),
        ("量表題目診斷", "", review.scales.items, "沒有可計算的量表題目診斷。"),
    ]

    def text(message: str) -> str:
        return html.escape(translate(message, lang), quote=False)

    def section(title: str, note: str, table: pd.DataFrame | None, empty: str) -> str:
        content = f"<p>{text(empty)}</p>" if table is None or table.empty else localize_frame(table, lang).to_html(
            index=False, border=0, escape=True, classes="data-table", na_rep=""
        )
        return f"<h2>{text(title)}</h2>\n" + (f"<p>{text(note)}</p>\n" if note else "") + content

    facts = (
        ("輸入檔：", review.survey.name), ("資料列：", f"{len(review.survey.frame):,}"),
        ("題目欄位：", f"{len(review.options.items):,}"), ("待人工複核列：", f"{len(review.flags):,}"),
    )
    return PAGE.format(
        language=HTML_LANGUAGE[lang], direction="rtl" if lang in RIGHT_TO_LEFT else "ltr",
        title=text("問卷資料描述報告"), style=template("report.css"),
        facts="<br>\n".join(f"<strong>{text(label)}</strong>{html.escape(value)}" for label, value in facts),
        note=text("此報告呈現描述性統計與複核線索，不判定答卷效度、不自動排除個案，也不取代研究者的資料分析計畫。"),
        sections="\n".join(section(*entry) for entry in sections),
        settings_title=text("重現設定"),
        settings=html.escape(json.dumps(review.settings, ensure_ascii=False, indent=2)),
        reminders_title=text("判讀提醒"), reminders="\n".join(f"<li>{text(item)}</li>" for item in REMINDERS),
    ).encode("utf-8")
