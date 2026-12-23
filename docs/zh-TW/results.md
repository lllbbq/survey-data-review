[總覽](../../README.zh-TW.md) &nbsp;|&nbsp; [English](../en/results.md)

# 檢查與結果

## 檢查什麼

| 檢查 | 什麼情況會標記 | 預設 |
|:---|:---|:---|
| 缺漏 | 缺漏比例達到門檻 | 20% |
| 相同作答 | 所有已答的量尺題都是同一答案 | 開啟，至少回答 80% |
| 連續相同 | 連續多題選同一答案 | 關閉 |
| 作答時間 | 完成得比門檻快 | 關閉 |
| 注意力檢測 | 答案與 `attention_answer` 不同 | 有設定時 |
| 重複回覆 | 所有答案和另一份完整回覆相同 | 開啟 |
| 重複編號 | 受訪者編號出現不只一次 | 有選編號欄位時 |

**相同作答**：6 題以上的量表各自檢查。較短的量表和其他量尺題合併檢查，因為許多真實受訪者對三、四個相關題目本來就會選相同答案。量尺題總共不到 6 題時不檢查，除非你指定題目。

**連續相同**：依檔案中的題目順序計算，因此指的是相鄰的題目。

**作答時間**：可辨識秒數、`2:05`、`1:02:05`、`123秒` 和 `3분 10초`，也可以用開始和結束時間。網頁先以中位數的一半作為門檻，請依問卷長度調整。

> [!IMPORTANT]
> 沒有通用的門檻。相同作答可能是真實意見，答案相同也不能證明同一個人填了兩次。

除了標記回覆，工具也會列出**不符合題目規則的答案**，以及**混入其他內容的題目**，例如數值題中出現文字。

> [!IMPORTANT]
> 超出範圍或選項的答案，例如 1–5 分的題目填了 55，會留在分析檔並計入平均數，只有量表分數不計入。若要留白，請把這個數值加入 `missing_codes`。

## 資料包的內容

### 資料

| 檔案 | 內容 |
|:---|:---|
| `analysis_data.sav` | SPSS 檔，含變數標籤、數值標籤和測量層級 |
| `analysis_data_AMOS.csv` | 只有數值變數 |
| `analysis_data_R.csv`、`_Python.csv`、`_SPSS.csv`、`_MATLAB.csv` | 所有選取的題目，可直接分析：文字已轉成分數，缺失代碼已留白 |
| `analysis_data.csv` | 匯入時的原始數值，包含缺失代碼 |

### 報告與表格

| 檔案 | 內容 |
|:---|:---|
| `survey_data_report.html` | 供閱讀和列印的描述報告 |
| `descriptive_summary.csv` | 平均數、標準差、中位數、最小值和最大值 |
| `categorical_frequencies.csv` | 答案次數，不含開放題原文 |
| `variable_profile.csv` | 各題的缺漏數和已答數 |
| `review_flags.csv` | 被標記的回覆和原因 |
| `codebook_findings.csv` | 不符規則的答案所在列號和規則，不顯示答案內容 |
| `import_notices.csv` | 因混入其他內容而改變處理方式的題目 |

### 量表

| 檔案 | 內容 |
|:---|:---|
| `scale_scores.csv` | 每個量表的計分方式和摘要數值 |
| `scale_reliability.csv` | Cronbach's alpha 和完整作答的列數 |
| `scale_item_diagnostics.csv` | 校正後題目與總分相關，以及刪除該題後的 alpha |
| `scale_notes.csv` | 量表被略過或排除部分列的原因 |

### 說明文件與腳本

| 檔案 | 內容 |
|:---|:---|
| `variable_dictionary.csv` | 每個變數的名稱、原始欄名和來源 |
| `value_labels.csv` | 代碼和對應文字 |
| `transformation_log.csv` | 每個步驟改變了多少答案 |
| `questionnaire_codebook.csv` | 實際採用的題目字典 |
| `run_config.json`、`review_settings.json` | 設定，用來重複同樣的處理 |
| `verification.json`、`manifest.json` | 自動檢查的結果，以及每個檔案的指紋 |
| `analysis_schema.json` | 變數型態 |
| `analysis_spss.sps`、`analysis_R.R`、`analysis_python.py`、`analysis_matlab.m` | 描述統計腳本 |
| `README.txt` | 資料包內的簡短說明（英文） |

### 來自 AI 的引導

| 檔案 | 內容 |
|:---|:---|
| `response_quality.md` | AI 判斷的異常作答 |
| `question_sources.csv` | 查證後，每一題的已發表來源 |
| `research_model.md`、`research_model.json` | AI 推測的研究模型，以及與研究者確認後的模型 |

有些檔案只在適用時出現，例如量表的表格。`manifest.json` 只有命令列會產生。

## 逐筆答案

只有檔名以 `analysis_data` 開頭的檔案含有逐筆答案。報告和表格不列出開放題原文、只出現一次的文字答案，以及類似電話或編號的大數值。分享之前，仍請自行檢查題目名稱和類別。

所有 CSV 中，開頭像試算表公式的文字前面會加上一個撇號，避免用 Excel 開啟時執行。

## 變數名稱

| 名稱 | 意義 |
|:---|:---|
| `SQ1` | 你給題目取的短名稱 |
| `v0001` | 沒有短名稱的題目，依檔案順序編號 |
| `v0007_1`、`v0007_other` | 多選題的一個選項，以及其他所有答案 |
| `TR3_r` | 反向題的反轉變數 |
| `S01` | 量表分數 |

## 自動驗證

給出資料包之前，另一套獨立的程式碼會讀回每個檔案，並從匯入的答案重新計算一切：文字轉換、缺失代碼、反向題、分數、平均數、標準差和 alpha。它也會比對各檔案是否一致，並確認沒有匯出未選取的欄位。只要有任何不符，就不會產生資料包。

~~~bash
survey-data-review verify package --source responses.csv
~~~

這個命令可以在日後重新檢查，並指出哪個檔案被改過。

> [!NOTE]
> 驗證能證明檔案符合題目字典，但不能證明題目字典適合你的研究。它也不會執行腳本。
