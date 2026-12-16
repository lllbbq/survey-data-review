# Survey Data Review

A small, local-first review aid for survey researchers. It flags response rows that may deserve a closer look; it does not decide whether a response is valid or remove data.

**Status:** early prototype. The checks are descriptive heuristics and have not been validated as a questionnaire-quality instrument.

## What it can flag

- A row whose missing-answer percentage reaches a threshold you choose
- A response pattern with the same answer across enough selected items
- Exact duplicate answers across all selected items, among complete rows
- Repeated respondent IDs, when you select an ID column

Whitespace-only cells are treated as missing. CSV files are tried as UTF-8, CP949, and EUC-KR, which covers common exports in English and Korean workflows. The downloadable report includes the input row position, review reasons, missing percentage, and answered/missing item counts. It never includes the original answers or copies the source file.

## What the review shows

The app summarizes each selected item column with answered and missing counts, missing percentage, number of distinct non-missing answers, and the share of the most common answer. These are descriptive summaries, not automatic quality judgments.

A separate JSON settings file records selected column names, chosen thresholds, input format, and aggregate row counts. It contains no response values or respondent ID values.

You can download a synthetic CSV from the app or use [sample_survey.csv](sample_survey.csv) to try the review flags. The sample contains fictional data only.

## Run locally

Use Python 3.10 or newer. From this folder, install the dependencies and start the app:

\`\`\`bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
\`\`\`

Then open the local address printed by Streamlit. Upload a CSV or XLSX file, choose the worksheet if needed, select only the questionnaire item columns, and set the review thresholds. The app reports the encoding it used for a CSV.

## Privacy

The app contains no feature that sends uploaded rows to an API or saves the source file to disk. Run it on your own computer for sensitive research data. Installing dependencies requires an internet connection. Do not deploy this app to a public hosting service or upload identifiable participant data unless you have reviewed that service and your institution's data-handling requirements.

Remove direct identifiers before analysis when they are not needed. Row positions refer to the input file's data rows, assuming the first row contains column names. The downloadable JSON contains selected column names, but no row-level answers or ID values.

## Important limitations

- A flag is a prompt for human review, not an exclusion rule.
- Straightlining can be a valid response pattern.
- Matching answers do not prove that two records came from the same person.
- Missingness thresholds are user-selected and have no universal interpretation.
- The most common answer share is descriptive and should be interpreted with the questionnaire and response scale.
- This prototype does not assess reliability, validity, careless responding, or research ethics compliance.
- Review the flagged cases alongside the questionnaire, collection process, preregistered rules, and analysis plan. Record any exclusion decision and its rationale separately.

## Project decisions still open

- Add examples and method-specific guidance with review from survey-methods researchers.
- Build a public track record through transparent maintenance and real user feedback.

## License

MIT License. See [LICENSE](LICENSE).

## Language

[繁體中文說明](README.zh-TW.md)
