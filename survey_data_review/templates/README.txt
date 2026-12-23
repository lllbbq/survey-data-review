Survey analysis package

The R, Python, SPSS, and MATLAB CSV files contain the same selected items. Missing
codes declared in the codebook are blank in them, and declared numeric items are stored
as numbers, so the scripts match the report. analysis_data.csv keeps the values as
imported, including missing codes such as 99.

Text that starts like a spreadsheet formula (=, +, -, @) has a leading apostrophe so
that opening a CSV in Excel cannot run it. Line breaks inside answers become spaces in
the SPSS and MATLAB files.

analysis_data.sav opens directly in SPSS with variable labels, value labels, and
measurement levels. It holds the same values as the CSV files.

Where the codebook has value_codes, answer wording such as "strongly agree" is stored as
its confirmed score. Reverse-scored items keep their original values; the reversed copy
ends in _r. Multi-select items keep the original text and get one 0/1 variable per option,
such as v0007_1; a blank answer stays blank because the file cannot show whether it was
skipped. Scale scores are named S01, S02, and so on. variable_dictionary.csv explains every
variable, scale_scores.csv how each score was calculated, and
transformation_log.csv how many answers each step changed.

verification.json records the automatic check: every data file was read back, and the
analysis-ready values, reversed items, scores, means, and alphas were calculated again
from the imported answers with separate code.

The AMOS CSV keeps numeric variables only. If the AMOS file is empty, no selected item
is numeric. When data is missing, tick "Estimate means and intercepts" in the Amos
analysis properties. The Amos file dialog shows .sav files first; change the file type
for the CSV.

The HTML report is a complete descriptive data-quality report for the selected items.
It includes item missingness, numeric summaries, category frequencies, review flags,
and the settings used. Open-ended and one-off text answers are not printed in it. It does not fit a statistical or SEM model.

Files:
- analysis_data.csv: selected questionnaire columns with their imported values.
- analysis_data.sav: SPSS file with labels.
- analysis_data_R.csv: UTF-8 CSV for R.
- analysis_data_Python.csv: UTF-8 CSV for Python.
- analysis_data_SPSS.csv: UTF-8 CSV for SPSS.
- analysis_data_AMOS.csv: numeric-only UTF-8 CSV for AMOS observed data.
- analysis_data_MATLAB.csv: UTF-8 CSV for MATLAB.
- variable_dictionary.csv: safe names mapped to the original Unicode column names.
- value_labels.csv: answer codes and labels from the codebook or the source file.
- transformation_log.csv: what was changed in each item, without quoting answers.
- scale_scores.csv: how each scale was scored, with summary figures.
- verification.json: results of the automatic check, when it was run.
- manifest.json: every file with its SHA-256, when made with the command line.
- run_config.json: settings to repeat the same work.
- analysis_schema.json: variable types and package metadata; no response values.
- survey_data_report.html: full descriptive report; open in a browser or print to PDF.
- variable_profile.csv, descriptive_summary.csv, categorical_frequencies.csv: report tables.
- review_flags.csv and review_settings.json: review findings and reproducibility settings.
- questionnaire_codebook.csv: supplied question definitions, when provided.
- codebook_findings.csv: row locations and rule names only; no answer values.
- import_notices.csv: items whose stray text changed how they were analyzed.
- scale_notes.csv: why a scale was skipped, or which answers alpha leaves out.
- scale_reliability.csv and scale_item_diagnostics.csv: mapped-scale diagnostics, when available.
- analysis_python.py: descriptive summaries and categorical frequencies.
- analysis_R.R: descriptive summaries and categorical frequencies.
- analysis_spss.sps: imports the CSV, labels it, and runs descriptives/frequencies. Enter
  the folder of this package in its CD line first.
- analysis_matlab.m: descriptive summaries and categorical frequencies.

Run each script with its software from this folder. The SPSS syntax expects its working
directory to be this folder. Generated summaries are descriptive only. Review missing
values, scale coding, reverse-coded items, survey design, weighting, and analysis choices
before drawing conclusions. No responses are excluded automatically.

The CSV contains the selected item responses. It intentionally excludes the ID column
chosen in the review interface. Store and share the package under the same protections
as the original participant data. A Unicode column dictionary is included; analysis
software names are ASCII to improve cross-platform compatibility.
