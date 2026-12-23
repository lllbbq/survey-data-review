[Overview](../../README.md) &nbsp;|&nbsp; [繁體中文](../zh-TW/web-page.md)

# Use the web page

The web page takes you from the exported file to a finished analysis package in four steps. You can go back to an earlier step at any time; later results are updated.

| Step | You do | The tool does |
|:---|:---|:---|
| **1. Import** | Choose the file | Reads it and shows the first five responses |
| **2. Items** | Confirm what each column is | Fills in a draft and makes suggestions |
| **3. Check** | Look at the marked responses | Finds patterns, missing answers, and rule-breaking answers |
| **4. Download** | Confirm and save | Builds the package and checks its own output |

## Start the page

~~~bash
python -m streamlit run app.py
~~~

Run this in the project folder and open the address it prints. The menu at the top right changes the language. To look around first, press **Try it with sample data**; the pictures on this page show that sample.

Only your own computer can open the page. To share it in a network you trust, add `--server.address=0.0.0.0`.

## Step 1: Import

Choose the file you exported from the survey platform. Files up to 200 MB are accepted. Compare the column names and the first five responses with your original.

![The import step shows the first five of 120 responses](../images/import.png)

If names or text look wrong, open **Something wrong? Adjust the import settings**.

![Import settings for header rows, encoding, delimiter, and number format](../images/import-settings.png)

| What you see | What to change |
|:---|:---|
| The column names are in the data, or a title is shown as a name | **Row with the column names** |
| Names such as "Unnamed", or the first response looks like options | **Number of header rows**: 2, common for SurveyMonkey |
| Unreadable characters | **Text encoding** |
| Everything is in one column | **Delimiter** |
| `3,5` should be 3.5 | **Decimal mark** |

These settings belong to one file. The next file starts with the usual ones.

More about file types and platforms: [Importing files](importing.md).

## Step 2: Items

The table lists every column. The draft comes from the content of the file; scales, reverse-scored items, and missing codes are your decision.

### Confirm the suggestions

A suggestion is applied only when you press its button.

![Two suggestions: scores for worded answers, and 99 as a missing code](../images/suggestions.png)

- **Scores for wording.** Compare the direction and the number of points with your questionnaire.
- **Missing codes.** Values such as 99 or -1 count as "no answer" once you confirm them.

### Complete the table

![The completed item table with two scales](../images/items.png)

| Column | What to enter |
|:---|:---|
| **Export** | Tick the items you want in the package. The respondent ID is never exported |
| **Type** | Number, single choice, multiple choice, category, open text, or date |
| **Minimum**, **Maximum** | The ends of the answer scale, such as 1 and 5 |
| **Missing codes** | Values that mean "no answer", separated by `\|` |
| **Scale** | The same name for all items of one scale. This creates scores and Cronbach's alpha |
| **Reverse** | Tick it for reverse-scored items. They also need a minimum and a maximum |

**Show more columns** adds the scores for wording, the separator of multiple-choice items, short variable names, attention checks, and other rules. All fields are explained in [Codebook](codebook.md).

Below the table, choose whether scale scores are means or sums, and how many items a respondent must have answered to get a mean.

> [!TIP]
> Give items short names such as `SQ1` under **Show more columns → Short variable name**. They appear in SPSS, Amos, and R instead of `v0001`.

## Step 3: Check

Each circle is one response. Filled circles deserve a look, and the table says why. Row numbers are those of the original file in a spreadsheet.

![13 of 120 responses are marked, with reasons](../images/check.png)

> [!IMPORTANT]
> A mark is a question, not a verdict. The tool never calls a response invalid and never deletes one. Whether to exclude a response is a decision for the researcher, best made with rules set before looking at the results.

Open **Adjust the thresholds** to change when a response is marked.

![Thresholds for missing answers, identical answers, and completion time](../images/thresholds.png)

Further down you find the item overview, answers that break an item rule, and the scale figures.

![Scale scores, Cronbach's alpha, and item figures](../images/scales.png)

What each check means: [Checks and results](results.md).

## Step 4: Download

Tick the box to confirm that you will protect the individual answers, then press **Download package (ZIP)**.

![The download step lists the file for each program](../images/download.png)

Before the download, all files are read back and calculated again. If anything differs, you see an error and get no package.

The **descriptive report** contains no individual or open-ended answers. Open it in a browser, and print it to PDF if you need to.

![The descriptive report](../images/report.png)

> [!TIP]
> Keep the **codebook** and the **settings file** with your original data. Together they repeat the same work later, on this page or by an [AI agent](command-line.md).

What to do with the files next: [Statistics software](statistics-software.md).
