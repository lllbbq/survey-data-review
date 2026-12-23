[總覽](../../README.zh-TW.md) &nbsp;|&nbsp; [English](../en/command-line.md)

# 命令列與 AI

`survey-data-review` 命令和網頁做同樣的事，每次執行輸出一個 JSON 物件，供 AI 和程式使用。

~~~bash
python -m pip install .
~~~

AI 的工作說明在 [AGENTS.md](../../AGENTS.md)。

## 流程

~~~bash
survey-data-review guide responses.csv
survey-data-review inspect responses.csv --codebook-draft codebook.csv
survey-data-review build responses.csv --codebook codebook.csv --id-column ID --out package
survey-data-review build responses.csv --codebook codebook.csv --id-column ID --out package --confirm 確認碼
~~~

第一次執行 `build` 不會寫入任何檔案，而是回傳所有需要研究者同意的決定，以及一個確認碼：

~~~json
{
  "status": "needs_confirmation",
  "decisions": [
    {"code": "missing_codes", "question": "這些值是否代表未作答？", "value": {"Q1": "99"}},
    {"code": "reverse_items", "question": "這些題目是否需要反向計分？", "value": ["Q2"]}
  ],
  "confirmation_token": "94377d697f129e58"
}
~~~

資料、題目字典或設定有任何變動，確認碼就會改變。

> [!IMPORTANT]
> 確認碼可以防止誤建和使用過期的設定，但無法證明真的有人同意。AI 應該把這些決定列給研究者看，並等待回覆。

## 命令

| 命令 | 用途 |
|:---|:---|
| `guide` | 給 AI 的工作說明 |
| `inspect` | 說明每個欄位，並產生題目字典草稿 |
| `quality` | 找出整份問卷中的異常作答 |
| `model` | 協助從題目推測研究模型 |
| `answer` | 記錄研究者的回答 |
| `validate` | 執行所有檢查，但不寫入檔案 |
| `build` | 產生資料包 |
| `verify` | 重新檢查已完成的資料包 |

`survey-data-review 命令 --help` 會列出所有選項。`--pretty` 可將 JSON 排版。

## `validate` 和 `build` 的選項

| 選項 | 意義 | 預設 |
|:---|:---|:---|
| `--codebook 檔案` | 題目字典 CSV | |
| `--item 名稱` | 要匯出的題目，可重複使用 | 題目字典中的題目 |
| `--id-column 名稱` | 檢查是否重複，永遠不會匯出 | |
| `--missing-threshold N` | 缺漏達 N% 時標記 | 20 |
| `--rating-item 名稱` | 檢查相同作答的題目，可重複使用 | 建議的題目 |
| `--answered-share N` | 至少回答幾 % 才判斷相同作答 | 80 |
| `--run-threshold N` | 連續 N 題相同時標記 | 0（關閉） |
| `--duration-column 名稱` | 作答時間欄位 | |
| `--start-column`、`--end-column` | 改用開始和結束時間 | |
| `--minimum-seconds N` | 比 N 秒更快時標記 | 0（關閉） |
| `--score-method mean\|sum` | 量表計分方式 | mean |
| `--score-min-answered N` | 平均數至少需要回答幾 % 的題目 | 100 |
| `--config 檔案` | 先前的 `run_config.json` | |
| `--lang 代碼` | 報告和表格的語言 | zh |

### 匯入選項

所有讀取資料檔的命令都能使用。

| 選項 | 可用的值 | 預設 |
|:---|:---|:---|
| `--sheet 名稱` | 試算表的工作表 | 第一張 |
| `--header-row N` | 欄位名稱所在的列 | 1 |
| `--header-rows N` | `1` 或 `2` | 1 |
| `--encoding 名稱` | `auto` `utf-8` `utf-8-sig` `utf-16` `cp949` `euc-kr` `gb18030` `big5` `shift-jis` `windows-1252` `latin-1` | auto |
| `--delimiter 名稱` | `auto` `comma` `tab` `semicolon` `pipe` | auto |
| `--decimal-mark 符號` | `.` 或 `,` | `.` |
| `--thousands-mark 名稱` | `none` `comma` `period` `space` | none |

## 結束代碼

| 代碼 | 意義 |
|:---|:---|
| 0 | 完成 |
| 1 | 輸入有問題 |
| 2 | 用法錯誤 |
| 3 | 需要研究者確認 |

## 三個引導

`guide` 給 AI 三項工作。引導不會擋住任何命令，網頁也不會顯示。要問研究者的事，會和其他決定一起只問一次。

1. **作答品質**：AI 判斷整體作答是否異常。只有跡象明顯時才問研究者。
2. **題目來源**：研究者可以要求和已發表的量表核對。AI 逐題查找，工具本身不會上網搜尋。
3. **研究模型**：AI 從題目推測模型，用來核對題目字典中的量表。工具不會執行模型。

| 命令 | 選項 |
|:---|:---|
| `quality` | `--ai-level` 和 `--ai-assessment` 記錄 AI 的判斷，`--report` 另存成檔案 |
| `model` | `--propose 檔案` 提交推測的模型，`--report` 另存成檔案 |
| `answer` | `--question-source check\|skip` 記錄是否核對來源，`--sources-draft` 和 `--sources` 用於來源表，`--model` 和 `--model-file` 用於研究模型，`--answered-by` 用於對作答的疑問，`--note` 記錄研究者的原話 |

`quality` 和 `model` 加上 `--redo` 可以重新開始。

> [!WARNING]
> 品質檢查無法判斷問卷是否由 AI 代填。在我們的測試中，它能發現隨機亂填、複製的列和批次產生的資料，但發現不了性格前後一致的模擬受訪者。

回覆非常多時，近似複製只在每 10,000 份連續回覆之內比對，相似文字則是每 5,000 份。`partly_checked` 會說明是否如此。

結果存在資料旁的 `responses.csv.guides.json`。沒有完成的引導會記在 `manifest.json`。

## 隱私與可重現

- 在工具能辨識的範圍內，JSON 不含姓名、聯絡方式、編號、開放題原文和只出現一次的文字答案，但會包含欄位名稱、次數、列號和重複出現的類別。辨識依規則進行，可能有遺漏。
- `manifest.json` 中標示 `contains_individual_answers: true` 的檔案含原始答案。使用雲端模型的 AI 未經研究者同意，不應開啟。
- 相同的輸入、設定和版本會產生完全相同的檔案。把 `run_config.json` 交給 `--config` 即可重跑。
- 訊息有中文和英文；報告和表格支援網頁的所有語言。
