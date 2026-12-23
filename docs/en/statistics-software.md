[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/statistics-software.md)

# Statistics software

Unpack the ZIP first. Then use the file for your program.

| Program | Open | Script | Tested with |
|:---|:---|:---|:---|
| **IBM SPSS Statistics** | `analysis_data.sav` | `analysis_spss.sps` | Version 31 |
| **IBM SPSS Amos** | `analysis_data_AMOS.csv` or `analysis_data.sav` | – | Version 31 |
| **R** | `analysis_data_R.csv` | `analysis_R.R` | 4.3 |
| **Python** | `analysis_data_Python.csv` | `analysis_python.py` | 3.10, 3.12, 3.13 |
| **MATLAB** | `analysis_data_MATLAB.csv` | `analysis_matlab.m` | Not yet run in MATLAB |

In these tests, a Korean survey with 320 simulated respondents gave the same means, standard deviations, and alphas in SPSS, and the same path coefficients in Amos and R.

> [!IMPORTANT]
> Use `TR3_r`, not `TR3`, when you calculate with a reverse-scored item. The scale scores `S01`, `S02`, … already use the turned copies.

## SPSS

Open `analysis_data.sav`. Labels, value labels, and measurement levels are set, and missing codes are already blank.

The syntax file is only for those who want to import the CSV themselves:

1. Open `analysis_spss.sps` in SPSS.
2. In the third line, enter the folder that holds the file and remove the asterisk: `CD 'C:\my\folder'.`
3. Select everything and run it.

It creates the same data as the `.sav` file and shows descriptive statistics. Without the folder, SPSS reports that it cannot open `analysis_data_SPSS.csv`.

## Amos

1. Choose **File → Data Files → File Name**.
2. Open `analysis_data.sav`, or change the file type to `*.csv` and open `analysis_data_AMOS.csv`. The dialog shows only `.sav` files at first.
3. Drag the variables from **View → Variables in Dataset** into the diagram.

| If this happens | Do this |
|:---|:---|
| "You must explicitly estimate means and intercepts" | The data has missing values. Tick **View → Analysis Properties → Estimation → Estimate means and intercepts** |
| Labels appear as `???` | Amos shows labels in the language Windows uses for older programs. The data and results are not affected. Short names such as `SQ1` avoid the problem |
| Chi-square differs slightly from R | Amos multiplies by N − 1, and `lavaan` by N. The coefficients are the same |

The structure of the model, the estimator, and the identification rules are yours to set. This tool does not choose a model.

## R

~~~bash
Rscript analysis_R.R
~~~

Or open the script in RStudio and run it. For your own analysis:

~~~r
data <- read.csv("analysis_data_R.csv", fileEncoding = "UTF-8-BOM")
~~~

## Python

~~~bash
python analysis_python.py
~~~

~~~python
import pandas as pd
data = pd.read_csv("analysis_data_Python.csv", encoding="utf-8-sig")
~~~

## MATLAB

Run `analysis_matlab.m` from its folder.

## What the scripts do

Each script saves a table of descriptive statistics and a table of answer counts beside the data. Open-ended items are summarized but not listed, so no single answer is shown. The scripts exclude no one, test no hypothesis, and fit no model.

## Before you interpret results

- [ ] Reverse-scored items are turned once, not twice.
- [ ] Codes and missing values match the questionnaire.
- [ ] Excluded responses follow rules you can report.
- [ ] Weights and complex sampling are considered.
- [ ] The handling of missing data follows your plan.
