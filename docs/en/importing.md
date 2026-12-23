[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/importing.md)

# Importing files

Survey Data Review reads the raw file you download from a survey platform. It is not connected to any platform and needs no account. Each row should be one respondent.

## File types

| Kind | Extensions |
|:---|:---|
| Text tables | `.csv` `.tsv` `.txt` |
| Spreadsheets | `.xlsx` `.xlsm` `.xls` `.xlsb` `.ods` |
| SPSS | `.sav` `.zsav` `.por` |
| Stata | `.dta` |
| SAS | `.sas7bdat` `.xpt` |
| JSON | `.json` (a list of records) and JSON Lines |

Password-protected files and deeply nested JSON cannot be read. Save them as an unprotected Excel file or a UTF-8 CSV first.

## Notes on platforms

| Platform | What to know |
|:---|:---|
| **Google Forms** | Export the linked sheet as CSV or Excel. Several choices are joined with a comma and a space, so set the multiple-choice separator to `,` |
| **Wenjuanxing (问卷星)** | Export Excel or SPSS. Excel files may hold option texts or option numbers, depending on the export you choose |
| **SurveyMonkey** | Exports often have two header rows. Set **Number of header rows** to 2; the names become "question - option" |
| **Qualtrics** | The three header rows are recognized. Question texts become variable labels |
| **SPSS, Stata, SAS** | Variable labels and value labels are kept |

Platforms change their exports. Always compare the first responses with the original.

Official help: [Google Forms](https://support.google.com/docs/answer/139706?hl=en), [Wenjuanxing](https://www.wjx.cn/help/help.aspx?helpid=47), [SurveyMonkey](https://help.surveymonkey.com/en/surveymonkey/analyze/exports/).

## Text encoding

The encoding is detected automatically. If characters look wrong, choose one of these: UTF-8 (with or without BOM), UTF-16, CP949, EUC-KR, GB18030, Big5, Shift-JIS, Windows-1252, or Latin-1.

| Language of the file | Try first |
|:---|:---|
| Korean | CP949 |
| Simplified Chinese | GB18030 |
| Traditional Chinese | Big5 |
| Japanese | Shift-JIS |
| Western European | Windows-1252 |

## What happens to values

- Codes with leading zeros, such as `007`, stay text, so they do not change.
- A cell that holds only spaces counts as missing.
- Digits of any script, such as `٣` or `३`, count as numbers in numeric items.
- With a decimal comma, `1,3` is read as the number 1.3. If the item is multiple choice, set its type to `multi_select`, and the answer stays two choices.
- Text answers are never recoded without your confirmation.
- If a platform exports one column per option, those columns stay separate.
- Your original file is never changed.
