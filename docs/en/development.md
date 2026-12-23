[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/development.md)

# Development

## Set up

~~~bash
python -m pip install -r requirements-dev.txt
python -m pytest
~~~

Every push to `main` runs the tests on Python 3.10 and 3.12 and builds and starts the container. Publishing a release runs the same checks and then uploads the container to `ghcr.io/lllbbq/survey-data-review`. Only a full release becomes `latest`; a pre-release is reachable by its version.

## Code layout

| Module | What it does |
|:---|:---|
| `reading.py` | Reads a file into a `Survey` |
| `codebook.py`, `answers.py` | Check the codebook and read the answers through it |
| `checks.py`, `summaries.py`, `scales.py` | Response patterns, item descriptions, and scale scores |
| `review.py` | Combines these into a `Review`. The page and the command both start here |
| `variables.py`, `package.py`, `report.py`, `sav.py`, `scripts.py` | Write the package. Scripts and styles are files in `templates/` |
| `verification.py` | Calculates the finished package again without the code above |
| `inspection.py`, `quality.py`, `models.py`, `guides.py` | Describe columns and support the agent's guides |
| `command.py`, `cli*.py` | The command line |
| `design/` | Questionnaire design. Nothing above imports it |
| `web/`, `app.py` | The web pages |

## Texts and languages

Texts are written in Traditional Chinese in the code and translated in `survey_data_review/locales/`. A text with values is a `Message`, and an error the researcher can repair is a `Problem`, so neither is put into words before the language is known.
