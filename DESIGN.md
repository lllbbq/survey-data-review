# Designing a questionnaire / 設計問卷

A separate feature for researchers who have not collected data yet. Data processing neither needs it nor mentions it.
給尚未收集資料的研究者使用的獨立功能。資料處理不依賴它，也不會提到它。

The rules of your institution, supervisor, and ethics board come before any advice given here.
學校、指導教授和倫理審查的規定，優先於這裡的任何建議。

## By hand / 手動使用

Run the web app and open **Design a questionnaire**. Fill in the study, the questions, and the consent text; the last step lists what must be corrected and what needs your judgment. You can preview a Word draft at any time. A design saved as JSON can be opened again, also one written by an AI agent.

執行網頁後開啟「**設計問卷**」。依序填寫研究資訊、題目和同意說明，最後一步會列出必須修正和需要你判斷的地方，並可隨時預覽 Word 草稿。設計檔（JSON）可以儲存後再開啟，也能開啟 AI 寫好的設計檔。

![Step 2: the answer scale and the table of questions / 第 2 步：量尺與題目表格](docs/images/design-questions.png)

![Step 4: points to consider before the files are created / 第 4 步：產生檔案前值得考慮的事項](docs/images/design-check.png)

The questionnaire itself can be written in Korean, Traditional or Simplified Chinese, or English. Check results are shown in Chinese or English.
問卷本身可用韓文、繁體中文、簡體中文或英文撰寫；檢查結果以中文或英文顯示。

After collecting answers, upload the data file in the last step to get a codebook that fits it, then use that codebook under **Prepare data**.
回收答案後，在最後一步上傳資料檔，取得對應的題目字典，再到「處理資料」使用。

## For AI agents

Use this only when the researcher asks for help writing a questionnaire. Never suggest it while working with collected data. Each call prints one JSON object.

~~~bash
survey-design start
survey-design check draft.json --preview draft.docx
survey-design build draft.json --out questionnaire --confirm TOKEN
survey-design link responses.csv --design questionnaire --codebook codebook.csv
~~~

1. `start` returns questions for the researcher, design advice with sources, and the draft format. Ask the questions first.
2. Write the draft as JSON. Every rating item needs a source that you opened, or `self_made`. Have the researcher confirm permission for copyrighted scales.
3. `check` finds missing consent text, missing sources, double questions, leading wording, double negatives, overlapping options, sensitive questions that cannot be skipped, constructs with too few items, and long questionnaires. Repair errors, discuss warnings, and read every question yourself: the wording rules cover Korean, Chinese, and English only, miss things, and raise false alarms.
4. Give the researcher the preview and every entry in `decisions`. Run `build` with the token only after approval. It writes the Word questionnaire, a Google Forms script, the codebook, the source table, the research model, a table for entering paper answers, and notes for the researcher.
5. When answers come in, `link` matches the columns to the design, writes the codebook for that file, and lists rows without a record of consent.

The Google Forms script does not skip questions by itself, and the form stays closed until the researcher opens it.
