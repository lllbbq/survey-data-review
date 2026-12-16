# Survey Data Review

Survey Data Review is a local-first tool for researchers who need to review raw questionnaire data before analysis. Import common exports from Wenjuanxing, Google Forms, SurveyMonkey, and similar services; inspect missing answers, repeated patterns, duplicate responses, and item distributions; then export a descriptive report and CSV files for R, Python, SPSS, AMOS, and MATLAB.

**Workflow:** Import an export → choose ID and question columns → review findings → export the report and software files.

The tool leaves screening decisions to the researcher: flags are prompts for review, answers are never automatically removed, and text responses are not silently recoded. A Unicode variable dictionary and saved settings make results easier to trace. When run locally, uploaded files are processed in memory on your computer.

> **Project status:** Early prototype. The checks are descriptive heuristics, not a validated questionnaire-quality instrument.
## Input from online survey platforms

The app is designed for raw response tables exported by common survey platforms such as Wenjuanxing (Questionnaire Star), Google Forms, and other services. Their help pages describe raw-response exports in Excel/SPSS formats for [Wenjuanxing](https://www.wjx.cn/help/help.aspx?helpid=47), CSV/Google Sheets for [Google Forms](https://support.google.com/docs/answer/139706?hl=en), and XLS/CSV/SPSS for [SurveyMonkey](https://help.surveymonkey.com/en/surveymonkey/analyze/exports/). This app reads those common export formats; it is not connected to platform APIs and does not require a platform-specific account.

Supported file types:

- Text tables: CSV, TSV, and delimited TXT
- Spreadsheets: XLSX, XLSM, XLS, XLSB, and ODS
- Statistical files: SPSS SAV, ZSAV, and POR; Stata DTA; SAS7BDAT and XPT
- JSON records and JSON Lines

Text files support automatic detection and manual selection of UTF-8, UTF-8 with BOM, UTF-16, CP949, EUC-KR, GB18030, Big5, Shift-JIS, Windows-1252, and Latin-1. Delimiters, decimal marks, and thousands separators can also be selected manually. Numeric-looking codes with leading zeroes are kept as text to avoid changing values. Automatic encoding detection is best-effort; confirm that headers and answers display correctly.

Online services vary in preamble rows, header rows, multiple-selection encoding, and export settings. Choose the row that contains the field names when the first row is not the header. The app does not guess whether a comma-separated or multi-column response represents a multiple-choice item, and it does not automatically recode text answers. Password-protected files, highly nested JSON, vendor-specific binary formats, and every service-specific export cannot be guaranteed. When needed, save the responses as a UTF-8 CSV or Excel workbook first.

Statistical formats use [pyreadstat](https://github.com/Roche/pyreadstat), which reads common SPSS, Stata, and SAS files and their variable labels. Excel formats use matching pandas engines.

## Review and report

- Flag rows whose missing-answer percentage reaches a chosen threshold
- Flag rows with the same answer across enough selected items (when at least three items are selected)
- Flag exact duplicate answers among complete rows
- Flag repeated respondent IDs when an ID column is selected
- Summarize answered and missing counts, unique answers, and the most-common-answer share for each item
- Download review flags and repeatable JSON settings
- Upload a question codebook to check required fields, allowed options, missing-value codes, and numeric ranges
- Group numeric items into named scales and explicitly mark reverse-scored items to calculate Cronbach's alpha and item diagnostics

The analysis ZIP also includes a standalone HTML data report, a variable profile, response frequencies, and the human-review flag list. Numeric items receive descriptive statistics (mean, standard deviation, median, minimum, maximum); low-cardinality numeric items and text items also receive response/category counts. The report is descriptive and reproducible; it does not choose a hypothesis, fit a regression/SEM model, assess validity, or make exclusions.

Whitespace-only cells count as missing. Flags are prompts for human review: straightlining may be valid, matching answers do not prove duplicate respondents, and missingness thresholds have no universal interpretation.

### Optional question codebook

Download the CSV template in the app and map each `variable` to an exact column name from the source file. Field keys stay in English so the same template works with multilingual question text. Use `|` between allowed values and missing-value codes. Declared missing codes count as missing in review summaries and scale diagnostics, while the software CSV preserves the original source value. For multi-select answers, set `multi_select_separator` to the separator used in the exported response. Date checks use `date_format` when supplied (for example, `%Y-%m-%d`). Numeric range checks use `min_value` and `max_value`; `required` accepts true/false, yes/no, 1/0, and 是/否. Invalid findings list source-row positions and rule names without copying participant answers.

For scale diagnostics, assign the same `scale_name` to numeric items. For each reverse-scored item, set `reverse_scored` to true and provide its scale endpoints in `min_value` and `max_value`. The report calculates listwise-complete Cronbach's alpha, corrected item-total correlations, and alpha-if-item-deleted. These are descriptive statistics, not a pass/fail threshold or a validity assessment. No response is changed or removed.

## R, Python, SPSS, AMOS, and MATLAB outputs

Select the questionnaire columns and download a ZIP containing:

- **analysis_data.csv**: all selected item responses in UTF-8, under safe ASCII names such as v0001 and v0002
- **analysis_data_amos.csv**: numeric columns only, for importing as observed data in AMOS
- **variable_dictionary.csv**: maps safe names to original Unicode names and any statistical-file variable labels
- **analysis_schema.json**: column types and export settings, without response values
- Runnable descriptive-analysis scripts for Python, R, SPSS, and MATLAB
- The HTML report, CSV summaries, codebook rule findings, and scale diagnostics when configured

The same all-items CSV can be imported by R, Python, SPSS, and MATLAB. The AMOS CSV contains only columns already stored as numeric in the source; textual answers are not silently recoded. If your items are text labels such as “Agree” or “Strongly agree,” define and verify the numeric coding before using them in AMOS. AMOS model structure, measurement paths, estimator, and identification assumptions must be set by the researcher.

Python, R, and MATLAB scripts save descriptive-summary and category-frequency CSV files. SPSS syntax imports the all-items CSV, displays numeric descriptives and text frequencies, and saves an SPSS data file. Run scripts from the extracted folder. For SPSS, set its working directory to that folder before running the syntax. R can run with Rscript or from RStudio.

The ZIP contains the selected item responses. The ID field chosen in the review interface is excluded. Treat the ZIP as sensitive participant data. Check reverse coding, scale measurement, weighting, complex sampling, and the study's missing-data plan before interpreting results. Generated analysis scripts do not calculate reliability or validity and do not exclude responses.

## Run the app locally

Use Python 3.10 or newer:

~~~bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

Open the local address printed by Streamlit, upload an export, select its worksheet/header row and item columns, then review the profile and flags. A synthetic CSV is available in the app.

### Run the published container

After a release is published, the container can be started with Docker:

~~~bash
docker pull ghcr.io/lllbbq/survey-data-review:latest
docker run --rm -p 8501:8501 ghcr.io/lllbbq/survey-data-review:latest
~~~

Then open `http://localhost:8501`. Uploaded data is processed in the running container's memory; use local execution for sensitive files and do not expose the app to an untrusted network.

## Privacy

The app processes uploaded files in memory and does not send rows to an API or save the uploaded source file to disk. The downloadable analysis ZIP intentionally includes selected response values. Run locally for sensitive data, and protect downloaded packages at the same level as the source data. Installing dependencies requires internet access.

## Research and format references

The review workflow takes inspiration from [IPA DataSure](https://data.poverty-action.org/data-quality/datasure/) and [UK Data Service QAMyData](https://ukdataservice.ac.uk/about/research-and-development/past-projects/qamydata/) for configurable summaries, and [SEMReadyR](https://github.com/jooyawong/data-cleaning-screening-r) for keeping screening decisions visible to the researcher. Format references include [pyreadstat](https://github.com/Roche/pyreadstat), R's [haven](https://haven.tidyverse.org/), [IBM SPSS GET DATA](https://www.ibm.com/docs/en/spss-statistics/30.0.0?topic=reference-get-data), and [MATLAB readtable](https://www.mathworks.com/help/matlab/ref/readtable.html).

## License

MIT License. See [LICENSE](LICENSE).

[繁體中文說明](README.zh-TW.md)


