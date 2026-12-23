<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
  <img src="docs/images/banner-light.png" alt="Survey Data Review：作答圓圈變成數字，缺漏的答案被標記" width="100%">
</picture>

<p align="center">
  <a href="https://github.com/lllbbq/survey-data-review/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/lllbbq/survey-data-review/ci.yml?branch=main&label=tests" alt="測試狀態"></a>
  <a href="https://github.com/lllbbq/survey-data-review/releases"><img src="https://img.shields.io/github/v/release/lllbbq/survey-data-review?include_prereleases&label=release&color=111111" alt="最新版本"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-111111" alt="Python 3.10 或更新版本">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT 授權"></a>
</p>

<p align="center">
  <a href="README.md">English</a> &nbsp;|&nbsp; <b>繁體中文</b>
</p>

Survey Data Review（問卷資料複核）把問卷平台匯出的原始檔，變成檢查過、附有完整說明的資料，供 SPSS、Amos、R、Python 和 MATLAB 使用。它在你自己的電腦上執行，可以用網頁手動操作，也可以交給 AI。

![檢查步驟：120 份回覆中有 13 份被標記，並逐一說明原因](docs/images/check.png)

## 功能

| 項目 | 你會得到 |
|:---|:---|
| **讀取原始匯出檔** | Google Forms、問卷星、SurveyMonkey、Qualtrics、Excel、CSV、SPSS、Stata、SAS 和 JSON |
| **標記值得查看的回覆** | 缺漏、相同作答、作答過快、注意力檢測未通過和重複回覆，每項都附原因 |
| **整理答案** | 文字轉成分數，缺失代碼留白，反向題反轉，多選題拆開 |
| **計算量表** | 量表分數、Cronbach's alpha 和各題指標 |
| **記錄每個步驟** | 報告、變數說明和所有轉換的紀錄 |
| **檢查自己的輸出** | 每個檔案都先讀回並重新計算，才會交給你 |

## 快速開始

需要 Python 3.10 或更新版本。

~~~bash
git clone https://github.com/lllbbq/survey-data-review.git
cd survey-data-review
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

開啟它顯示的網址，在右上角選擇中文，再按「**用範例資料試試**」。

<details>
<summary><b>改用 Docker 執行</b></summary>
<br>

~~~bash
docker run --rm -p 127.0.0.1:8501:8501 ghcr.io/lllbbq/survey-data-review:latest
~~~

接著開啟 `http://localhost:8501`。`latest` 是最新的正式版本，可能比本頁的程式碼舊。請勿讓不受信任的網路連到這個網頁。

</details>

## 四個步驟

| 步驟 | 內容 |
|:---|:---|
| **1. 匯入** | 選擇匯出檔，對照前幾份回覆 |
| **2. 題目設定** | 確認每個欄位：型態、範圍、量表、反向題 |
| **3. 檢查** | 查看被標記的回覆和量表指標 |
| **4. 下載** | 取得一個資料包，內含資料、報告、說明和腳本 |

[網頁使用說明](docs/zh-TW/web-page.md)附有每個步驟的截圖。

## 統計軟體

| 軟體 | 開啟的檔案 | 測試版本 |
|:---|:---|:---|
| **IBM SPSS Statistics** | `analysis_data.sav` | 31 |
| **IBM SPSS Amos** | `analysis_data_AMOS.csv` 或 `analysis_data.sav` | 31 |
| **R** | `analysis_data_R.csv` | 4.3 |
| **Python** | `analysis_data_Python.csv` | 3.10、3.12、3.13 |
| **MATLAB** | `analysis_data_MATLAB.csv` | 尚未在 MATLAB 中執行過 |

各軟體的操作步驟和常見訊息，請見[在統計軟體中使用](docs/zh-TW/statistics-software.md)。

## 說明文件

| 文件 | 內容 |
|:---|:---|
| [使用網頁](docs/zh-TW/web-page.md) | 四個步驟，附截圖 |
| [匯入檔案](docs/zh-TW/importing.md) | 檔案類型、問卷平台和文字編碼 |
| [題目字典](docs/zh-TW/codebook.md) | 所有欄位、文字對應分數、量表和多選題 |
| [檢查與結果](docs/zh-TW/results.md) | 每項檢查和資料包中每個檔案的意義 |
| [在統計軟體中使用](docs/zh-TW/statistics-software.md) | SPSS、Amos、R、Python 和 MATLAB |
| [命令列與 AI](docs/zh-TW/command-line.md) | 命令、選項、結束代碼和隱私 |
| [設計問卷](docs/zh-TW/questionnaire-design.md) | 收集資料之前使用的獨立功能 |
| [開發](docs/zh-TW/development.md) | 程式結構和測試 |

## 給 AI 使用

同樣的工作也可以用命令完成，結果以 JSON 輸出。AI 請從 [AGENTS.md](AGENTS.md) 開始。

~~~bash
python -m pip install .
survey-data-review guide responses.csv
~~~

寫入任何檔案之前，命令會列出需要研究者同意的所有決定：缺失代碼、量表、反向題、計分方式和檢查門檻。

## 原則

- **由研究者決定**：工具只標記和建議，不會刪除回覆、判定回覆無效，也不會自動套用建議。
- **可以重複**：相同的檔案、題目字典、設定和版本，會得到完全相同的結果。
- **資料留在你手上**：檔案在你電腦的記憶體中處理，不會傳送到任何地方。除非你允許，其他電腦無法開啟網頁。資料包含有逐筆答案，請和原始檔一樣妥善保管。

## 限制

- 這是早期版本。標記是描述性的提示，尚未經驗證為作答品質的量測工具。
- 工具無法判斷問卷是否由 AI 代填。
- 工具只描述資料，不檢定假設、不配適模型，也不判斷效度。
- 網頁和報告提供英文、中文（繁體與簡體）、韓文、日文、西班牙文、法文、德文、葡萄牙文和阿拉伯文。英文和中文以外的譯文由 AI 撰寫，尚未經母語者校對。

## 參考資料

檢查方式參考 [IPA DataSure](https://data.poverty-action.org/data-quality/datasure/)、[QAMyData](https://ukdataservice.ac.uk/about/research-and-development/past-projects/qamydata/) 和 [SEMReadyR](https://github.com/jooyawong/data-cleaning-screening-r)。檔案格式參考 [pyreadstat](https://github.com/Roche/pyreadstat)、[haven](https://haven.tidyverse.org/)、[SPSS GET DATA](https://www.ibm.com/docs/en/spss-statistics/30.0.0?topic=reference-get-data) 和 [MATLAB readtable](https://www.mathworks.com/help/matlab/ref/readtable.html)。

## 授權

[MIT](LICENSE)
