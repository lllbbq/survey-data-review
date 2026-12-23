# Survey Data Review（問卷資料複核）

[English](README.md)

Survey Data Review 把問卷平台匯出的原始檔，變成檢查過、附有完整說明的資料，供 SPSS、AMOS、R、Python、MATLAB 使用。它可讀取問卷星、Google Forms、SurveyMonkey 等平台的匯出檔，指出值得人工查看的回覆，把文字答案轉成分數，計算量表，並在交付前自行驗證結果。所有處理都在你自己的電腦上進行。

有兩種使用方式，同一份檔案和設定會產生完全相同的資料：

- **網頁**，給人手動使用。
- **`survey-data-review` 命令**，[給 AI 或程式使用](#給-ai-或程式使用)。

另有一個獨立功能，可在收集資料前[設計問卷](#設計問卷)。

網頁和報告提供英文、中文（繁體與簡體）、韓文、日文、西班牙文、法文、德文、葡萄牙文和阿拉伯文。英文和中文以外的譯文由 AI 撰寫，尚未經母語者校對；少數關於題目字典格式的錯誤訊息只有中文和英文。題目名稱和答案永遠保留原文。工具不判定答卷有效與否，也不會自動刪除回覆。

> **專案狀態**：早期原型。標記是描述性線索，尚未經驗證為問卷品質量表。

## 開始使用

需要 Python 3.10 或更新版本。

~~~bash
git clone https://github.com/lllbbq/survey-data-review.git
cd survey-data-review
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

開啟 Streamlit 顯示的本機網址。請在專案資料夾中執行，才會套用 `.streamlit/config.toml` 的外觀設定。右上角的選單可切換語言。

還沒有資料時，可先按「**用範例資料試試**」。下面的截圖就是這份範例，畫面為英文介面。

## 使用網頁

### 1. 匯入（Import）

選擇問卷平台匯出的檔案，確認欄位名稱和前 5 份回覆顯示正常。若不正常，開啟「**內容不對？調整匯入設定**」，指定工作表、欄位名稱所在的列、文字編碼或分隔符號。請見[支援的檔案](#匯入線上問卷平台的原始資料)。

![匯入：範例檔有 120 份回覆、14 個欄位，並顯示前 5 列](docs/images/import.png)

### 2. 題目設定（Items）

告訴工具每個欄位是什麼。草稿已經填好，直接在表格中修改即可。

1. 先回答上方的建議：文字答案要不要轉成分數，以及 99 這類數值是否代表沒有作答。按下按鈕才會套用。
2. 要計算量表分數和 Cronbach's alpha，請在「**量表**」（Scale）為同一量表的題目填相同名稱。
3. 反向題請勾選「**反向題**」（Reverse），並填入「**最小值**」（Minimum）和「**最大值**」（Maximum）。
4. 不需要的欄位，在「**匯出**」（Export）取消勾選。受訪者編號只用來檢查是否重複，不會匯出。

「**顯示更多欄位**」（Show more columns）包含文字對應分數、多選分隔符號、變數短名稱等設定。先前存下或由 AI 產生的題目字典，可用「**使用已有的題目字典**」（Use an existing codebook）載入。

![題目設定：兩項待確認的建議，以及說明每個欄位的表格](docs/images/items.png)

### 3. 檢查（Check）

每個圓圈是一份回覆，填滿的是建議查看的回覆。表格列出原因和原始檔中的列號。標記只是提示：工具不判定回覆無效，也不會自動刪除。「**調整檢查門檻**」（Adjust the thresholds）可改變標記條件。往下還有題目概況、不符合設定的答案和量表指標。

![檢查：120 份回覆中有 13 份被標記，並列出原因](docs/images/check.png)

### 4. 下載（Download）

勾選確認會妥善保管逐筆答案，再下載資料包。資料包含有 SPSS 的 `.sav` 檔、其他軟體的資料檔和腳本、報告，以及每個變數的說明。所有檔案會先讀回重算一次；只要有任何不符，就會顯示錯誤，不會給出資料包。請見[資料包的內容](#rpythonspssamosmatlab-輸出)。

請保留**題目字典**（Codebook）和**設定檔**（Settings）。配合原始檔，你或 AI 就能重複同樣的處理。

![下載：各軟體對應的檔案，以及下載整個資料包的按鈕](docs/images/download.png)

描述報告不含逐筆答案和開放題原文，可列印成 PDF：

![描述報告：各題的已回答數與缺失數](docs/images/report.png)

## 設計問卷

網頁的「**設計問卷**」（Design a questionnaire）和 `survey-design` 命令，可在收集資料前協助撰寫問卷。依序填寫研究資訊、題目和同意說明，最後一步會列出必須修正和需要你判斷的地方，再產生 Word 問卷、Google Forms 腳本和題目字典。資料處理不依賴這個功能，也不會提到它。說明見 [DESIGN.md](DESIGN.md)。

![設計問卷：最後一步列出產生檔案前值得考慮的事項](docs/images/design-check.png)

## 給 AI 或程式使用

`survey-data-review` 命令和網頁使用同一套檢查，每次執行只輸出一個 JSON 物件。

~~~bash
python -m pip install .
survey-data-review guide responses.csv
survey-data-review inspect responses.csv --codebook-draft codebook.csv
survey-data-review validate responses.csv --codebook codebook.csv --id-column ID
survey-data-review build responses.csv --codebook codebook.csv --id-column ID --out package --confirm 確認碼
~~~

### 三個引導只給 AI 看

`guide` 會回傳 AI 的工作說明。引導不會擋住任何命令，網頁也不會顯示。需要研究者回答的事，會和其他決定一起在建立資料包前問一次。

1. **作答品質檢查**：`quality` 會找出互相重複、彼此無關或時間異常的作答。AI 判斷後記錄結果，只有明顯異常時才問研究者。它無法判斷答案是否由 AI 代填：我們的測試中，它能發現隨機亂填、複製和批次產生的資料，但發現不了人格前後一致的模擬受訪者。
2. **題目來源**：確認時順帶問是否要檢驗題目出自哪些已發表的量表，可以略過。若需要，AI 會逐題查找並記錄來源；工具本身不會上網搜尋。
3. **研究模型**：AI 從題目內容推測研究模型，用來核對題目字典的量表。兩者不一致時才問研究者。工具不會執行模型分析。

結果存在資料旁的 `responses.csv.guides.json`，與檔案內容綁定。沒有完成的引導會寫在 `manifest.json` 的 `guides_not_done`。

### 命令

1. **inspect（檢視）**：說明每個欄位的可能用途、題型、可安全顯示的答案類別，以及疑似缺失代碼，也可產生題目字典草稿。量表、反向題和缺失代碼會留白，由研究者決定。
2. **validate（驗證）**：執行所有檢查但不寫入資料包，列出需要研究者確認的 `decisions` 和一個 `confirmation_token`（確認碼）。
3. **build（建立）**：收到正確確認碼才會產生資料包。資料、題目字典或設定有任何變動，確認碼就會改變。沒有確認碼時會回傳 `needs_confirmation`。

確認碼可防止誤建或使用過期設定，但無法證明真的有人確認過。因此 AI 應把決定列給研究者看，等到回覆再繼續。

- **結束代碼**：0 完成、1 輸入有問題、2 用法錯誤、3 需要研究者確認。
- **隱私**：在工具能辨識的範圍內，JSON 不含受訪者姓名、聯絡方式、編號、開放題原文和只出現一次的文字答案，但會包含欄名、次數、列號和重複出現的答案類別。這是依規則推測，可能有遺漏。manifest 中標示 `contains_individual_answers: true` 的檔案含逐筆答案；使用雲端模型的 AI 未經研究者同意，不應開啟這些檔案。
- **可重現**：`manifest.json` 記錄來源檔雜湊值、各項決定、警告和每個檔案的 SHA-256。把資料包中的 `run_config.json` 交給 `--config` 即可重跑。相同輸入、設定和版本會產生完全相同的檔案。
- 在網頁完成設定後，可下載題目字典和 `run_config.json` 交給 AI，用相同設定繼續處理。
- `--lang` 指定報告和表格的語言，選項與網頁相同；訊息只有中文和英文。`--pretty` 可將 JSON 排版。

## 匯入線上問卷平台的原始資料

本工具以問卷星、Google Forms 等主流線上問卷服務匯出的原始作答表格為目標。其說明頁列有問卷星的 Excel／SPSS 原始答卷匯出、[Google Forms 的 CSV／試算表匯出](https://support.google.com/docs/answer/139706?hl=zh-Hant)，以及 [SurveyMonkey 的 XLS／CSV／SPSS 匯出](https://help.surveymonkey.com/en/surveymonkey/analyze/exports/)。本工具讀取這些常見格式，不會連接問卷平台 API，也不需要平台帳號。

支援的檔案類型：

- 文字表格：CSV、TSV、分隔符號 TXT
- 試算表：XLSX、XLSM、XLS、XLSB、ODS
- 統計軟體檔：SPSS SAV、ZSAV、POR；Stata DTA；SAS7BDAT、XPT
- JSON 記錄與 JSON Lines

文字檔可自動偵測或手動指定 UTF-8、UTF-8 BOM、UTF-16、CP949、EUC-KR、GB18030、Big5、Shift-JIS、Windows-1252、Latin-1，也可手動指定欄位分隔符號、小數點與千分位符號。像 01、02 這類前導零代碼會保留為文字，避免值被改動。自動編碼偵測可能有誤，請確認欄名和作答顯示正常。

不同網站可能在表頭前加入說明列、使用不同欄名列、多選題的呈現方式也不同。若第一列不是欄名，可指定真正包含欄位名稱的列，列號以試算表顯示的為準。SurveyMonkey 等檔案若有兩列欄名，請把「欄位名稱佔幾列」設為 2，會合併成「題目 - 選項」；偵測到疑似第二列欄名時會提醒。Qualtrics 匯出檔的三列欄名會自動辨識，題目文字會成為變數標籤。本工具不會猜測以逗號或多欄呈現的答案是否為多選，也不會默默把文字答案重新編碼。密碼保護檔、複雜巢狀 JSON、廠商專屬二進位格式及各服務特殊設定無法保證支援；需要時請先另存為 UTF-8 CSV 或 Excel。

統計格式透過 [pyreadstat](https://github.com/Roche/pyreadstat) 讀取常見 SPSS、Stata、SAS 檔案及變數標籤；試算表使用對應的 pandas 引擎。

## 複核與完整資料報告

- 標記未回答比例達到自訂門檻的資料列
- 標記已答量尺題都是相同答案的資料列。6 題以上的量表各自檢查；較短的量表與其他量尺題合併檢查，因為許多真實受訪者在 3、4 題相關題目上本來就會選相同答案。全部不足 6 題時，只有你指定題目才會檢查。量表取自題目字典；沒有字典時，工具會建議量尺題，由你確認
- 可選擇標記連續相同答案過長、作答時間過短、注意力檢測題未通過的資料列
- 指出哪些題目混入文字，因而改變分析方式
- 標記完整題目答案完全重複的資料列
- 選擇受試者 ID 欄後，標記重複 ID
- 摘要各題已回答數、缺失數、不同答案數與最常見答案比例
- 下載複核清單與可重現的 JSON 設定
- 上傳題目字典，依設定檢查必答欄位、允許選項、缺失代碼和數值範圍
- 將數值題目編入量表並明確標記反向題，計算 Cronbach's alpha 與題目診斷

分析 ZIP 另含可獨立開啟的 HTML 資料報告、題目欄位概況、答案次數表及人工複核清單。開放題原文、只出現一次的文字答案，以及類似電話或編號的大數值，不會出現在報告和次數表。分享前仍請檢查題目名稱與類別。數值題目會計算平均數、標準差、中位數、最小值和最大值；低類別數值題目及重複出現的文字類別也會列出次數。這是可重現的描述性報告；工具不會猜測假設、執行迴歸或 SEM 模型、判定效度或排除個案。

只有空白字元的儲存格會視為缺失。標記只是人工複核提示：相同作答可能合理，答案相同也不能證明受試者重複，缺失門檻沒有通用解讀方式。

### 題目設定（題目字典）

網頁會按檔案內容填好每個欄位的草稿，直接在表格中修改即可。若答案是常見的量尺文字，或含有疑似缺失代碼，網頁會提出建議，由你按下按鈕才套用。設定可存成 CSV，也可以載入 AI 產生的題目字典。

CSV 的 `variable` 必須和資料檔的欄名完全相同，其他欄位使用英文名稱。允許選項和缺失代碼以 `|` 分隔。指定的缺失代碼在報告、量表和各軟體專用 CSV 中都視為缺失；`analysis_data.csv` 保留原始值。設為 `numeric` 的題目若混入文字，無法轉成數字的答案視為缺失並列入明細。日期題若填了 `date_format`（例如 `%Y-%m-%d`），就會依該格式檢查。

要計算量表，請為同一量表的數值題填相同的 `scale_name`。反向題需設 `reverse_scored=true`，並填入 `min_value`、`max_value`。Cronbach's alpha 等指標是描述性統計，沒有通用的合格門檻。

### 多選題拆成 0/1 變數

把題型設為 `multi_select`，並在 `multi_select_separator` 填入匯出檔使用的分隔符號，每個選項就會成為一個 0/1 變數，例如 `v0007_1`。選項取自 `allowed_values`；沒有填時，使用出現兩次以上的答案，避免個別受訪者自己寫的內容變成變數。其餘答案合併為 `v0007_other`。`allowed_values` 中的選項可以含有分隔符號本身，例如 Google Forms 的「網路, 廣告」。空白答案保留空白，因為檔案無法區分沒有作答和沒有選擇任何選項。若平台把每個選項匯出成獨立欄位，這些欄位不會自動合併。

### 文字答案轉成分數

- **`value_codes`** 指定每個答案文字的分數或代碼，例如 `전혀 그렇지 않다=1|그렇지 않다=2|보통이다=3|그렇다=4|매우 그렇다=5`，可用於 `numeric`、`single_select` 和 `categorical` 題。類別題可用 `*=9` 代表其他任何答案。若答案本身含數字（如 `5점`、`④ 그렇다`），填 `#` 即可。已經是代碼的答案也能接受；無法對應的答案會列入明細，並在分析檔中留空。
- `inspect` 和網頁會為中文、英文、韓文、日文、西班牙文、法文、德文、葡萄牙文、阿拉伯文的常見量尺文字提出建議，並註明點數不確定的情況。建議不會自動套用。
- **`short_name`** 可指定好認的變數名稱，例如 `SQ1`；其他題目使用 `v0001`、`v0002` 等名稱。
- **量表分數**（`S01`、`S02`……）：同一 `scale_name` 的題目全部選入、都是數值題且量尺範圍相同時，自動計分。反向題會先轉向，並另存為以 `_r` 結尾的欄位。預設為完整作答的平均。`--score-method sum` 改為總分；`--score-min-answered 80` 允許答滿 80% 題目的人也有平均分數。總分一律需要每題都有作答。
- 類別題只列次數和百分比，不計算平均數。

### 自動驗證

交付資料包之前，另一段獨立的程式會重讀每個檔案，並從匯入的答案重新計算：文字轉換、缺失代碼、反向題、量表分數、平均數、標準差和 alpha。也會核對資料列數、各 CSV 與 SPSS 檔是否一致、不符規則的答案是否都有列出、未選的欄位有沒有被匯出，以及個人的長篇答案是否只出現在資料檔。只要有任何不符，就不會寫入任何檔案。

~~~bash
survey-data-review verify package --source responses.csv
~~~

這個命令可在日後重新驗證，並指出哪些檔案被改過。驗證只能證明檔案與題目字典一致，不能證明題目字典本身正確，也不會執行各軟體的腳本。

## R、Python、SPSS、AMOS、MATLAB 輸出

選取問卷題目後，可下載一個 ZIP，內含：

- **analysis_data.csv**：所有選定題目的逐筆作答（保留匯入時的原始值），欄位轉為安全英數名稱（例如 v0001、v0002）
- **analysis_data_R.csv、_Python.csv、_SPSS.csv、_MATLAB.csv**：相同題目，但指定的缺失代碼已留空，設為 numeric 的題目已存成數字
- **analysis_data_AMOS.csv**：僅保留數值欄位，可匯入 AMOS 作為觀察資料
- **analysis_data.sav**：可直接開啟的 SPSS 檔，含變數標籤、選項標籤和測量層次
- **scale_scores.csv**：各量表的計分方式與摘要數字
- **transformation_log.csv**：每個轉換步驟改變了多少答案，不引用答案內容
- **verification.json**：上述自動驗證的結果
- **variable_dictionary.csv**：對照安全欄名、原始多語欄名及統計檔案中的變數標籤
- **value_labels.csv**：SPSS、Stata、SAS 檔中的選項標籤
- **analysis_schema.json**：欄位型態和匯出設定，不含作答值
- Python、R、SPSS、MATLAB 描述統計腳本
- HTML 報告、CSV 摘要、題目規格複核明細，以及設定後的量表診斷

請使用各軟體專用的 CSV。以公式符號開頭的文字，在所有 CSV 中都會加上單引號，避免 Excel 執行。AMOS CSV 僅含原始資料中已存為數值、或題目字典設為 numeric 的欄位，「同意」等文字答案只會依您在題目字典確認的 `value_codes` 轉成數字。AMOS 的模型結構、測量路徑、估計方法和識別假設必須由研究者設定。

Python、R、MATLAB 腳本會輸出描述統計與類別次數 CSV。SPSS 語法會匯入完整題目 CSV、顯示數值描述統計及文字類別次數，並另存 SPSS 資料檔。解壓後使用各自軟體執行；執行 SPSS 語法前，請先把工作目錄設為解壓資料夾。R 可透過 Rscript 或 RStudio 執行。

ZIP 會包含所選題目的逐筆答案，但會排除複核介面選定的 ID 欄。請依原始受試者資料的保護標準保存和分享。分析前請確認反向題、量尺型態、權重、複雜抽樣和缺失值計畫。產生的分析腳本只提供描述統計，也不會自動排除個案。

## 使用已發布的容器

發布版本時會自動建置 Docker 容器。`latest` 是最近一次發布的版本，可能比目前頁面上的程式舊。

~~~bash
docker pull ghcr.io/lllbbq/survey-data-review:latest
docker run --rm -p 8501:8501 ghcr.io/lllbbq/survey-data-review:latest
~~~

接著開啟 `http://localhost:8501`。上傳資料只在執行中的容器記憶體處理；敏感資料建議在自己的電腦執行，並避免將應用程式公開至不受信任的網路。

## 程式結構

| 模組 | 用途 |
|---|---|
| `reading.py` | 把檔案讀成 `Survey` |
| `codebook.py`、`answers.py` | 檢查題目字典，並依字典解讀答案；每個步驟只計算一次 |
| `checks.py`、`summaries.py`、`scales.py` | 作答模式、題目描述、量表計分 |
| `review.py` | 把以上結果合成 `Review`，網頁和命令都從這裡開始 |
| `variables.py`、`package.py`、`report.py`、`sav.py`、`scripts.py` | 產生資料包；腳本和樣式是 `templates/` 中的獨立檔案 |
| `verification.py` | 不使用以上任何程式碼，重新計算完成的資料包 |
| `inspection.py`、`quality.py`、`models.py`、`guides.py` | 描述欄位，並支援給 AI 看的引導 |
| `command.py`、`cli*.py` | 命令列 |
| `design/` | 設計問卷；其他模組都不會引用它 |
| `web/`、`app.py` | 網頁 |

程式中的文字以繁體中文撰寫，譯文放在 `locales/`。含有數值的文字是 `Message`，研究者可以自行修正的錯誤是 `Problem`，兩者都在確定語言之後才變成句子。

## 隱私

應用程式在記憶體處理上傳檔，不會把作答資料傳給 API，也不會將原始上傳檔存到磁碟。下載的分析 ZIP 會刻意包含所選題目的作答值。處理敏感資料時請在自己的電腦執行，並依原始資料的保護方式保存下載套件。安裝依賴套件需要網路。

## 研究與格式參考

複核流程參考 [IPA DataSure](https://data.poverty-action.org/data-quality/datasure/) 與 [UK Data Service QAMyData](https://ukdataservice.ac.uk/about/research-and-development/past-projects/qamydata/) 的可設定摘要，也參考 [SEMReadyR](https://github.com/jooyawong/data-cleaning-screening-r) 保留研究者判斷的做法。格式參考：[pyreadstat](https://github.com/Roche/pyreadstat)、R 的 [haven](https://haven.tidyverse.org/)、[IBM SPSS GET DATA](https://www.ibm.com/docs/en/spss-statistics/30.0.0?topic=reference-get-data) 及 [MATLAB readtable](https://www.mathworks.com/help/matlab/ref/readtable.html)。

## 授權

MIT 授權，詳見 [LICENSE](LICENSE)。
