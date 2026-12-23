"""What the command line says, in Chinese and English, and what each file of a package is."""

from __future__ import annotations

TEXT = {
    "file_not_found": ("找不到檔案：{path}", "File not found: {path}"),
    "unsupported": ("不支援 {extension} 檔案。", "{extension} files are not supported."),
    "unreadable": (
        "無法處理這個檔案（{kind}）。請確認檔案未損壞、沒有密碼，且匯入設定正確。",
        "This file could not be processed ({kind}). Check that it is not damaged or "
        "password-protected and that the import settings are right.",
    ),
    "no_rows": ("檔案中沒有資料列。", "The file has no data rows."),
    "bad_config": ("設定檔無法使用：{reason}", "The config file cannot be used: {reason}"),
    "unknown_sheet": (
        "沒有這個工作表：{sheet}。可用的工作表：{sheets}",
        "No such worksheet: {sheet}. Available: {sheets}",
    ),
    "unknown_column": ("資料檔沒有這些欄位：{columns}", "The data file has no such columns: {columns}"),
    "no_items": (
        "請用 --codebook 提供題目字典，或用 --item 指定題目。",
        "Provide a codebook with --codebook or name the items with --item.",
    ),
    "id_as_item": ("受試者 ID 欄位不能同時是題目：{column}", "The respondent ID column cannot also be an item: {column}"),
    "bad_time_columns": (
        "請提供 --duration-column，或同時提供 --start-column 和 --end-column，不能混用。",
        "Give --duration-column, or both --start-column and --end-column, but not a mix.",
    ),
    "no_time_columns": (
        "--minimum-seconds 需要作答時間欄位。",
        "--minimum-seconds needs a completion time column.",
    ),
    "output_exists": (
        "輸出位置已存在且不是空資料夾：{path}。請換一個資料夾。",
        "The output location exists and is not an empty folder: {path}. Choose another.",
    ),
    "draft_exists": (
        "檔案已存在，未覆寫：{path}",
        "The file already exists and was not overwritten: {path}",
    ),
    "stale_token": (
        "確認碼與目前的資料、題目字典或設定不符。請重新給研究者確認。",
        "The confirmation token does not match the current data, codebook, or settings. "
        "Ask the researcher to confirm again.",
    ),
    "bad_record": (
        "引導紀錄無法讀取：{path}。請確認內容，或刪除後重新開始。",
        "The guide record cannot be read: {path}. Check it, or delete it and start again.",
    ),
    "analyze_first": (
        "請先執行 quality 並提交判斷，再記錄研究者的回答。",
        "Run quality and submit your judgment before recording the researcher's answer.",
    ),
    "incomplete_report": (
        "提交判斷需要同時提供 --ai-level 和 --ai-assessment；--report 選填。",
        "Submitting a judgment needs --ai-level and --ai-assessment together; --report is optional.",
    ),
    "nothing_to_record": (
        "請提供 --answered-by、--question-source、--sources-draft、--sources 或 --model。",
        "Give --answered-by, --question-source, --sources-draft, --sources, or --model.",
    ),
    "note_alone": ("--note 需要搭配 --answered-by。", "--note goes with --answered-by."),
    "check_first": (
        "研究者選擇檢驗題目來源後，才能記錄來源。",
        "Sources can be recorded only after the researcher chose to check them.",
    ),
    "propose_first": (
        "請先執行 model 並提交推測的研究模型，再記錄研究者的回答。",
        "Run model and submit the inferred research model before recording the researcher's answer.",
    ),
    "incomplete_model": (
        "--report 需要搭配 --propose。",
        "--report goes with --propose.",
    ),
    "model_file_needed": (
        "--model corrected 需要搭配 --model-file；其他回答不需要。",
        "--model corrected needs --model-file; other answers do not take one.",
    ),
    "unknown_model": (
        "提交的推測是「無法判斷」，沒有可確認的模型。請記錄研究者說明的模型，或填尚未決定、不適用。",
        "The proposal was unknown, so there is no model to confirm. Record the model the researcher describes, or undecided or not-applicable.",
    ),
    "bad_model": ("研究模型檔無法使用：{reason}", "The model file cannot be used: {reason}"),
    "bad_sources": ("題目來源表無法使用：{reason}", "The question source table cannot be used: {reason}"),
    # Warnings
    "not_human": (
        "研究者表示這些問卷不是，或不全是由真人填寫。",
        "The researcher said that these answers were not, or not all, given by people.",
    ),
    "human_unsettled": (
        "研究者不確定問卷是否由真人填寫。",
        "The researcher is not sure whether people answered.",
    ),
    "sources_pending": (
        "研究者要求檢驗題目來源，但尚未完成。",
        "The researcher asked for a check of question sources. It is not finished.",
    ),
    "guides_not_done": (
        "這些引導沒有完成，資料包會註明：{names}",
        "These guides were not worked through, and the package says so: {names}",
    ),
    "model_undecided": (
        "研究者尚未決定研究模型。",
        "The researcher has not decided on a research model.",
    ),
    "model_items_missing": (
        "研究模型用到這些題目，但它們不在匯出題目中：{columns}",
        "The research model uses these items, but they are not exported: {columns}",
    ),
    "model_scale_differs": (
        "這些構面的題目與題目字典的量表不一致：{names}",
        "The items of these constructs differ from the scales in the codebook: {names}",
    ),
    "labels_without_codes": (
        "這些題目的答案像是量尺文字，但題目字典沒有 value_codes，因此不會轉成分數：{columns}",
        "The answers to these items look like scale wording, but the codebook has no value_codes, so they are not scored: {columns}",
    ),
    "sources_missing": (
        "這些題目沒有來源檢驗紀錄：{columns}",
        "No source check was recorded for these items: {columns}",
    ),
    "first_sheet": (
        "檔案有多個工作表，未指定時讀取第一個：{sheet}。全部：{sheets}",
        "The file has several worksheets; the first was read: {sheet}. All: {sheets}",
    ),
    "second_header": (
        "第一筆資料看起來像第二列欄名。若是如此，請使用 --header-rows 2。",
        "The first record looks like a second header row. If it is, use --header-rows 2.",
    ),
    "personal_items": (
        "選取的題目可能含有姓名、聯絡方式或編號：{columns}",
        "The selected items may hold names, contact details, or IDs: {columns}",
    ),
    "open_text": (
        "這些題目是開放題，資料檔會包含原文：{columns}",
        "These items are open-ended, and the data files will contain their text: {columns}",
    ),
    "possible_missing": (
        "這些題目有疑似缺失代碼但尚未設定：{codes}",
        "These items hold undeclared values that look like missing codes: {codes}",
    ),
    "time_unreadable": (
        "有 {count} 列的作答時間無法讀取，未檢查。",
        "Completion time could not be read in {count} rows; they were not checked.",
    ),
    "run_unchecked": (
        "沒有量尺題，因此沒有檢查連續相同答案。可用 --rating-item 指定題目。",
        "There are no rating items, so runs of identical answers were not checked. Name items with --rating-item.",
    ),
    "verification_failed": (
        "資料包未通過自動驗證，因此沒有寫入任何檔案。未通過：{checks}",
        "The package failed the automatic check, so nothing was written. Failed: {checks}",
    ),
    "not_a_package": (
        "這不是由 build 產生的資料包：{path}",
        "This is not a package written by build: {path}",
    ),
    "other_source": (
        "這個來源檔和資料包使用的檔案不同。",
        "This source file is not the one the package was built from.",
    ),
    "choices_unsplit": (
        "這些多選題沒有拆成 0/1 變數，因為題目字典沒有 multi_select_separator，或找不到重複出現的選項：{columns}",
        "These multi-select items were not split into 0/1 variables, because the codebook has no multi_select_separator or no option occurs more than once: {columns}",
    ),
    # Decisions
    "response_quality": (
        "作答中有較明顯的異常。這些問卷是否由真人填寫？若是，是否知道可能的原因，例如紙本批次登錄或重複送出？",
        "The answers show clear irregularities. Did real people fill in the survey? If so, do you know a likely reason, such as batch entry of paper forms or double submissions?",
    ),
    "question_source": (
        "是否要檢驗題目出自哪些已發表的量表或題庫？（可以略過）",
        "Should the questions be checked against published scales or item banks? (optional)",
    ),
    "research_model": (
        "從題目推測的研究模型與題目字典的量表不一致，哪一個正確？",
        "The research model inferred from the questions disagrees with the scales in the codebook. Which one is right?",
    ),
    "multi_select": (
        "多選題會拆成這些 0/1 變數，選項是否正確？",
        "Multi-select items will be split into these 0/1 variables. Are the options right?",
    ),
    "value_codes": ("這些答案文字對應的分數或代碼是否正確？", "Do these answers stand for these scores or codes?"),
    "scoring": ("量表分數的計算方式是否正確？", "Is this how the scales should be scored?"),
    "items": ("要匯出的題目是否正確？", "Are these the right items to export?"),
    "columns_left_out": ("這些欄位不會匯出，是否正確？", "These columns will not be exported. Is that right?"),
    "no_codebook": (
        "沒有題目字典，因此不會處理缺失代碼、反向題或量表。是否仍要繼續？",
        "There is no codebook, so missing codes, reverse items, and scales are not handled. Continue anyway?",
    ),
    "missing_codes": ("這些值是否代表未作答？", "Do these values mean no answer was given?"),
    "scales": ("這些題目是否屬於這些量表？", "Do these items belong to these scales?"),
    "reverse_items": ("這些題目是否需要反向計分？", "Are these items reverse scored?"),
    "attention_checks": ("這些注意力檢測題的正確答案是否正確？", "Are these the expected attention-check answers?"),
    "text_as_missing": (
        "這些題目含有無法轉成數字的答案，將視為缺失。是否正確？",
        "These items hold answers that are not numbers, which will count as missing. Is that right?",
    ),
    "code_or_wording": (
        "這些題目的答案既可能是選項文字，也可能是另一個選項的代碼，目前當作選項文字。資料登錄的是哪一種？若是代碼，請改寫 value_codes 的選項文字，例如把「1=2」改成「1 個=2」。",
        "Answers to these items could be an option's wording or another option's code; they are read as wording. Which was entered? If codes, change the wording in value_codes, for example from 1=2 to 1 child=2.",
    ),
    "outside_rules": (
        "這些答案超出題目字典的範圍或選項，但會原樣留在分析檔並計入平均數，只有量表分數不計入。是否要保留？若要留白，請把該數值加入 missing_codes。",
        "These answers are outside the range or options in the codebook. They stay in the analysis files and count in the means; only scale scores leave them out. Keep them? To blank a value, add it to missing_codes.",
    ),
    "review_rules": ("這些複核門檻是否合適？", "Are these review thresholds suitable?"),
}
FILES = {
    "analysis_data.csv": "Selected items with their imported values",
    "analysis_data_R.csv": "Analysis-ready data for R",
    "analysis_data_Python.csv": "Analysis-ready data for Python",
    "analysis_data_SPSS.csv": "Analysis-ready data read by analysis_spss.sps",
    "analysis_data_AMOS.csv": "Numeric items only, for AMOS",
    "analysis_data_MATLAB.csv": "Analysis-ready data for MATLAB",
    "analysis_data.sav": "SPSS file with labels, ready to open",
    "scale_scores.csv": "How each scale was scored, with summary figures",
    "transformation_log.csv": "How many answers each conversion step changed",
    "verification.json": "Result of reading everything back and calculating it again",
    "variable_dictionary.csv": "Safe variable names mapped to original item names",
    "value_labels.csv": "Answer codes and labels from the source file",
    "analysis_schema.json": "Variable types",
    "survey_data_report.html": "Descriptive data-quality report for people",
    "variable_profile.csv": "Missing and answered counts per item",
    "descriptive_summary.csv": "Descriptive statistics per item",
    "categorical_frequencies.csv": "Answer frequencies without open-ended text",
    "review_flags.csv": "Rows to review, with reasons",
    "questionnaire_codebook.csv": "Codebook that was applied",
    "codebook_findings.csv": "Rows that break a codebook rule",
    "import_notices.csv": "Items whose stray text changed their treatment",
    "scale_reliability.csv": "Cronbach's alpha per scale",
    "scale_notes.csv": "Why a scale was skipped or answers were left out",
    "scale_item_diagnostics.csv": "Item-total correlation and alpha if deleted",
    "review_settings.json": "Settings and result counts",
    "analysis_python.py": "Descriptive script for Python",
    "analysis_R.R": "Descriptive script for R",
    "analysis_spss.sps": "Import, labels, and descriptives for SPSS",
    "analysis_matlab.m": "Descriptive script for MATLAB",
    "README.txt": "Guide to the package",
    "response_quality.md": "Irregularities in the answers, as judged by the AI",
    "research_model.md": "Research model inferred by the AI, with any answer from the researcher",
    "research_model.json": "Research model settled with the researcher",
    "question_sources.csv": "Academic source of each question, as checked",
    "run_config.json": "Reusable settings for --config",
}
