<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
  <img src="docs/images/banner-light.png" alt="Survey Data Review: answer circles become numbers, and a missing answer is marked" width="100%">
</picture>

<p align="center">
  <a href="https://github.com/lllbbq/survey-data-review/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/lllbbq/survey-data-review/ci.yml?branch=main&label=tests" alt="Test status"></a>
  <a href="https://github.com/lllbbq/survey-data-review/releases"><img src="https://img.shields.io/github/v/release/lllbbq/survey-data-review?include_prereleases&label=release&color=111111" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-111111" alt="Python 3.10 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT License"></a>
</p>

<p align="center">
  <b>English</b> &nbsp;|&nbsp; <a href="README.zh-TW.md">繁體中文</a>
</p>

Survey Data Review turns the raw export of a questionnaire into checked, documented data for SPSS, Amos, R, Python, and MATLAB. It runs on your own computer, by hand on a web page or through an AI agent.

![The check step: 13 of 120 responses are marked, with the reason for each](docs/images/check.png)

## What it does

| Function | What you get |
|:---|:---|
| **Reads raw exports** | Google Forms, Wenjuanxing, SurveyMonkey, Qualtrics, Excel, CSV, SPSS, Stata, SAS, and JSON |
| **Marks responses to review** | Missing answers, identical answers, fast completion, failed attention checks, and duplicates, each with a reason |
| **Prepares the answers** | Wording becomes scores, missing codes become blanks, reverse-scored items are turned, multiple choices are split |
| **Calculates scales** | Scores, Cronbach's alpha, and item figures |
| **Documents every step** | A report, a variable dictionary, and a log of all conversions |
| **Checks its own output** | Every file is read back and calculated again before you get it |

## Quick start

You need Python 3.10 or newer.

~~~bash
git clone https://github.com/lllbbq/survey-data-review.git
cd survey-data-review
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

Open the address it prints and press **Try it with sample data**.

<details>
<summary><b>Run with Docker instead</b></summary>
<br>

~~~bash
docker run --rm -p 127.0.0.1:8501:8501 ghcr.io/lllbbq/survey-data-review:latest
~~~

Then open `http://localhost:8501`. `latest` is the newest full release and can be older than the code on this page. Do not make the page reachable from an untrusted network.

</details>

## Four steps

| Step | What happens |
|:---|:---|
| **1. Import** | Choose the exported file and compare the first responses |
| **2. Items** | Confirm what each column is: type, range, scale, reverse scoring |
| **3. Check** | Look at the marked responses and the scale figures |
| **4. Download** | Get one package with the data, report, documentation, and scripts |

The [web page guide](docs/en/web-page.md) shows every step with pictures.

## Statistics software

| Program | File to open | Tested with |
|:---|:---|:---|
| **IBM SPSS Statistics** | `analysis_data.sav` | Version 31 |
| **IBM SPSS Amos** | `analysis_data_AMOS.csv` or `analysis_data.sav` | Version 31 |
| **R** | `analysis_data_R.csv` | 4.3 |
| **Python** | `analysis_data_Python.csv` | 3.10, 3.12, 3.13 |
| **MATLAB** | `analysis_data_MATLAB.csv` | Not yet run in MATLAB |

Steps and known messages for each program are in [Statistics software](docs/en/statistics-software.md).

## Documentation

| Guide | Content |
|:---|:---|
| [Use the web page](docs/en/web-page.md) | The four steps with pictures |
| [Importing files](docs/en/importing.md) | File types, survey platforms, and text encodings |
| [Codebook](docs/en/codebook.md) | All fields, scores for wording, scales, and multiple choice |
| [Checks and results](docs/en/results.md) | Meaning of every check and every file in the package |
| [Statistics software](docs/en/statistics-software.md) | SPSS, Amos, R, Python, and MATLAB |
| [Command line and AI agents](docs/en/command-line.md) | Commands, options, exit codes, and privacy |
| [Design a questionnaire](docs/en/questionnaire-design.md) | A separate feature for the time before data collection |
| [Development](docs/en/development.md) | Code layout and tests |

## For AI agents

The same work is available as a command that prints JSON. Agents start with [AGENTS.md](AGENTS.md).

~~~bash
python -m pip install .
survey-data-review guide responses.csv
~~~

Before anything is written, the command lists every decision for the researcher to approve: missing codes, scales, reverse-scored items, scoring, and thresholds.

## Principles

- **The researcher decides.** The tool marks and suggests. It never removes a response, judges it invalid, or applies a suggestion by itself.
- **Everything can be repeated.** The same file, codebook, settings, and version give identical results.
- **Your data stays with you.** Files are processed in memory on your computer and are not sent anywhere. Other computers cannot open the page unless you allow it. The package contains individual answers, so protect it like the original.

## Limits

- This is an early version. The marks are descriptive hints and have not been validated as a measure of response quality.
- The tool cannot tell whether an AI filled in a survey.
- It describes data. It does not test hypotheses, fit models, or judge validity.
- The page and report are available in English, Chinese (Traditional and Simplified), Korean, Japanese, Spanish, French, German, Portuguese, and Arabic. Translations other than English and Chinese were written by AI and have not been checked by native speakers.

## References

The review follows ideas from [IPA DataSure](https://data.poverty-action.org/data-quality/datasure/), [QAMyData](https://ukdataservice.ac.uk/about/research-and-development/past-projects/qamydata/), and [SEMReadyR](https://github.com/jooyawong/data-cleaning-screening-r). File formats follow [pyreadstat](https://github.com/Roche/pyreadstat), [haven](https://haven.tidyverse.org/), [SPSS GET DATA](https://www.ibm.com/docs/en/spss-statistics/30.0.0?topic=reference-get-data), and [MATLAB readtable](https://www.mathworks.com/help/matlab/ref/readtable.html).

## License

[MIT](LICENSE)
