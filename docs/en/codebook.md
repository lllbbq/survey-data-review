[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/codebook.md)

# Codebook

The codebook says what each item is and how its answers are coded. On the web page it is the table in step 2. As a file, it is a CSV with one row per item that you can save, edit in a spreadsheet, share, or have an AI agent draft.

> [!NOTE]
> In Excel, save it as **CSV UTF-8**. Keep the English column names. `variable` must match the column name in the data file exactly.

## All fields

Only `variable` is required. Leave a field empty when it does not apply.

| Field | Meaning | Example |
|:---|:---|:---|
| `variable` | Column name in the data file | `Q3` |
| `question_text` | Full question, for your documentation | `I trust this café.` |
| `question_type` | `numeric`, `single_select`, `multi_select`, `categorical`, `text`, or `date`. Empty means `text` | `numeric` |
| `short_name` | Variable name in the output: up to 28 English letters, digits, and underscores, starting with a letter | `TR1` |
| `required` | `yes` lists every missing answer as a finding | `yes` |
| `allowed_values` | Permitted answers or codes, separated by `\|` | `1\|2\|3` |
| `min_value`, `max_value` | Permitted range of a `numeric` item | `1`, `5` |
| `missing_codes` | Values that mean "no answer", separated by `\|` | `99\|-1` |
| `value_codes` | The score or code for each wording | `Disagree=1\|Neutral=2\|Agree=3` |
| `scale_name` | The scale the item belongs to | `Trust` |
| `reverse_scored` | `yes` for a reverse-scored item. Needs a scale, a minimum, and a maximum | `yes` |
| `multi_select_separator` | The mark between several choices in one cell | `;` |
| `attention_answer` | The correct answer of an attention check, as wording or code. Other answers are marked | `4` |
| `date_format` | Expected form of a date | `%Y-%m-%d` |

## From wording to scores

`value_codes` turns answers such as "Strongly agree" into numbers. It works for `numeric`, `single_select`, and `categorical` items.

~~~text
Strongly disagree=1|Disagree=2|Neutral=3|Agree=4|Strongly agree=5
~~~

- Answers that are already codes are accepted.
- When an option is worded as a number, use that number as its code: `0=0|1=1|2=2|3 or more=3`. With codes such as `0=1|1=2`, the answer `1` could mean either; the tool looks at the whole column and asks you when it cannot tell.
- Use `#` alone when the number is part of the answer, as in `5점` or `④ Agree`.
- In a category item, `*=9` gives every other answer the code 9.
- Answers without a code are listed as findings and left blank in the analysis files. So is text in a numeric item.

The web page and the `inspect` command suggest scores for common wording in English, Chinese, Korean, Japanese, Spanish, French, German, Portuguese, and Arabic. They also say when the number of points is uncertain. A suggestion is never applied by itself.

## Scales and reverse-scored items

Give the items of one scale the same `scale_name`. The tool then calculates a score, Cronbach's alpha, and the figures for each item.

| Setting | Effect |
|:---|:---|
| Mean (default) | The average of the items. By default every item must be answered; a lower share such as 80% can be allowed |
| Sum | The total of the items. Every item must be answered |

A score is calculated when the scale has at least two selected `numeric` items with the same range. If a scale is skipped, the result says why.

Reverse-scored items keep their original values. A turned copy with the ending `_r` is added and used for the score: on a 1–5 scale, 2 becomes 4.

> [!WARNING]
> Reverse an item once. If the platform or an earlier step has already turned it, leave `reverse_scored` empty.

## Multiple-choice items

Set the type to `multi_select` and enter the separator. Every option becomes a variable with 1 for chosen and 0 for not chosen, such as `v0007_1`.

- The options come from `allowed_values`. Without them, answers that occur at least twice are used, so one respondent's own words never become a variable.
- Everything else is counted in one variable ending in `_other`.
- List the options in `allowed_values` when an option itself contains the separator, as in "Web, ads".
- An empty answer stays empty, because the file cannot show whether the question was skipped or nothing was chosen.

## Example

~~~csv
variable,question_type,short_name,min_value,max_value,missing_codes,scale_name,reverse_scored,value_codes
Gender,single_select,SEX,,,,,,Male=1|Female=2
Q1,numeric,SQ1,1,5,99,Service quality,,
Q2,numeric,SQ2,1,5,99,Service quality,yes,
Q3,numeric,TR1,1,5,,Trust,,Disagree=1|Rather disagree=2|Neutral=3|Rather agree=4|Agree=5
Comment,text,,,,,,,
~~~
