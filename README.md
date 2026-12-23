# Survey Data Review

[繁體中文說明](README.zh-TW.md)

Survey Data Review turns the raw file exported by a survey platform into checked, documented data for SPSS, AMOS, R, Python, and MATLAB. It reads exports from Wenjuanxing, Google Forms, SurveyMonkey, and similar services, points out responses that deserve a closer look, turns worded answers into scores, calculates scales, and checks its own output before you get it. It runs on your own computer.

It can be used in two ways, and the same file and settings give exactly the same data:

- **The web page**, for working by hand.
- **The `survey-data-review` command**, for [AI agents and scripts](#use-from-an-ai-agent-or-script).

A separate feature helps you [design a questionnaire](#design-a-questionnaire) before collecting data.

The pages and the report come in English, Chinese (Traditional and Simplified), Korean, Japanese, Spanish, French, German, Portuguese, and Arabic. Translations other than English and Chinese were written by an AI and have not been proofread by native speakers; a few error messages about the codebook format exist in Chinese and English only. Item names and answers always keep their original language. The tool never judges a response invalid and never deletes one.

> **Project status:** Early prototype. The checks are descriptive heuristics, not a validated questionnaire-quality instrument.

## Start

You need Python 3.10 or newer.

~~~bash
git clone https://github.com/lllbbq/survey-data-review.git
cd survey-data-review
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

Open the local address that Streamlit prints. Start it from the project folder, so that the appearance settings in `.streamlit/config.toml` apply. The menu at the top right changes the language.

To look around without your own data, press **Try it with sample data**. The pictures below show that sample.

## Use the web page

### 1. Import

Choose the file exported by the survey platform. Check that the column names and the first five responses look right. If they do not, open **Something wrong? Adjust the import settings** and choose the worksheet, the row with the column names, the encoding, or the separator. See [supported files](#input-from-online-survey-platforms).

![Import: a sample file with 120 responses and 14 columns, with its first five rows](docs/images/import.png)

### 2. Items

Tell the tool what each column is. A draft is already filled in, and you correct it in the table.

1. Answer the suggestions at the top: whether worded answers should become scores, and whether a value such as 99 means no answer. Nothing is applied until you press the button.
2. To get scale scores and Cronbach's alpha, give the items of one scale the same name under **Scale**.
3. For a reverse-scored item, tick **Reverse** and fill in **Minimum** and **Maximum**.
4. Under **Export**, untick columns you do not need. The respondent ID is used only to find repeated IDs and is never exported.

**Show more columns** holds the scores for wording, the separator of multi-select items, short variable names, and other rules. A codebook saved earlier or written by an AI agent can be loaded with **Use an existing codebook**.

![Items: two suggestions to confirm, and the table that describes each column](docs/images/items.png)

### 3. Check

Each circle is one response; filled circles deserve a look. The table gives the reason and the row number in the original file. A flag is only a prompt: the tool never judges a response invalid and never deletes one. **Adjust the thresholds** changes when a response is flagged. Further down are the item overview, answers that break a rule, and the scale figures.

![Check: 13 of 120 responses are marked, with the reason for each](docs/images/check.png)

### 4. Download

Tick the box to confirm that you will protect the individual answers, then download the package. It holds an SPSS `.sav` file, data files and scripts for the other programs, a report, and a description of every variable. All files are read back and recalculated first; if anything differs, you get an error instead of a package. See [what the package contains](#r-python-spss-amos-and-matlab-outputs).

Keep the **Codebook** and **Settings** files. With the original file, they let you or an AI agent repeat the same work.

![Download: the files for each program and the button for the whole package](docs/images/download.png)

The descriptive report contains no individual or open-ended answers and can be printed to PDF:

![The descriptive report: missing and answered items](docs/images/report.png)

## Design a questionnaire

The page **Design a questionnaire** and the `survey-design` command help you write a questionnaire before collecting data. Fill in the study, the questions, and the consent text. The last step lists what must be corrected and what needs your judgment, then creates a Word questionnaire, a Google Forms script, and a codebook. Data processing neither depends on this feature nor mentions it. See [DESIGN.md](DESIGN.md).

![Design a questionnaire: the last step lists points to consider before the files are created](docs/images/design-check.png)

## Use from an AI agent or script

The `survey-data-review` command runs the same checks as the web page and prints one JSON object per call.

~~~bash
python -m pip install .
survey-data-review guide responses.csv
survey-data-review inspect responses.csv --codebook-draft codebook.csv
survey-data-review validate responses.csv --codebook codebook.csv --id-column ID
survey-data-review build responses.csv --codebook codebook.csv --id-column ID --out package --confirm TOKEN
~~~

### Three guides, for the agent only

`guide` returns work instructions for the agent. The guides block no command, and the web page never shows them. Anything the researcher has to answer is asked once, together with the other decisions before a build.

1. **Response quality**: `quality` finds answers that repeat each other, are unrelated, or have unusual timing. The agent records its judgment, and the researcher is asked only when the irregularities are clear. The check cannot tell whether an AI filled in the survey: in our trials it noticed random answers, copied rows, and batch-made data, but not simulated respondents with consistent personalities.
2. **Question source**: along with the other decisions, the researcher may ask for a check against published scales, or ignore the question. The agent then looks up each question and records its source; the tool itself does not search the web.
3. **Research model**: the agent infers it from the questions, to check that the scales in the codebook fit. The researcher is asked only when the two disagree. The tool does not run the model.

Results are kept beside the data in `responses.csv.guides.json` and tied to the file's content. `guides_not_done` in `manifest.json` names the guides nobody worked through.

### Commands

1. **inspect** describes every column: likely role, question type, safe answer categories, and values that look like missing codes. It can write a codebook draft. Scales, reverse-scored items, and missing codes stay blank for the researcher to decide.
2. **validate** runs every check without writing files and lists the `decisions` the researcher should approve, with a `confirmation_token`.
3. **build** writes the package only when it gets that token. Any change to the data, codebook, or settings changes the token. Without it, the command returns `needs_confirmation`.

The token stops accidental or outdated builds. It cannot prove that a person approved them, so agents should show the decisions to the researcher and wait for an answer.

- **Exit codes:** 0 done, 1 input problem, 2 wrong usage, 3 the researcher must confirm.
- **Privacy:** the JSON leaves out respondent names, contact details, IDs, open-ended answers, and one-off text answers where the tool recognizes them. It does contain column names, counts, row numbers, and repeated answer categories. Detection is a heuristic. Files whose manifest entry has `contains_individual_answers: true` hold the raw answers, so an agent that uses a cloud model should not open them unless the researcher agrees.
- **Repeatable:** `manifest.json` records the source hash, decisions, warnings, and a SHA-256 for every file. Pass the package's `run_config.json` to `--config` to repeat a run. The same input, settings, and version give identical files.
- Settings made on the page can be handed to an agent: download the codebook and `run_config.json`.
- `--lang` sets the language of the report and tables, with the same choices as the page. Messages are in Chinese or English. Add `--pretty` for indented JSON.

## Input from online survey platforms

The app is designed for raw response tables exported by common survey platforms such as Wenjuanxing (Questionnaire Star), Google Forms, and other services. Their help pages describe raw-response exports in Excel/SPSS formats for [Wenjuanxing](https://www.wjx.cn/help/help.aspx?helpid=47), CSV/Google Sheets for [Google Forms](https://support.google.com/docs/answer/139706?hl=en), and XLS/CSV/SPSS for [SurveyMonkey](https://help.surveymonkey.com/en/surveymonkey/analyze/exports/). This app reads those common export formats; it is not connected to platform APIs and does not require a platform-specific account.

Supported file types:

- Text tables: CSV, TSV, and delimited TXT
- Spreadsheets: XLSX, XLSM, XLS, XLSB, and ODS
- Statistical files: SPSS SAV, ZSAV, and POR; Stata DTA; SAS7BDAT and XPT
- JSON records and JSON Lines

Text files support automatic detection and manual selection of UTF-8, UTF-8 with BOM, UTF-16, CP949, EUC-KR, GB18030, Big5, Shift-JIS, Windows-1252, and Latin-1. Delimiters, decimal marks, and thousands separators can also be selected manually. Numeric-looking codes with leading zeroes are kept as text to avoid changing values. Automatic encoding detection is best-effort; confirm that headers and answers display correctly.

Online services vary in preamble rows, header rows, multiple-selection encoding, and export settings. Choose the row that contains the field names when the first row is not the header, using the row number a spreadsheet shows. For exports with two header rows, such as many SurveyMonkey files, set the number of header rows to 2; the app joins them as "question - option" and warns when a second header row looks likely. The three header rows of a Qualtrics export are recognized automatically; the question text becomes the variable labels. The app does not guess whether a comma-separated or multi-column response represents a multiple-choice item, and it does not automatically recode text answers. Password-protected files, highly nested JSON, vendor-specific binary formats, and every service-specific export cannot be guaranteed. When needed, save the responses as a UTF-8 CSV or Excel workbook first.

Statistical formats use [pyreadstat](https://github.com/Roche/pyreadstat), which reads common SPSS, Stata, and SAS files and their variable labels. Excel formats use matching pandas engines.

## Review and report

- Flag rows whose missing-answer percentage reaches a chosen threshold
- Flag rows with the same answer to every answered rating item. Scales with six or more items are checked one by one; shorter scales are checked together with the other rating items, because many real respondents answer three or four related items alike. Fewer than six items in all are checked only if you name them. Scales come from the codebook; without one, the app suggests rating items and you confirm them
- Optionally flag long runs of identical answers, short completion times, and failed attention checks
- Say which items contain stray text that changes how they are analyzed
- Flag exact duplicate answers among complete rows
- Flag repeated respondent IDs when an ID column is selected
- Summarize answered and missing counts, unique answers, and the most-common-answer share for each item
- Download review flags and repeatable JSON settings
- Upload a question codebook to check required fields, allowed options, missing-value codes, and numeric ranges
- Group numeric items into named scales and explicitly mark reverse-scored items to calculate Cronbach's alpha and item diagnostics

The analysis ZIP also includes a standalone HTML data report, a variable profile, response frequencies, and the human-review flag list. Open-ended answers, text answers given only once, and large values that resemble phone or ID numbers are not printed in the report or its frequency table. Check item names and categories before sharing it. Numeric items receive descriptive statistics (mean, standard deviation, median, minimum, maximum); low-cardinality numeric items and repeated text categories also receive counts. The report is descriptive and reproducible; it does not choose a hypothesis, fit a regression/SEM model, assess validity, or make exclusions.

Whitespace-only cells count as missing. Flags are prompts for human review: straightlining may be valid, matching answers do not prove duplicate respondents, and missingness thresholds have no universal interpretation.

### Item settings (the codebook)

The page fills in a draft for every column, and you correct it in the table. When answers use common scale wording or seem to contain missing codes, the page suggests a setting and applies it only when you press the button. Settings can be saved as a CSV, and a codebook written by an AI agent can be loaded.

In the CSV, `variable` must equal the column name in the data file; the other fields have English names. Separate allowed values and missing codes with `|`. Declared missing codes count as missing in the report, the scales, and the software files; `analysis_data.csv` keeps the original values. If text appears in a `numeric` item, answers that are not numbers count as missing and are listed. Date checks use `date_format` when supplied (for example, `%Y-%m-%d`).

To calculate a scale, give its numeric items the same `scale_name`. A reverse-scored item needs `reverse_scored=true` with `min_value` and `max_value`. Cronbach's alpha and the other figures are descriptive; there is no universal passing mark.

### Multi-select items become 0/1 variables

Set the type to `multi_select` and `multi_select_separator` to the separator used in the export. Each option then becomes a 0/1 variable such as `v0007_1`. Options come from `allowed_values`, or else from answers that occur at least twice, so that one respondent's own words never become a variable. Everything else is counted in `v0007_other`. A listed option may contain the separator itself, such as "Web, ads" from Google Forms. Blank answers stay blank, because the file cannot show whether the question was skipped or nothing was chosen. If the platform exports one column per option, those columns are not combined.

### From wording to scores

- **`value_codes`** gives the score or code for each wording: `전혀 그렇지 않다=1|그렇지 않다=2|보통이다=3|그렇다=4|매우 그렇다=5`. Use it for `numeric`, `single_select`, and `categorical` items. In a category item, `*=9` stands for any other answer. Use `#` when the number is part of the answer, as in `5점` or `④ 그렇다`. Answers that are already codes are accepted. Anything else is listed as a finding and left blank in the analysis files.
- `inspect` and the page suggest codes for common wording in English, Chinese, Korean, Japanese, Spanish, French, German, Portuguese, and Arabic, and say when the number of points is uncertain. Suggestions are never applied by themselves.
- **`short_name`** sets a readable variable name such as `SQ1`. Other items are named `v0001`, `v0002`, and so on.
- **Scale scores** (`S01`, `S02`, ...) are added for every `scale_name` whose items are all selected, numeric, and share one range. Reverse-scored items are turned first and saved as a copy ending in `_r`. The default is a mean of complete answers. `--score-method sum` gives totals, and `--score-min-answered 80` lets a mean use rows with at least 80 percent of the items. A sum always needs every item.
- Category items get counts and percentages, but no mean.

### Automatic verification

Before a package is delivered, separate code reads every file back and calculates everything again from the imported answers: conversions, missing codes, reversed items, scale scores, means, standard deviations, and alphas. It also checks row counts, that all CSV files and the SPSS file agree, that every rule-breaking answer is reported, that no unselected column was exported, and that long individual answers appear only in the data files. If anything differs, nothing is written.

~~~bash
survey-data-review verify package --source responses.csv
~~~

This repeats the check later and names any file that was changed. Verification shows that the files agree with the codebook. It cannot show that the codebook itself is right, and it does not run the scripts.

## R, Python, SPSS, AMOS, and MATLAB outputs

Select the questionnaire columns and download a ZIP containing:

- **analysis_data.csv**: all selected item responses with their imported values, in UTF-8, under safe ASCII names such as v0001 and v0002
- **analysis_data_R.csv, _Python.csv, _SPSS.csv, _MATLAB.csv**: the same items with declared missing codes left blank and declared numeric items stored as numbers
- **analysis_data_AMOS.csv**: numeric columns only, for importing as observed data in AMOS
- **analysis_data.sav**: SPSS file with variable labels, value labels, and measurement levels, ready to open
- **scale_scores.csv**: how each scale was scored, with summary figures
- **transformation_log.csv**: how many answers each conversion step changed, without quoting them
- **verification.json**: the result of the automatic check described above
- **variable_dictionary.csv**: maps safe names to original Unicode names and any statistical-file variable labels
- **value_labels.csv**: answer labels from SPSS, Stata, or SAS files
- **analysis_schema.json**: column types and export settings, without response values
- Runnable descriptive-analysis scripts for Python, R, SPSS, and MATLAB
- The HTML report, CSV summaries, codebook rule findings, and scale diagnostics when configured

Text that starts like a spreadsheet formula gets a leading apostrophe in every CSV, so Excel cannot run it. The AMOS CSV contains only items stored as numbers in the source or declared numeric in the codebook; text answers such as “Agree” become numbers only through the `value_codes` you confirm in the codebook. AMOS model structure, measurement paths, estimator, and identification assumptions must be set by the researcher.

Python, R, and MATLAB scripts save descriptive-summary and category-frequency CSV files. SPSS syntax imports the SPSS CSV, applies variable and value labels, displays numeric descriptives and text frequencies, and saves an SPSS data file. Run scripts from the extracted folder. For SPSS, set its working directory to that folder before running the syntax. R can run with Rscript or from RStudio.

The ZIP contains the selected item responses. The ID field chosen in the review interface is excluded. Treat the ZIP as sensitive participant data. Check reverse coding, scale measurement, weighting, complex sampling, and the study's missing-data plan before interpreting results. Generated analysis scripts give descriptive statistics only and do not exclude responses.

## Run the published container

Publishing a release builds a Docker container. `latest` is the most recent release, which can be older than the code on this page.

~~~bash
docker pull ghcr.io/lllbbq/survey-data-review:latest
docker run --rm -p 8501:8501 ghcr.io/lllbbq/survey-data-review:latest
~~~

Then open `http://localhost:8501`. Uploaded data is processed in the running container's memory; use local execution for sensitive files and do not expose the app to an untrusted network.

## Code layout

| Module | What it does |
|---|---|
| `reading.py` | Reads a file into a `Survey` |
| `codebook.py`, `answers.py` | Check the codebook, and read the answers through it. Each step is calculated once |
| `checks.py`, `summaries.py`, `scales.py` | Response patterns, item descriptions, scale scores |
| `review.py` | Puts these together into a `Review`; the page and the command both start here |
| `variables.py`, `package.py`, `report.py`, `sav.py`, `scripts.py` | Write the package. Scripts and styles are files in `templates/` |
| `verification.py` | Calculates the finished package again without using any of the code above |
| `inspection.py`, `quality.py`, `models.py`, `guides.py` | Describe columns and support the agent's guides |
| `command.py`, `cli*.py` | The command line |
| `design/` | Questionnaire design; nothing above imports it |
| `web/`, `app.py` | The pages |

Texts are written in Traditional Chinese in the code and translated in `locales/`. A text with values is a `Message`, and an error that the researcher can repair is a `Problem`, so neither is put into words before the language is known.

## Privacy

The app processes uploaded files in memory and does not send rows to an API or save the uploaded source file to disk. The downloadable analysis ZIP intentionally includes selected response values. Run locally for sensitive data, and protect downloaded packages at the same level as the source data. Installing dependencies requires internet access.

## Research and format references

The review workflow takes inspiration from [IPA DataSure](https://data.poverty-action.org/data-quality/datasure/) and [UK Data Service QAMyData](https://ukdataservice.ac.uk/about/research-and-development/past-projects/qamydata/) for configurable summaries, and [SEMReadyR](https://github.com/jooyawong/data-cleaning-screening-r) for keeping screening decisions visible to the researcher. Format references include [pyreadstat](https://github.com/Roche/pyreadstat), R's [haven](https://haven.tidyverse.org/), [IBM SPSS GET DATA](https://www.ibm.com/docs/en/spss-statistics/30.0.0?topic=reference-get-data), and [MATLAB readtable](https://www.mathworks.com/help/matlab/ref/readtable.html).

## License

MIT License. See [LICENSE](LICENSE).
