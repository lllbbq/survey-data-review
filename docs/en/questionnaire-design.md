[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/questionnaire-design.md)

# Design a questionnaire

This separate feature helps researchers who have not collected data yet. Data processing neither needs nor mentions it.

> [!IMPORTANT]
> The rules of your institution, supervisor, and ethics board come before any advice given here.

## On the web page

Open **Design a questionnaire** at the top of the page.

| Step | Content |
|:---|:---|
| **1. Study** | Title, purpose, respondents, language, mode, and ethics review |
| **2. Questions** | Answer scales, questions, constructs, and their role in the study |
| **3. Consent** | What respondents read before they agree |
| **4. Check and download** | Points to correct or consider, and the finished files |

![Step 2: the answer scale and the table of questions](../images/design-questions.png)

The last step separates what must be corrected from what needs your judgment. You can preview a Word draft at any time and save the design as JSON to continue later.

![Step 4: points to consider before the files are created](../images/design-check.png)

Options without codes are numbered in order. An option worded as a number gets that number as its code, so `0 | 1 | 2 | 3 or more` becomes 0, 1, 2, and 3.

The questionnaire can be written in Korean, Traditional or Simplified Chinese, or English. Check results are shown in English or Chinese.

## What you get

| File | Content |
|:---|:---|
| `questionnaire.docx` | The questionnaire, ready to print or send |
| `google_forms.gs` | A script that creates the form in Google Forms |
| `codebook.csv` | The codebook for the answers you will collect |
| `data_entry_template.csv` | A table for entering paper answers |
| `question_sources.csv` | The source of every question |
| `research_model.json` | Constructs, roles, and hypotheses |
| `design_report.md` | Notes for the researcher |
| `questionnaire.json` | The design, to open again |

The Google Forms script does not skip questions by itself, and the form stays closed until you open it.

## After collecting data

In the last step, open **Data collected? Create the matching codebook** and upload the data file. Then use that codebook under **Prepare data**.

## For AI agents

Use this only when the researcher asks for help with writing a questionnaire, and never suggest it while working with collected data. Each call prints one JSON object.

~~~bash
survey-design start
survey-design check draft.json --preview draft.docx
survey-design build draft.json --out questionnaire --confirm TOKEN
survey-design link responses.csv --design questionnaire --codebook codebook.csv
~~~

1. `start` returns questions for the researcher, advice with sources, and the draft format. Ask the questions first.
2. Write the draft as JSON. Every rating item needs a source that you opened, or `self_made`. Have the researcher confirm permission for copyrighted scales.
3. `check` finds missing consent text, missing sources, double questions, leading wording, double negatives, overlapping options, sensitive questions that cannot be skipped, constructs with too few items, and long questionnaires. Correct errors, discuss warnings, and read every question yourself: the wording rules cover Korean, Chinese, and English only, miss things, and raise false alarms.
4. Show the researcher the preview and every entry in `decisions`. Run `build` with the token only after approval.
5. When answers come in, `link` matches the columns to the design, writes the codebook for that file, and lists rows without a record of consent.
