"""Turn an approved draft into a questionnaire and the files the analysis needs later."""

from __future__ import annotations

import io
import json
import zipfile

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .. import codebook, models
from ..files import csv_export
from ..guides import SOURCE_COLUMNS
from .draft import construct_of, minutes, questions_of
from .rules import tell
from .text import CONSENT_FIELDS, PRINCIPLES, RESPONDENT

CONSENT_CODE = "CONSENT"
PAGE_WIDTH = 17.0  # A4 less two 2 cm margins
LIMITS = (("low", "minimum"), ("high", "maximum"))
CODEBOOK_TYPES = {
    "scale": "numeric", "number": "numeric", "single": "single_select", "multi": "multi_select", "text": "text", "date": "date",
}


# The questionnaire as a Word file


def _circled(code: int) -> str:
    return chr(0x2460 + code - 1) if 1 <= code <= 20 else ("⓪" if code == 0 else f"({code})")


def _shade(cell, color: str) -> None:
    shading = OxmlElement("w:shd")
    for name, value in (("val", "clear"), ("color", "auto"), ("fill", color)):
        shading.set(qn(f"w:{name}"), value)
    cell._tc.get_or_add_tcPr().append(shading)


def _field(paragraph, name: str) -> None:
    for kind, text in (("begin", None), (None, name), ("end", None)):
        run = paragraph.add_run()
        if kind:
            mark = OxmlElement("w:fldChar")
            mark.set(qn("w:fldCharType"), kind)
        else:
            mark = OxmlElement("w:instrText")
            mark.text = text
        run._r.append(mark)


