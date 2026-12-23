[總覽](../../README.zh-TW.md) &nbsp;|&nbsp; [English](../en/importing.md)

# 匯入檔案

Survey Data Review 讀取你從問卷平台下載的原始檔。它不連接任何平台，也不需要帳號。每一列應該是一位受訪者。

## 檔案類型

| 種類 | 副檔名 |
|:---|:---|
| 文字表格 | `.csv` `.tsv` `.txt` |
| 試算表 | `.xlsx` `.xlsm` `.xls` `.xlsb` `.ods` |
| SPSS | `.sav` `.zsav` `.por` |
| Stata | `.dta` |
| SAS | `.sas7bdat` `.xpt` |
| JSON | `.json`（記錄清單）和 JSON Lines |

無法讀取有密碼保護的檔案和多層巢狀的 JSON。請先另存為沒有密碼的 Excel 檔或 UTF-8 CSV。

## 各平台注意事項

| 平台 | 注意事項 |
|:---|:---|
| **Google Forms** | 把連結的試算表匯出為 CSV 或 Excel。多選答案以逗號加空格相連，多選分隔符號請填 `,` |
| **問卷星** | 匯出 Excel 或 SPSS。Excel 檔中是選項文字還是選項序號，取決於你選的匯出方式 |
| **SurveyMonkey** | 匯出檔常有兩列欄位名稱。請把「欄位名稱佔幾列」設為 2，名稱會變成「題目 - 選項」 |
| **Qualtrics** | 自動辨識三列欄位名稱，題目文字會成為變數標籤 |
| **SPSS、Stata、SAS** | 保留變數標籤和數值標籤 |

平台的匯出格式可能會改變，請務必和原始檔對照前幾份回覆。

官方說明：[Google Forms](https://support.google.com/docs/answer/139706?hl=zh-Hant)、[問卷星](https://www.wjx.cn/help/help.aspx?helpid=47)、[SurveyMonkey](https://help.surveymonkey.com/en/surveymonkey/analyze/exports/)。

## 文字編碼

編碼會自動偵測。若出現亂碼，可改選：UTF-8（有或沒有 BOM）、UTF-16、CP949、EUC-KR、GB18030、Big5、Shift-JIS、Windows-1252 或 Latin-1。

| 檔案的語言 | 先試 |
|:---|:---|
| 韓文 | CP949 |
| 簡體中文 | GB18030 |
| 繁體中文 | Big5 |
| 日文 | Shift-JIS |
| 西歐語言 | Windows-1252 |

## 資料值如何處理

- `007` 這類有前導零的代碼會保留為文字，不會變動。
- 只有空白字元的儲存格視為缺失。
- 數值題中，任何文字系統的數字都算數字，例如 `٣` 或 `३`。
- 小數點設為逗號時，`1,3` 會讀成 1.3。若是多選題，把題型設為 `multi_select`，答案就會保持為兩個選項。
- 沒有你的確認，文字答案不會轉成分數。
- 平台若把每個選項匯出成一欄，這些欄位會各自保留。
- 你的原始檔永遠不會被修改。
