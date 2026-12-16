# Survey Data Review（問卷資料複核）

Survey Data Review 是一款供問卷研究者在正式分析前複核原始作答的本機工具。匯入問卷星、Google Forms、SurveyMonkey 等平台匯出的常見檔案，查看缺失、相同作答模式、重複回覆與題目分布，再匯出描述報告及可供 R、Python、SPSS、AMOS、MATLAB 使用的 CSV。

**使用流程：**匯入原始檔 → 選擇 ID 與題目欄位 → 人工複核標記 → 匯出報告與分析檔。

工具不判定答卷有效與否，也不會自動刪除回覆或默默重編碼文字答案；多語欄名字典和設定檔方便回查。在自己的電腦執行時，上傳檔案會在記憶體處理。

> **專案狀態：**早期原型。標記是描述性線索，尚未經驗證為問卷品質量表。
## 匯入線上問卷平台的原始資料

本工具以問卷星、Google Forms 等主流線上問卷服務匯出的原始作答表格為目標。其說明頁列有問卷星的 Excel／SPSS 原始答卷匯出、[Google Forms 的 CSV／試算表匯出](https://support.google.com/docs/answer/139706?hl=zh-Hant)，以及 [SurveyMonkey 的 XLS／CSV／SPSS 匯出](https://help.surveymonkey.com/en/surveymonkey/analyze/exports/)。本工具讀取這些常見格式，不會連接問卷平台 API，也不需要平台帳號。

支援的檔案類型：

- 文字表格：CSV、TSV、分隔符號 TXT
- 試算表：XLSX、XLSM、XLS、XLSB、ODS
- 統計軟體檔：SPSS SAV、ZSAV、POR；Stata DTA；SAS7BDAT、XPT
- JSON 記錄與 JSON Lines

文字檔可自動偵測或手動指定 UTF-8、UTF-8 BOM、UTF-16、CP949、EUC-KR、GB18030、Big5、Shift-JIS、Windows-1252、Latin-1，也可手動指定欄位分隔符號、小數點與千分位符號。像 01、02 這類前導零代碼會保留為文字，避免值被改動。自動編碼偵測可能有誤，請確認欄名和作答顯示正常。

不同網站可能在表頭前加入說明列、使用不同欄名列、多選題的呈現方式也不同。若第一列不是欄名，可指定真正包含欄位名稱的列。本工具不會猜測以逗號或多欄呈現的答案是否為多選，也不會默默把文字答案重新編碼。密碼保護檔、複雜巢狀 JSON、廠商專屬二進位格式及各服務特殊設定無法保證支援；需要時請先另存為 UTF-8 CSV 或 Excel。

統計格式透過 [pyreadstat](https://github.com/Roche/pyreadstat) 讀取常見 SPSS、Stata、SAS 檔案及變數標籤；試算表使用對應的 pandas 引擎。

## 複核與完整資料報告

- 標記未回答比例達到自訂門檻的資料列
- 至少選 3 題時，標記已答題目都出現相同答案的資料列
- 標記完整題目答案完全重複的資料列
- 選擇受試者 ID 欄後，標記重複 ID
- 摘要各題已回答數、缺失數、不同答案數與最常見答案比例
- 下載複核清單與可重現的 JSON 設定
- 上傳題目字典，依設定檢查必答欄位、允許選項、缺失代碼和數值範圍
- 將數值題目編入量表並明確標記反向題，計算 Cronbach's alpha 與題目診斷

分析 ZIP 另含可獨立開啟的 HTML 資料報告、題目欄位概況、答案次數表及人工複核清單。數值題目會計算平均數、標準差、中位數、最小值和最大值；低類別數值題目及文字題目也會列出答案次數。這是可重現的描述性報告；工具不會猜測假設、執行迴歸或 SEM 模型、判定效度或排除個案。

只有空白字元的儲存格會視為缺失。標記只是人工複核提示：相同作答可能合理，答案相同也不能證明受試者重複，缺失門檻沒有通用解讀方式。

### 選用題目字典

在應用程式下載 CSV 範本，並讓 `variable` 欄位精確對應原始資料中的欄名。欄位鍵使用英文，題目文字可用任何語言。允許選項和缺失代碼以 `|` 分隔；指定的缺失代碼會在複核摘要與量表計算中視為缺失，但匯出的統計軟體 CSV 仍保留原始值。多選題請在 `multi_select_separator` 填入原始匯出檔使用的分隔符；日期題若填了 `date_format`（例如 `%Y-%m-%d`），就會依該格式檢查。數值範圍填入 `min_value` 和 `max_value`；`required` 可填 true/false、yes/no、1/0 或 是/否。錯誤明細只列原始列號與規則，不會複製受訪者答案。

要檢查量表，請為同一量表的數值題目填相同的 `scale_name`。反向題需設 `reverse_scored=true`，並在 `min_value`、`max_value` 填入量尺端點。報告會以完整作答列計算 Cronbach's alpha、修正題目－總分相關和刪除此題後 alpha。這些是描述性統計，沒有單一通用合格門檻，也不代表效度判斷。工具不會更改或排除回覆。

## R、Python、SPSS、AMOS、MATLAB 輸出

選取問卷題目後，可下載一個 ZIP，內含：

- **analysis_data.csv**：所有選定題目的逐筆作答，欄位轉為安全英數名稱（例如 v0001、v0002）
- **analysis_data_amos.csv**：僅保留原始資料中已是數值的欄位，可匯入 AMOS 作為觀察資料
- **variable_dictionary.csv**：對照安全欄名、原始多語欄名及統計檔案中的變數標籤
- **analysis_schema.json**：欄位型態和匯出設定，不含作答值
- Python、R、SPSS、MATLAB 描述統計腳本
- HTML 報告、CSV 摘要、題目規格複核明細，以及設定後的量表診斷

analysis_data.csv 可匯入 R、Python、SPSS、MATLAB。AMOS CSV 僅含原始資料中已存為數值的欄位，不會把文字答案自行轉碼。若題目答案是「同意」、「非常同意」等文字，請先決定並核對數值編碼，再匯入 AMOS。AMOS 的模型結構、測量路徑、估計方法和識別假設必須由研究者設定。

Python、R、MATLAB 腳本會輸出描述統計與類別次數 CSV。SPSS 語法會匯入完整題目 CSV、顯示數值描述統計及文字類別次數，並另存 SPSS 資料檔。解壓後使用各自軟體執行；執行 SPSS 語法前，請先把工作目錄設為解壓資料夾。R 可透過 Rscript 或 RStudio 執行。

ZIP 會包含所選題目的逐筆答案，但會排除複核介面選定的 ID 欄。請依原始受試者資料的保護標準保存和分享。分析前請確認反向題、量尺型態、權重、複雜抽樣和缺失值計畫。產生的分析腳本不計算信度或效度，也不會自動排除個案。

## 在自己的電腦執行應用程式

需要 Python 3.10 或更新版本：

~~~bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

開啟 Streamlit 顯示的本機網址，上傳問卷平台匯出檔，選擇工作表、欄名列和題目欄位，再查看概況與複核標記。應用程式內提供合成 CSV 範例。

### 使用已發布的容器

發布版本後，可透過 Docker 啟動：

~~~bash
docker pull ghcr.io/lllbbq/survey-data-review:latest
docker run --rm -p 8501:8501 ghcr.io/lllbbq/survey-data-review:latest
~~~

接著開啟 `http://localhost:8501`。上傳資料只在執行中的容器記憶體處理；敏感資料建議在自己的電腦執行，並避免將應用程式公開至不受信任的網路。

## 隱私

應用程式在記憶體處理上傳檔，不會把作答資料傳給 API，也不會將原始上傳檔存到磁碟。下載的分析 ZIP 會刻意包含所選題目的作答值。處理敏感資料時請在自己的電腦執行，並依原始資料的保護方式保存下載套件。安裝依賴套件需要網路。

## 研究與格式參考

複核流程參考 [IPA DataSure](https://data.poverty-action.org/data-quality/datasure/) 與 [UK Data Service QAMyData](https://ukdataservice.ac.uk/about/research-and-development/past-projects/qamydata/) 的可設定摘要，也參考 [SEMReadyR](https://github.com/jooyawong/data-cleaning-screening-r) 保留研究者判斷的做法。格式參考：[pyreadstat](https://github.com/Roche/pyreadstat)、R 的 [haven](https://haven.tidyverse.org/)、[IBM SPSS GET DATA](https://www.ibm.com/docs/en/spss-statistics/30.0.0?topic=reference-get-data) 及 [MATLAB readtable](https://www.mathworks.com/help/matlab/ref/readtable.html)。

## 授權

MIT 授權，詳見 [LICENSE](LICENSE)。