class _Writer:
    def __init__(self, spec: dict, draft: bool) -> None:
        self.spec, self.words = spec, RESPONDENT[spec["language"]]
        self.doc = Document()
        self.numbers = {
            question["code"]: number
            for number, question in enumerate(questions_of(spec), start=1)
        }
        page = self.doc.sections[0]
        page.page_width, page.page_height = Cm(21), Cm(29.7)
        page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(2)
        for name, size, before, after in (
            ("Normal", 11, 0, 4), ("Title", 18, 0, 10), ("Heading 1", 14, 16, 6),
        ):
            self._style(name, size, before, after)
        zoom = self.doc.settings.element.find(qn("w:zoom"))
        if zoom is not None:
            zoom.set(qn("w:percent"), "100")
        self.doc.core_properties.title = spec["title"]
        self.doc.core_properties.author = ""
        self.doc.core_properties.comments = ""
        footer = page.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _field(footer, "PAGE")
        footer.add_run(" / ")
        _field(footer, "NUMPAGES")
        if draft:
            header = page.header.paragraphs[0]
            header.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = header.add_run(self.words["draft"])
            run.bold, run.font.color.rgb = True, RGBColor(0xB0, 0x20, 0x20)

    def _style(self, name: str, size: int, before: int, after: int) -> None:
        style = self.doc.styles[name]
        style.font.name, style.font.size = self.words["font"], Pt(size)
        style.font.color.rgb = RGBColor(0, 0, 0)
        properties = style.element.get_or_add_rPr()
        fonts = properties.find(qn("w:rFonts"))
        for theme in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{theme}"), None)
        for kind in ("ascii", "hAnsi", "eastAsia"):
            fonts.set(qn(f"w:{kind}"), self.words["font"])
        for old in properties.findall(qn("w:lang")):
            properties.remove(old)
        language = OxmlElement("w:lang")
        language.set(qn("w:val"), self.words["locale"])
        language.set(qn("w:eastAsia"), self.words["locale"])
        properties.append(language)
        layout = style.paragraph_format
        layout.space_before, layout.space_after = Pt(before), Pt(after)
        layout.keep_with_next = name != "Normal"
        if name == "Title":
            layout.alignment = WD_ALIGN_PARAGRAPH.CENTER
            border = style.element.get_or_add_pPr().find(qn("w:pBdr"))
            if border is not None:
                border.getparent().remove(border)

    def paragraph(self, text: str = "", bold: bool = False, indent: float = 0, keep: bool = False):
        paragraph = self.doc.add_paragraph()
        for number, line in enumerate(text.split("\n")):
            run = paragraph.add_run(line)
            run.bold = bold
            if number < text.count("\n"):
                run.add_break()
        paragraph.paragraph_format.left_indent = Cm(indent)
        paragraph.paragraph_format.keep_with_next = keep
        return paragraph

    def build(self) -> bytes:
        spec, words = self.spec, self.words
        self.doc.add_paragraph(spec["title"], style="Title")
        self.doc.add_paragraph(words["consent_title"], style="Heading 1")
        for name in CONSENT_FIELDS:
            if spec["consent"][name]:
                paragraph = self.paragraph()
                paragraph.add_run(f"{words[name]}: ").bold = True
                for number, line in enumerate(spec["consent"][name].split("\n")):
                    if number:
                        paragraph.add_run().add_break()
                    paragraph.add_run(line)
        question = self.paragraph(words["consent_question"], bold=True, keep=True)
        question.paragraph_format.space_before = Pt(8)
        self.paragraph(f"□ {words['agree']}        □ {words['disagree']}", indent=0.6)
        for section in spec["sections"]:
            self.doc.add_paragraph(section["title"], style="Heading 1")
            if section["instructions"]:
                self.paragraph(section["instructions"], keep=True)
            questions, position = section["questions"], 0
            while position < len(questions):
                group = [questions[position]]
                if group[0]["type"] == "scale" and not group[0]["show_if"]:
                    for following in questions[position + 1:]:
                        if following["scale"] != group[0]["scale"] or following["show_if"]:
                            break
                        group.append(following)
                if group[0]["type"] == "scale":
                    self._condition(group[0])
                    self._grid(group)
                else:
                    self._single(group[0])
                position += len(group)
        closing = self.paragraph(spec["closing"] or words["closing"], bold=True)
        closing.alignment = WD_ALIGN_PARAGRAPH.CENTER
        closing.paragraph_format.space_before = Pt(18)
        stream = io.BytesIO()
        self.doc.save(stream)
        return _same_bytes(stream.getvalue())

    def _condition(self, question: dict) -> None:
        if question["show_if"]:
            note = self.paragraph(condition_text(self.spec, question, self.numbers), indent=0.6, keep=True)
            note.runs[0].italic = True
            note.paragraph_format.space_before = Pt(8)

    def _grid(self, questions: list[dict]) -> None:
        options = questions[0]["options"]
        width = min(1.9, 9.5 / len(options))
        table = self.doc.add_table(rows=1, cols=len(options) + 1, style="Table Grid")
        table.alignment, table.autofit = WD_TABLE_ALIGNMENT.CENTER, False
        widths = [PAGE_WIDTH - width * len(options)] + [width] * len(options)
        head = table.rows[0]
        mark = OxmlElement("w:tblHeader")
        mark.set(qn("w:val"), "true")
        head._tr.get_or_add_trPr().append(mark)
        self._cell(head.cells[0], self.words["item"], 10, bold=True)
        for cell, option in zip(head.cells[1:], options):
            self._cell(cell, option["label"], 9, bold=True, center=True)
        for cell in head.cells:
            _shade(cell, "EDEDED")
        for question in questions:
            row = table.add_row()
            text = f"{self.numbers[question['code']]}. {question['text']}"
            if not question["required"]:
                text += f" ({self.words['optional']})"
            self._cell(row.cells[0], text, 10.5)
            for cell, option in zip(row.cells[1:], options):
                self._cell(cell, _circled(option["code"]), 12, center=True)
        for row in table.rows:
            whole = OxmlElement("w:cantSplit")
            whole.set(qn("w:val"), "true")
            row._tr.get_or_add_trPr().append(whole)
            for cell, size in zip(row.cells, widths):
                cell.width = Cm(size)
        for column, size in zip(table.columns, widths):
            column.width = Cm(size)
        # Do not leave the heading with a single item at the foot of a page.
        for row in table.rows[:min(3, len(table.rows) - 1)]:
            for cell in row.cells:
                cell.paragraphs[0].paragraph_format.keep_with_next = True
        self.paragraph().paragraph_format.space_after = Pt(2)

    def _cell(self, cell, text: str, size: float, bold: bool = False, center: bool = False) -> None:
        paragraph = cell.paragraphs[0]
        run = paragraph.add_run(text)
        run.font.size, run.bold = Pt(size), bold
        paragraph.paragraph_format.space_before = paragraph.paragraph_format.space_after = Pt(3)
        if center:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cell.vertical_alignment = 1

    def _single(self, question: dict) -> None:
        words, kind = self.words, question["type"]
        self._condition(question)
        notes = [words[kind]] if kind in {"single", "multi"} else []
        if not question["required"]:
            notes.append(words["optional"])
        if limits := {name: codebook.shown(question[key]) for name, key in LIMITS if question[key] is not None}:
            notes.append(words["range" if len(limits) == 2 else "at_least" if "low" in limits else "at_most"].format(**limits))
        head = self.paragraph(f"{self.numbers[question['code']]}. {question['text']}", bold=True, keep=True)
        if not question["show_if"]:
            head.paragraph_format.space_before = Pt(8)
        if notes:
            head.add_run(f" ({', '.join(notes)})")
        if kind in {"single", "multi"}:
            mark = "○" if kind == "single" else "□"
            labels = [
                f"{mark} {option['label']}" + (" ____________" if option["open"] else "")
                for option in question["options"]
            ]
            # Short lists fit on one line; longer ones are easier to read stacked.
            if len(labels) <= 6 and sum(map(len, labels)) <= 48:
                self.paragraph("      ".join(labels), indent=0.6)
            else:
                for number, label in enumerate(labels, start=1):
                    line = self.paragraph(label, indent=0.6, keep=number < len(labels))
                    line.paragraph_format.space_after = Pt(2)
        elif kind == "number":
            self.paragraph("____________", indent=0.6)
        elif kind == "date":
            self.paragraph(words["date"], indent=0.6)
        else:
            for _ in range(3):
                self.paragraph("_" * 70, indent=0.6)


