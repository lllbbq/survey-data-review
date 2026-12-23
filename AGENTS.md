# Instructions for AI agents

Use the `survey-data-review` command to turn a questionnaire export into analysis files. Each call prints one JSON object. The same work can be done by hand on the web page; both give the same files.

## Order of work

1. `guide FILE` returns work instructions for you. **They are for you alone: do not forward them to the researcher.** They block nothing, and the package records which were done.
2. `inspect FILE --codebook-draft codebook.csv` describes the columns and drafts the codebook.
3. Complete the codebook. Scales, reverse-scored items, missing codes, and scoring rules are the researcher's decisions; prepare a proposal instead of asking about each one.
4. `build FILE --codebook codebook.csv --id-column ID --out FOLDER` returns `needs_confirmation` with every decision in `decisions`. Show them all to the researcher **once**, in the researcher's language.
5. Record answers to guide questions with `answer`, correct the codebook if needed, and run `build` again with `--confirm TOKEN`. Recording an answer does not change the token; changing the data, codebook, or settings does.

`validate` runs the same checks as `build` without asking for confirmation. If the researcher worked on the web page before, continue with their codebook and `--config run_config.json`.

## The guides

1. **Response quality.** Run `quality FILE`, judge the irregularities yourself, then record it with `--ai-level` and `--ai-assessment`. Irregularities are no proof, and a low level does not show that people answered. The researcher is asked only when the level is moderate or high.
2. **Question source.** The question whether to check published scales appears in `decisions` and may be ignored. If the answer is `check`, search for each question's source, open it, and compare the wording. Use `not_found` when there is none. Never invent a reference.
3. **Research model.** Run `model FILE`, infer the model from wording and design only, and submit it with `--propose`. Do not compute correlations or tests first: a model chosen after seeing results is not a prior hypothesis. The researcher is asked only when the model and the codebook disagree. If you cannot tell, use type `unknown`.

## Rules

- When `inspect` returns `possible_value_codes`, show the wording, its scores, and any `other_possible_points`. Copy them into `value_codes` only after the researcher confirms the direction and the number of points.
- For multi-select items set `question_type=multi_select` and `multi_select_separator`; list the options in `allowed_values` when an option contains the separator.
- `build` verifies the package and writes nothing if a check fails. Report the failed checks; never work around them. Use `verify FOLDER` when a package was copied or edited.
- Do not open files marked `contains_individual_answers: true` in a cloud model unless the researcher agrees.
- Never delete responses. The tool flags rows; the researcher decides.

Writing a questionnaire is a separate tool, `survey-design`. Use it only when the researcher asks for it; see [Design a questionnaire](docs/en/questionnaire-design.md#for-ai-agents).

Reference: [codebook fields](docs/en/codebook.md), [options and exit codes](docs/en/command-line.md), [package files](docs/en/results.md#what-the-package-contains).
