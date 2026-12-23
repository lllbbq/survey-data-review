[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/command-line.md)

# Command line and AI agents

The `survey-data-review` command does the same work as the web page and prints one JSON object per call. It is made for AI agents and scripts.

~~~bash
python -m pip install .
~~~

Agents find their instructions in [AGENTS.md](../../AGENTS.md).

## Workflow

~~~bash
survey-data-review guide responses.csv
survey-data-review inspect responses.csv --codebook-draft codebook.csv
survey-data-review build responses.csv --codebook codebook.csv --id-column ID --lang en --out package
survey-data-review build responses.csv --codebook codebook.csv --id-column ID --lang en --out package --confirm TOKEN
~~~

> [!NOTE]
> Without `--lang en`, messages, report, and tables are in Traditional Chinese.

The first `build` writes nothing. It returns every decision the researcher should approve, together with a token:

~~~json
{
  "status": "needs_confirmation",
  "decisions": [
    {"code": "missing_codes", "question": "Do these values mean no answer was given?", "value": {"Q1": "99"}},
    {"code": "reverse_items", "question": "Are these items reverse scored?", "value": ["Q2"]}
  ],
  "confirmation_token": "94377d697f129e58"
}
~~~

Any change to the data, the codebook, or the settings changes the token.

> [!IMPORTANT]
> The token prevents accidental or outdated builds. It cannot prove that a person agreed. An agent should show the decisions to the researcher and wait for the answer.

## Commands

| Command | Purpose |
|:---|:---|
| `guide` | Work instructions for the agent |
| `inspect` | Describes every column and drafts the codebook |
| `quality` | Looks for irregular answers across the whole survey |
| `model` | Helps to infer the research model from the questions |
| `answer` | Records what the researcher answered |
| `validate` | Runs every check without writing files |
| `build` | Writes the package |
| `verify` | Checks a finished package again |

`survey-data-review COMMAND --help` lists all options. `--pretty` indents the JSON.

## Options for `validate` and `build`

| Option | Meaning | Default |
|:---|:---|:---|
| `--codebook FILE` | Codebook CSV | |
| `--item NAME` | Item to export; repeat for more | Items in the codebook |
| `--id-column NAME` | Checked for repeats, never exported | |
| `--missing-threshold N` | Mark rows missing at least N percent | 20 |
| `--rating-item NAME` | Item checked for identical answers; repeat for more | Suggested items |
| `--answered-share N` | Percent answered before judging identical answers | 80 |
| `--run-threshold N` | Mark N identical answers in a row | 0 (off) |
| `--duration-column NAME` | Column with the completion time | |
| `--start-column`, `--end-column` | Start and end time instead | |
| `--minimum-seconds N` | Mark faster completions | 0 (off) |
| `--score-method mean\|sum` | How scales are scored | mean |
| `--score-min-answered N` | Percent of items a mean needs | 100 |
| `--config FILE` | Settings from an earlier `run_config.json` | |
| `--lang CODE` | Language of the report and tables | zh |

### Import options

These work with every command that reads a data file.

| Option | Values | Default |
|:---|:---|:---|
| `--sheet NAME` | Worksheet of a spreadsheet | First sheet |
| `--header-row N` | Row with the column names | 1 |
| `--header-rows N` | `1` or `2` | 1 |
| `--encoding NAME` | `auto` `utf-8` `utf-8-sig` `utf-16` `cp949` `euc-kr` `gb18030` `big5` `shift-jis` `windows-1252` `latin-1` | auto |
| `--delimiter NAME` | `auto` `comma` `tab` `semicolon` `pipe` | auto |
| `--decimal-mark X` | `.` or `,` | `.` |
| `--thousands-mark NAME` | `none` `comma` `period` `space` | none |

## Exit codes

| Code | Meaning |
|:---|:---|
| 0 | Done |
| 1 | Problem with the input |
| 2 | Wrong usage |
| 3 | The researcher must confirm |

## The three guides

`guide` gives an agent three tasks. They block no command, and the web page does not show them. Questions for the researcher are asked once, together with the other decisions.

1. **Response quality.** The agent judges whether the answers as a whole look irregular. The researcher is asked only when the signs are clear.
2. **Question source.** The researcher may ask for a check against published scales. The agent looks up each question; the tool itself does not search the web.
3. **Research model.** The agent infers the model from the questions to check that the scales in the codebook fit. The tool does not run the model.

| Command | Options |
|:---|:---|
| `quality` | `--ai-level` and `--ai-assessment` record the agent's judgment. `--report` saves it as a file |
| `model` | `--propose FILE` submits the inferred model. `--report` saves it as a file |
| `answer` | `--question-source check\|skip`, `--sources-draft` and `--sources` for the source table, `--model` and `--model-file` for the research model, `--answered-by` for doubts about the answers, `--note` for the researcher's words |

With `--redo`, `quality` and `model` start again.

> [!WARNING]
> The quality check cannot tell whether an AI filled in the survey. In our trials it noticed random answers, copied rows, and batch-made data, but not simulated respondents with consistent personalities.

In very large surveys, near copies are looked for within every 10,000 responses in a row, and similar texts within every 5,000. `partly_checked` says when this applies.

The results are kept in `responses.csv.guides.json` beside the data. `manifest.json` names the guides that were not completed.

## Privacy and repeatability

- The JSON leaves out names, contact details, IDs, open-ended answers, and one-off text answers where the tool recognizes them. It contains column names, counts, row numbers, and repeated categories. The recognition follows rules and can miss something.
- Files marked `contains_individual_answers: true` in `manifest.json` hold raw answers. An agent that uses a cloud model should not open them unless the researcher agrees.
- The same input, settings, and version give identical files. Pass `run_config.json` to `--config` to repeat a run.
- Messages are in English and Chinese. Reports and tables come in all languages of the page.