def _same_bytes(content: bytes) -> bytes:
    """Drop the time stamps in the archive, so the same draft gives the same file."""
    target = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(target, "w") as output:
        for name in source.namelist():
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            output.writestr(entry, source.read(name))
    return target.getvalue()


def condition_text(spec: dict, question: dict, numbers: dict[str, int]) -> str:
    target = next(q for q in questions_of(spec) if q["code"] == question["show_if"]["question"])
    chosen = set(map(str, question["show_if"]["any_of"]))
    labels = [f"「{o['label']}」" if spec["language"].startswith("zh") else f"'{o['label']}'"
              for o in target["options"] if str(o["code"]) in chosen]
    return RESPONDENT[spec["language"]]["only_if"].format(
        number=numbers[target["code"]], answers=", ".join(labels)
    )


def questionnaire_docx(spec: dict, draft: bool = False) -> bytes:
    return _Writer(spec, draft).build()


# The same questionnaire as a Google Forms script


def form_title(code: str, text: str) -> str:
    """The export uses this as the column name, so the code ties answers to the """
    return f"{code}. {' '.join(text.split())}"


def fits_linear_scale(options: list[dict]) -> bool:
    """Google Forms accepts a lower bound of 0 or 1 and an upper bound of 3 to 10."""
    codes = [option["code"] for option in options]
    return (
        codes == list(range(codes[0], codes[0] + len(codes)))
        and codes[0] in {0, 1} and 3 <= codes[-1] <= 10
    )


