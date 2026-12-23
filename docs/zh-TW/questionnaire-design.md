[總覽](../../README.zh-TW.md) &nbsp;|&nbsp; [English](../en/questionnaire-design.md)

# 設計問卷

這是獨立功能，供還沒開始收集資料的研究者使用。資料處理不需要它，也不會提到它。

> [!IMPORTANT]
> 學校、指導教授和研究倫理委員會的規定，優先於這裡的任何建議。

## 在網頁上

開啟頁面上方的「**設計問卷**」（Design a questionnaire）。

| 步驟 | 內容 |
|:---|:---|
| **1. 研究資訊** | 標題、目的、受訪者、語言、填答方式和倫理審查 |
| **2. 題目** | 量尺、題目、構念，以及它們在研究中的角色 |
| **3. 同意說明** | 受訪者同意之前會讀到的內容 |
| **4. 檢查與下載** | 需要修正或考慮的地方，以及完成的檔案 |

![步驟 2：量尺和題目表格](../images/design-questions.png)

最後一步會分開列出必須修正的錯誤，和需要你判斷的事項。隨時可以預覽 Word 草稿，也可以把設計存成 JSON，之後再繼續。

![步驟 4：產生檔案前值得考慮的事項](../images/design-check.png)

選項沒有填代碼時，會依序編號。文字本身是數字的選項直接用該數字當代碼，因此 `0 | 1 | 2 | 3 以上` 會編為 0、1、2、3。

問卷可用韓文、繁體中文、簡體中文或英文撰寫。檢查結果以中文或英文顯示。

## 你會得到什麼

| 檔案 | 內容 |
|:---|:---|
| `questionnaire.docx` | 可直接列印或寄出的問卷 |
| `google_forms.gs` | 在 Google Forms 建立表單的腳本 |
| `codebook.csv` | 之後收集的資料所用的題目字典 |
| `data_entry_template.csv` | 輸入紙本答案的表格 |
| `question_sources.csv` | 每一題的來源 |
| `research_model.json` | 構念、角色和假設 |
| `design_report.md` | 給研究者的說明 |
| `questionnaire.json` | 設計檔，可再次開啟 |

Google Forms 腳本不會自動跳題，而且在你開放之前，表單會保持關閉。

## 收集資料之後

在最後一步開啟「**已經回收資料？產生對應的題目字典**」（Data collected? Create the matching codebook），上傳資料檔。再到「**處理資料**」（Prepare data）使用這份題目字典。

## 給 AI 使用

只有研究者要求協助撰寫問卷時才使用；處理已收集的資料時，不要主動提起。每次執行輸出一個 JSON 物件。

~~~bash
survey-design start
survey-design check draft.json --preview draft.docx
survey-design build draft.json --out questionnaire --confirm 確認碼
survey-design link responses.csv --design questionnaire --codebook codebook.csv
~~~

1. `start` 回傳要問研究者的問題、附來源的建議，以及草稿格式。請先提問。
2. 把草稿寫成 JSON。每個量尺題都要附上實際開啟過的來源，或註明 `self_made`。有版權的量表，請研究者確認已取得使用許可。
3. `check` 會找出缺少的同意說明、缺少的來源、一題兩問、引導性用語、雙重否定、重疊的選項、無法跳過的敏感問題、題數太少的構念，以及過長的問卷。修正錯誤、討論警告，並親自讀過每一題：用語規則只涵蓋韓文、中文和英文，會有遺漏，也會誤報。
4. 把預覽和 `decisions` 的每一項給研究者看。得到同意後，才用確認碼執行 `build`。
5. 收到答案後，`link` 會把欄位和設計對應起來，為該檔案寫出題目字典，並列出沒有同意紀錄的列。
