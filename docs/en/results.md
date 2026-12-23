[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/results.md)

# Checks and results

## What is checked

| Check | A response is marked when | Default |
|:---|:---|:---|
| Missing answers | The share of missing answers reaches the threshold | 20% |
| Identical answers | Every answered rating item has the same answer | On, with at least 80% answered |
| Long run | The same answer is given many times in a row | Off |
| Completion time | The survey was finished faster than the limit | Off |
| Attention check | The answer differs from `attention_answer` | When set |
| Duplicate response | All answers equal those of another complete response | On |
| Repeated ID | The respondent ID occurs more than once | When an ID column is chosen |

**Identical answers.** Scales with six or more items are checked one by one. Shorter scales are checked together with the other rating items, because many real respondents answer three or four related items alike. With fewer than six rating items in all, the check is off unless you name the items.

**Long run.** The items are taken in the order of the file, so a run means neighboring questions.

**Completion time.** Seconds, `2:05`, `1:02:05`, `123秒`, and `3분 10초` are understood, as are a start and an end time. The page starts with half the median as a limit; adjust it to the length of your questionnaire.

> [!IMPORTANT]
> There is no universal threshold. Identical answers can be honest, and equal answers do not prove that one person answered twice.

Separately from the marked responses, the tool lists **answers that break an item rule** and **items with stray content**, such as text in a numeric item.

> [!IMPORTANT]
> An answer outside the range or the options, such as 55 on a 1–5 scale, stays in the analysis files and counts in the mean. Only scale scores leave it out. To blank it, add the value to `missing_codes`.

## What the package contains

### Data

| File | Content |
|:---|:---|
| `analysis_data.sav` | SPSS file with variable labels, value labels, and measurement levels |
| `analysis_data_AMOS.csv` | Numeric variables only |
| `analysis_data_R.csv`, `_Python.csv`, `_SPSS.csv`, `_MATLAB.csv` | All selected items, ready for analysis: scores instead of wording, missing codes left blank |
| `analysis_data.csv` | The values as imported, including missing codes |

### Report and tables

| File | Content |
|:---|:---|
| `survey_data_report.html` | The descriptive report for reading and printing |
| `descriptive_summary.csv` | Mean, standard deviation, median, minimum, and maximum |
| `categorical_frequencies.csv` | Answer counts, without open-ended text |
| `variable_profile.csv` | Missing and answered counts per item |
| `review_flags.csv` | Marked responses with reasons |
| `codebook_findings.csv` | Row and rule for each rule-breaking answer; the answer itself is not shown |
| `import_notices.csv` | Items whose stray content changed how they are treated |

### Scales

| File | Content |
|:---|:---|
| `scale_scores.csv` | How each scale was scored, with summary figures |
| `scale_reliability.csv` | Cronbach's alpha and the number of complete rows |
| `scale_item_diagnostics.csv` | Corrected item-total correlation and alpha if the item is deleted |
| `scale_notes.csv` | Why a scale was skipped or rows were left out |

### Documentation and scripts

| File | Content |
|:---|:---|
| `variable_dictionary.csv` | Every variable name with its original column name and origin |
| `value_labels.csv` | Codes and their wording |
| `transformation_log.csv` | How many answers each step changed |
| `questionnaire_codebook.csv` | The codebook that was applied |
| `run_config.json`, `review_settings.json` | The settings, for repeating the work |
| `verification.json`, `manifest.json` | The result of the automatic check, and a fingerprint of every file |
| `analysis_schema.json` | Variable types |
| `analysis_spss.sps`, `analysis_R.R`, `analysis_python.py`, `analysis_matlab.m` | Descriptive scripts |
| `README.txt` | A short guide inside the package |

### From the AI agent's guides

| File | Content |
|:---|:---|
| `response_quality.md` | Irregularities in the answers, as judged by the agent |
| `question_sources.csv` | Published source of each question, as checked |
| `research_model.md`, `research_model.json` | The research model the agent inferred, and the one settled with the researcher |

Some files appear only when they apply, for example the scale tables. `manifest.json` is written by the command line only.

## Individual answers

Only the files beginning with `analysis_data` contain individual answers. The report and tables leave out open-ended answers, text answers given only once, and large numbers that look like phone or ID numbers. Check item names and categories yourself before you share them.

In every CSV, text that starts like a spreadsheet formula has an apostrophe in front, so opening the file in Excel cannot run it.

## Variable names

| Name | Meaning |
|:---|:---|
| `SQ1` | The short name you gave the item |
| `v0001` | An item without a short name, numbered in file order |
| `v0007_1`, `v0007_other` | One option of a multiple-choice item, and all other answers |
| `TR3_r` | The turned copy of a reverse-scored item |
| `S01` | The score of a scale |

## Automatic verification

Before you get a package, separate code reads every file back and calculates everything again from the imported answers: conversions, missing codes, turned items, scores, means, standard deviations, and alphas. It also compares all files with each other and checks that no unselected column was exported. If anything differs, no package is written.

~~~bash
survey-data-review verify package --source responses.csv
~~~

This repeats the check later and names any file that was changed.

> [!NOTE]
> Verification shows that the files agree with the codebook. It cannot show that the codebook is right for your study, and it does not run the scripts.
