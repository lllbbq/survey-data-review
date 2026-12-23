[總覽](../../README.zh-TW.md) &nbsp;|&nbsp; [English](../en/statistics-software.md)

# 在統計軟體中使用

先解壓縮 ZIP，再使用對應軟體的檔案。

| 軟體 | 開啟 | 腳本 | 測試版本 |
|:---|:---|:---|:---|
| **IBM SPSS Statistics** | `analysis_data.sav` | `analysis_spss.sps` | 31 |
| **IBM SPSS Amos** | `analysis_data_AMOS.csv` 或 `analysis_data.sav` | – | 31 |
| **R** | `analysis_data_R.csv` | `analysis_R.R` | 4.3 |
| **Python** | `analysis_data_Python.csv` | `analysis_python.py` | 3.10、3.12、3.13 |
| **MATLAB** | `analysis_data_MATLAB.csv` | `analysis_matlab.m` | 尚未在 MATLAB 中執行過 |

測試時，一份含 320 位模擬受訪者的韓文問卷，在 SPSS 中得到相同的平均數、標準差和 alpha，在 Amos 和 R 中得到相同的路徑係數。

> [!IMPORTANT]
> 用反向題計算時，請用 `TR3_r`，不要用 `TR3`。量表分數 `S01`、`S02` 等已經採用反轉後的數值。

## SPSS

直接開啟 `analysis_data.sav`。標籤、數值標籤和測量層級都已設定，缺失代碼也已留白。

語法檔只給想自己匯入 CSV 的人使用：

1. 在 SPSS 中開啟 `analysis_spss.sps`。
2. 在第三行填入檔案所在的資料夾，並刪除開頭的星號：`CD 'C:\my\folder'.`
3. 全選並執行。

它會產生和 `.sav` 相同的資料，並顯示描述統計。沒有填資料夾時，SPSS 會說無法開啟 `analysis_data_SPSS.csv`。

## Amos

1. 選擇 **File → Data Files → File Name**。
2. 開啟 `analysis_data.sav`；或把檔案類型改為 `*.csv`，再開啟 `analysis_data_AMOS.csv`。對話框一開始只顯示 `.sav` 檔。
3. 從 **View → Variables in Dataset** 把變數拖進路徑圖。

| 遇到的情況 | 處理方式 |
|:---|:---|
| 出現「You must explicitly estimate means and intercepts」 | 資料有缺失值。請勾選 **View → Analysis Properties → Estimation → Estimate means and intercepts** |
| 標籤顯示為 `???` | Amos 依 Windows 為舊程式設定的語言顯示標籤，不影響資料和結果。使用 `SQ1` 這類短名稱即可避免 |
| 卡方值和 R 略有不同 | Amos 乘以 N − 1，`lavaan` 乘以 N。係數相同 |

模型結構、估計方法和識別條件由你設定，本工具不選擇模型。

## R

~~~bash
Rscript analysis_R.R
~~~

也可以在 RStudio 中開啟腳本並執行。自行分析時：

~~~r
data <- read.csv("analysis_data_R.csv", fileEncoding = "UTF-8-BOM")
~~~

## Python

~~~bash
python analysis_python.py
~~~

~~~python
import pandas as pd
data = pd.read_csv("analysis_data_Python.csv", encoding="utf-8-sig")
~~~

## MATLAB

在 `analysis_matlab.m` 所在的資料夾中執行它。

## 腳本做什麼

每個腳本會在資料旁存下一份描述統計表和一份答案次數表。開放題只做摘要，不列出內容，因此不會顯示任何個別答案。腳本不排除任何人、不檢定假設，也不配適模型。

## 解讀結果之前

- [ ] 反向題只反轉一次，沒有重複反轉。
- [ ] 代碼和缺失值與問卷一致。
- [ ] 排除回覆的規則可以寫進報告。
- [ ] 已考慮權重和複雜抽樣。
- [ ] 缺失資料的處理方式符合研究計畫。
