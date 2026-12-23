[總覽](../../README.zh-TW.md) &nbsp;|&nbsp; [English](../en/development.md)

# 開發

## 準備環境

~~~bash
python -m pip install -r requirements-dev.txt
python -m pytest
~~~

每次推送到 `main`，都會在 Python 3.10 和 3.12 上執行測試，並建立和啟動容器。發布新版本時，會先執行同樣的檢查，再把容器上傳到 `ghcr.io/lllbbq/survey-data-review`。只有正式版本會成為 `latest`，預先發布版請用版本號取得。

## 程式結構

| 模組 | 作用 |
|:---|:---|
| `reading.py` | 把檔案讀成 `Survey` |
| `codebook.py`、`answers.py` | 檢查題目字典，並依它讀取答案 |
| `checks.py`、`summaries.py`、`scales.py` | 作答模式、題目描述和量表分數 |
| `review.py` | 合併成 `Review`，網頁和命令都從這裡開始 |
| `variables.py`、`package.py`、`report.py`、`sav.py`、`scripts.py` | 寫出資料包。腳本和樣式是 `templates/` 中的檔案 |
| `verification.py` | 不使用以上程式碼，重新計算完成的資料包 |
| `inspection.py`、`quality.py`、`models.py`、`guides.py` | 描述欄位，並支援給 AI 的引導 |
| `command.py`、`cli*.py` | 命令列 |
| `design/` | 設計問卷。以上模組都不會匯入它 |
| `web/`、`app.py` | 網頁 |

## 文字與語言

程式碼中的文字以繁體中文撰寫，譯文放在 `survey_data_review/locales/`。帶有數值的文字是 `Message`，研究者可以自行修正的錯誤是 `Problem`，兩者都等到語言確定後才組成句子。