def google_forms_script(spec: dict) -> bytes:
    words = RESPONDENT[spec["language"]]
    numbers = {q["code"]: n for n, q in enumerate(questions_of(spec), start=1)}

    def js(value: object) -> str:
        text = json.dumps(value, ensure_ascii=False)
        return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    consent = "\n\n".join(
        f"{words[name]}: {spec['consent'][name]}" for name in CONSENT_FIELDS if spec["consent"][name]
    )
    lines = [
        "// Creates the questionnaire as a Google Form in your own account.",
        "// 1. Open https://script.google.com, start a new project, and paste this file.",
        "// 2. Run createQuestionnaire, then open the addresses in the execution log.",
        "// 3. Check every page. The form does not accept answers until you turn that on.",
        "function createQuestionnaire() {",
        f"  var form = FormApp.create({js(spec['title'])});",
        f"  form.setDescription({js(consent)});",
        "  form.setCollectEmail(false);",
        "  form.setProgressBar(true);",
        f"  form.setConfirmationMessage({js(spec['closing'] or words['closing'])});",
        "  form.setAcceptingResponses(false);",
        "  var consent = form.addMultipleChoiceItem();",
        f"  consent.setTitle({js(form_title(CONSENT_CODE, words['consent_question']))}).setRequired(true);",
        "  var page, item;",
    ]
    for position, section in enumerate(spec["sections"]):
        lines.append("")
        lines.append(f"  page = form.addPageBreakItem().setTitle({js(section['title'])});")
        if section["instructions"]:
            lines.append(f"  page.setHelpText({js(section['instructions'])});")
        if position == 0:
            lines += [
                "  consent.setChoices([",
                f"    consent.createChoice({js(words['agree'])}, page),",
                f"    consent.createChoice({js(words['disagree'])}, FormApp.PageNavigationType.SUBMIT)",
                "  ]);",
            ]
        for question in section["questions"]:
            lines += _form_item(spec, question, numbers, js)
    lines += [
        "",
        '  Logger.log("Edit: " + form.getEditUrl());',
        '  Logger.log("Respond: " + form.getPublishedUrl());',
        "}",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _form_item(spec: dict, question: dict, numbers: dict[str, int], js) -> list[str]:
    kind, options = question["type"], question["options"]
    help_text = []
    if question["show_if"]:
        help_text.append(condition_text(spec, question, numbers))
    linear = kind == "scale" and fits_linear_scale(options)
    if linear:
        maker = "addScaleItem"
        help_text.append(" / ".join(f"{o['code']} = {o['label']}" for o in options))
    else:
        maker = {
            "scale": "addMultipleChoiceItem", "single": "addMultipleChoiceItem",
            "multi": "addCheckboxItem", "number": "addTextItem", "date": "addDateItem",
            "text": "addParagraphTextItem",
        }[kind]
    lines = [
        f"  item = form.{maker}();",
        f"  item.setTitle({js(form_title(question['code'], question['text']))});",
    ]
    if help_text:
        lines.append(f"  item.setHelpText({js(chr(10).join(help_text))});")
    required = question["required"] and not question["show_if"]
    lines.append(f"  item.setRequired({js(required)});")
    if linear:
        lines.append(f"  item.setBounds({options[0]['code']}, {options[-1]['code']});")
        lines.append(f"  item.setLabels({js(options[0]['label'])}, {js(options[-1]['label'])});")
    elif options:
        lines.append(f"  item.setChoiceValues({js([o['label'] for o in options if not o['open']])});")
        if any(option["open"] for option in options):
            lines.append("  item.showOtherOption(true);")
    elif kind == "number":
        low, high = question["minimum"], question["maximum"]
        rule = "requireNumber()"
        if low is not None and high is not None:
            rule = f"requireNumberBetween({codebook.shown(low)}, {codebook.shown(high)})"
        elif low is not None:
            rule = f"requireNumberGreaterThanOrEqualTo({codebook.shown(low)})"
        elif high is not None:
            rule = f"requireNumberLessThanOrEqualTo({codebook.shown(high)})"
        lines.append(f"  item.setValidation(FormApp.createTextValidation().{rule}.build());")
    return lines


# Files for the analysis


def codebook_rows(
    spec: dict, columns: dict[str, str] | None = None, labelled: set[str] | None = None
) -> pd.DataFrame:
    """One row per question. ``columns`` maps codes to the names in an export.

    ``labelled`` holds the codes whose answers arrived as option labels, not codes.
    """
    scored = construct_of(spec)
    rows = []
    for question in questions_of(spec):
        code = question["code"]
        if columns is not None and code not in columns:
            continue
        rows.append({
            **dict.fromkeys(codebook.COLUMNS, ""),
            "variable": code if columns is None else columns[code],
            "question_text": question["text"],
            "question_type": CODEBOOK_TYPES[question["type"]],
            "required": "true" if question["required"] and not question["show_if"] else "false",
            "short_name": code if codebook.usable_name(code) else "",
            "attention_answer": "" if question["attention_answer"] is None else str(question["attention_answer"]),
            **_answer_rules(question, code in (labelled or ())),
        })
        if question["type"] == "scale" and question["attention_answer"] is None and code in scored:
            rows[-1] |= {"scale_name": scored[code], "reverse_scored": "true" if question["reverse"] else "false"}
    return pd.DataFrame(rows, columns=list(codebook.COLUMNS))


def _answer_rules(question: dict, labelled: bool) -> dict[str, str]:
    """Which answers a question allows, and which number each wording stands for."""
    kind, options = question["type"], question["options"]
    if kind == "number":
        ends = (("min_value", question["minimum"]), ("max_value", question["maximum"]))
        return {name: "" if value is None else codebook.shown(value) for name, value in ends}
    codes = [str(option["code"]) for option in options]
    if kind == "multi":
        # Text typed into an open option cannot be listed in advance.
        open_ended = any(option["open"] for option in options)
        shown = [option["label"] for option in options] if labelled else codes
        return {"multi_select_separator": "," if labelled else ";", "allowed_values": "" if open_ended else "|".join(shown)}
    if kind not in {"scale", "single"}:
        return {}
    # Accepts codes and wording alike, and labels the codes in SPSS. Text typed into an
    # open option counts as that option.
    typed = [f"*={option['code']}" for option in options if option["open"]][:1]
    rules = {
        "allowed_values": "|".join(codes),
        "value_codes": "|".join([f"{option['label']}={option['code']}" for option in options] + typed),
    }
    if kind == "scale":
        numbers = [option["code"] for option in options]
        rules |= {"min_value": str(min(numbers)), "max_value": str(max(numbers))}
    return rules


def source_rows(spec: dict, columns: dict[str, str] | None = None) -> list[dict[str, str]]:
    rows = []
    for question in questions_of(spec):
        code, source = question["code"], question["source"]
        if columns is not None and code not in columns:
            continue
        entry = dict.fromkeys(SOURCE_COLUMNS, "")
        entry.update(variable=code if columns is None else columns[code], question_text=question["text"])
        if source:
            entry.update({key: source[key] for key in ("source_scale", "citation", "source_url", "match", "note")})
        else:
            entry.update(match="self_made", note="background or single question")
        rows.append(entry)
    return rows


def report(spec: dict, issues: list[dict], lang: str) -> str:
    zh = lang.startswith("zh")
    study = spec["study"]
    scored = construct_of(spec)
    owner = {
        item: entry["name"] for entry in (spec["model"] or {}).get("constructs", []) for item in entry["items"]
    }

    def cell(value: object) -> str:
        return " ".join(str(value).split()).replace("|", "\\|") or "—"

    lines = [
        "# " + ("問卷設計說明（研究者用）" if zh else "Questionnaire design notes (for the researcher)"), "",
        ("> 這份說明含構面、反向題和來源，不要給受訪者看。" if zh else
         "> This contains constructs, reverse items, and sources. Do not show it to respondents."), "",
        f"- {'問卷' if zh else 'Questionnaire'}: {spec['title']}",
        f"- {'研究目的' if zh else 'Purpose'}: {study['purpose']}",
        f"- {'對象' if zh else 'Population'}: {study['population']}",
        f"- {'題數' if zh else 'Questions'}: {len(questions_of(spec))}",
        f"- {'粗估時間' if zh else 'Rough time'}: {minutes(spec)} "
        + ("分鐘（依題型概算，請以預試的實際時間為準）" if zh else "minutes (from question types; use the pilot's real time)"),
        "",
    ]
    if spec["model"]:
        lines += ["## " + ("研究模型" if zh else "Research model"), "", *models.describe(spec["model"], lang), ""]
    lines += [
        "## " + ("題目對照表" if zh else "Questions"), "",
        "| 代碼 | 題目 | 題型 | 構面或變數 | 反向 | 來源 |" if zh else "| Code | Question | Type | Construct or variable | Reverse | Source |",
        "|---|---|---|---|---|---|",
    ]
    for question in questions_of(spec):
        source = question["source"]
        origin = "" if source is None else source["match"] + (f": {source['citation']}" if source["citation"] else "")
        reverse = question["reverse"] and question["code"] in scored
        lines.append("| " + " | ".join(map(cell, (
            question["code"], question["text"], question["type"], owner.get(question["code"], ""),
            ("是" if zh else "yes") if reverse else "", origin,
        ))) + " |")
    lines += ["", "## " + ("尚待處理的提醒" if zh else "Open points"), ""]
    told = tell(issues, lang)
    lines += [f"- **{entry['where'] or '—'}**: {entry['message']}" for entry in told] or ["—"]
    lines += ["", "## " + ("發放前檢查" if zh else "Before you distribute"), ""]
    advice = [en if not zh else text for stage, text, en, _, _ in PRINCIPLES if stage == "test"]
    advice += (
        ["取得指導教授與倫理審查的確認。", "檢查 Google Forms 腳本產生的每一頁，再手動開放作答。",
         "確認表單沒有收集電子郵件或 IP，除非同意說明已交代。", "若之後修改了題目，重新產生整套檔案，讓問卷和題目字典保持一致。"] if zh else
        ["Get the approval of your supervisor and the ethics board.", "Check every page the Google Forms script creates, then open it for answers yourself.",
         "Make sure the form collects no email or IP address unless the consent text says so.", "If you change a question later, build the files again so the questionnaire and codebook still match."]
    )
    lines += [f"- [ ] {item}" for item in advice]
    lines += [
        "", "## " + ("回收資料後" if zh else "After collecting the data"), "",
        ("執行 `survey-design link 資料檔 --design 這個資料夾 --codebook codebook_linked.csv`，工具會對應欄位並產生題目字典，"
         "題目來源和研究模型不必再問一次。請保留表單中的題目代碼（例如「TR1. …」），對應時需要它。" if zh else
         "Run `survey-design link DATA --design THIS_FOLDER --codebook codebook_linked.csv`. It matches the columns and writes "
         "the codebook, and the question sources and research model need not be asked again. Keep the question codes in the form "
         "(such as \"TR1. …\"), because the match relies on them."), "",
        ("紙本資料請用 `data_entry_template.csv` 登錄：選擇題填代碼，複選題用分號隔開代碼，`CONSENT` 填 1（同意）或 2（不同意）。" if zh else
         "Enter paper answers in `data_entry_template.csv`: use option codes, separate multi-select codes with semicolons, and put 1 (agrees) or 2 (does not) in `CONSENT`."),
    ]
    return "\n".join(lines) + "\n"


def package_files(spec: dict, issues: list[dict], lang: str) -> dict[str, bytes]:
    header = [CONSENT_CODE] + [question["code"] for question in questions_of(spec)]
    files = {
        "questionnaire.docx": questionnaire_docx(spec),
        "google_forms.gs": google_forms_script(spec),
        "design_report.md": report(spec, issues, lang).encode("utf-8"),
        "codebook.csv": csv_export(codebook_rows(spec)),
        "question_sources.csv": csv_export(pd.DataFrame(source_rows(spec), columns=list(SOURCE_COLUMNS))),
        "data_entry_template.csv": csv_export(pd.DataFrame(columns=header)),
        "questionnaire.json": (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }
    if spec["model"]:
        files["research_model.json"] = (
            json.dumps(spec["model"], ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
    return files
