"""Wording for questionnaire design: advice, messages, and participant-facing text."""

from __future__ import annotations

PEW = ("Pew Research Center, Writing Survey Questions", "https://www.pewresearch.org/writing-survey-questions/")
AAPOR = ("AAPOR, Best Practices for Survey Research (2022)", "https://aapor.org/wp-content/uploads/2023/06/Survey-Best-Practices.pdf")
BOATENG = ("Boateng et al. (2018), Best Practices for Developing and Validating Scales", "https://doi.org/10.3389/fpubh.2018.00149")
BEATON = ("Beaton et al. (2000), Guidelines for Cross-Cultural Adaptation of Self-Report Measures", "https://doi.org/10.1097/00007632-200012150-00014")
PODSAKOFF = ("Podsakoff et al. (2003), Common method biases in behavioral research", "https://doi.org/10.1037/0021-9010.88.5.879")
GALESIC = ("Galesic & Bosnjak (2009), Effects of Questionnaire Length", "https://doi.org/10.1093/poq/nfp031")
MEADE = ("Meade & Craig (2012), Identifying careless responses in survey data", "https://doi.org/10.1037/a0028085")
PIPA = ("개인정보 보호법 (Republic of Korea)", "https://www.law.go.kr/법령/개인정보보호법")
PRIVACY_KR = ("개인정보 포털 (Republic of Korea)", "https://www.privacy.go.kr/front/contents/cntntsView.do?contsNo=78")

# (stage, Chinese, English, sources, country or None)
PRINCIPLES = (
    ("plan", "先寫下研究問題與變數，再寫題目。每一題都要說得出會用在哪個分析；說不出來就刪掉。",
     "Write down the research questions and variables before any question. Drop a question if you cannot say which analysis will use it.", (), None),
    ("plan", "校方、指導教授與倫理審查委員會（IRB）的規定優先於這裡的建議。是否需要審查，發放前先向學校確認。",
     "The rules of the institution, the supervisor, and the ethics board (IRB) come before this advice. Ask the institution whether review is needed before distributing.", (AAPOR,), None),
    ("plan", "先找已發表且驗證過的量表，並確認能否使用。真的找不到合適的才自編。",
     "Look for a published, validated scale first and check that it may be used. Write new items only when none fits.", (), None),
    ("wording", "一題只問一件事。",
     "Ask about one thing per question.", (PEW, AAPOR), None),
    ("wording", "用受訪者聽得懂的簡短、具體用語，避免術語和縮寫。",
     "Use short, concrete words that respondents know. Avoid jargon and abbreviations.", (PEW, AAPOR), None),
    ("wording", "用語保持中立，不暗示哪個答案比較好。",
     "Keep the wording neutral and do not hint at a preferred answer.", (PEW, AAPOR), None),
    ("wording", "避免雙重否定。",
     "Avoid double negatives.", (PEW,), None),
    ("options", "選項要涵蓋所有情況，而且彼此不重疊。",
     "Options should cover every case and not overlap.", (PEW, AAPOR), None),
    ("options", "「同意／不同意」格式容易引出附和的回答。自編題可改用針對內容的選項，例如「非常不滿意」到「非常滿意」；沿用既有量表時保留原格式。",
     "Agree-disagree formats invite agreeable answers. For new items, consider options about the content, such as very dissatisfied to very satisfied. Keep the original format of an established scale.", (PEW,), None),
    ("options", "量尺點數：單極題 5 點、雙極題 7 點是常見建議，2 至 3 點的信度較低。同一構面使用同一種量尺。",
     "Scale points: five for unipolar and seven for bipolar items is a common recommendation; two or three are less reliable. Use one scale within a construct.", (BOATENG,), None),
    ("scale", "自編量表時，初稿題數至少是最後想保留題數的兩倍。",
     "When developing a scale, draft at least twice as many items as you want to keep.", (BOATENG,), None),
    ("scale", "翻譯量表時，由不同人翻譯、整合、回譯，經專家討論後再預試，並記錄修改之處。",
     "When translating a scale, use independent translations, a synthesis, a back-translation, an expert review, and a pretest, and record every change.", (BEATON,), None),
    ("order", "由簡單、切題的題目開始，同主題放在一起，先問一般再問具體。",
     "Begin with easy, relevant questions, keep topics together, and go from general to specific.", (PEW, AAPOR), None),
    ("order", "收入、學歷、年齡等背景題放後面，除非要用來篩選受訪者。",
     "Put background questions such as income, education, and age late, unless they decide who takes part.", (PEW,), None),
    ("order", "自變數和依變數由同一人在同一時間回答時，關聯可能被高估。可分開放置、保證匿名，或分次、分來源收集。",
     "When one person answers predictors and outcomes at one time, their relation can be inflated. Separate them, protect anonymity, or collect them at different times or from different sources.", (PODSAKOFF,), None),
    ("burden", "問卷越短越好。標示的時間越長，願意開始和完成的人越少，後段的回答品質也較差。",
     "Keep it short. The longer the stated time, the fewer people start and finish, and later answers get worse.", (GALESIC, AAPOR), None),
    ("burden", "題數多時，可加入一題注意力檢測，但不要用來刁難受訪者。",
     "In a long questionnaire, one attention check can help. Do not use it to trick people.", (MEADE,), None),
    ("ethics", "開頭說明研究目的、所需時間、自願參與、資料用途、保存期限與聯絡方式，並取得同意。",
     "Open with the purpose, time needed, voluntary participation, use of the data, how long it is kept, and a contact, and ask for consent.", (), None),
    ("ethics", "只收集必要資料。能不收姓名和聯絡方式就不收；背景題組合起來也可能認出個人。",
     "Collect only what is needed. Leave out names and contacts if you can; background answers combined can also identify a person.", (AAPOR,), None),
    ("ethics", "敏感題放後面，事先告知，並允許跳過或選「不想回答」。",
     "Put sensitive questions late, announce them, and allow skipping or \"prefer not to answer\".", (AAPOR,), None),
    ("ethics", "在韓國收集個人資料並取得同意時，須告知：收集目的、收集項目、保存與使用期間，以及可以拒絕同意和拒絕的後果。",
     "In Korea, consent to collect personal data must state the purpose, the items, how long they are kept and used, and the right to refuse with any consequence of refusing.", (PIPA,), "KR"),
    ("ethics", "在韓國收集未滿 14 歲兒童的個人資料，須取得法定代理人同意。",
     "In Korea, collecting personal data from children under 14 needs the consent of a legal guardian.", (PRIVACY_KR,), "KR"),
    ("test", "正式發放前做認知訪談：找 5 至 15 位與目標對象相近的人邊答邊說，分 2 至 3 輪修改。",
     "Before launch, hold cognitive interviews: 5 to 15 people like your respondents think aloud, in 2 to 3 rounds of revision.", (BOATENG,), None),
    ("test", "再做一次完整預試，從發放、填答到匯出與分析都走一遍，並記錄實際作答時間。",
     "Then pilot the whole process, from distribution through export and analysis, and record the real completion time.", (AAPOR,), None),
)

INTERVIEW = (
    ("purpose", "您想用這份問卷回答什麼研究問題？有沒有假設？", "What research question should this questionnaire answer? Are there hypotheses?"),
    ("model", "研究模型是什麼？有哪些自變數、依變數、中介、調節或控制變數？", "What is the research model, with its independent, dependent, mediating, moderating, or control variables?"),
    ("population", "要問誰？預計多少人？有沒有未成年人或其他需要特別保護的對象？", "Who will answer, and about how many? Are there minors or others who need special protection?"),
    ("existing_scales", "有沒有指定或偏好的既有量表？是否已取得使用許可？", "Are there scales you must or want to use? Do you have permission?"),
    ("mode_language", "用什麼語言？線上、紙本還是訪談？使用哪個平台？", "Which language? Online, on paper, or by interview? On which platform?"),
    ("length", "希望受訪者幾分鐘內完成？", "How many minutes should it take?"),
    ("ethics", "倫理審查（IRB）目前的狀態是什麼？學校對同意書或問卷格式有沒有規定？", "What is the status of ethics review (IRB)? Does your institution prescribe a consent form or questionnaire format?"),
    ("contact", "問卷上要放哪位研究者、哪個單位和聯絡方式？資料會保存多久？", "Which researcher, institution, and contact should appear? How long will the data be kept?"),
)

AGENT_RULES = (
    ("先訪談研究者，不要自行假設研究模型、對象或倫理狀態。", "Interview the researcher first. Do not assume the model, the population, or the ethics status."),
    ("量表題必須填來源。引用的文獻要實際打開並比對文字，找不到就標為 self_made，不可編造。", "Every rating item needs a source. Open the reference and compare the wording. Mark it self_made if there is none; never invent one."),
    ("受著作權保護的量表，先請研究者確認使用許可，再放入原文。", "For a copyrighted scale, have the researcher confirm permission before you include its wording."),
    ("工具的文字檢查只是提示，會漏掉也會誤報。您仍須依注意事項逐題閱讀。", "The wording checks are hints; they miss things and raise false alarms. Read every question against the principles yourself."),
    ("把預覽檔交給研究者看過、確認決定後，才能執行 design build。", "Give the researcher the preview and have the decisions approved before running design build."),
)

# code: (Chinese, English)
ISSUES = {
    "schema": ("格式不符：{expected}", "Does not match the format: {expected}"),
    "duplicate_code": ("題目代碼重複：{value}", "Repeated question code: {value}"),
    "unknown_scale": ("沒有定義這個量尺：{value}", "This scale is not defined: {value}"),
    "bad_condition": ("跳答條件必須指向前面的選擇題，且代碼存在。", "The condition must point to an earlier choice question and existing codes."),
    "bad_model": ("研究模型有誤：{reason}", "The research model is wrong: {reason}"),
    "source_missing": ("量表題必須填寫來源（source）；自編題填 self_made。", "A rating item needs a source; use self_made for your own."),
    "source_incomplete": ("聲稱有來源時，必須填 source_scale、citation 和 source_url。", "A claimed source needs source_scale, citation, and source_url."),
    "consent_missing": ("同意說明缺少：{value}", "The consent text lacks: {value}"),
    "placeholder": ("還有未填完的文字：{value}", "Unfinished text remains: {value}"),
    "duplicate_text": ("和 {value} 的題目文字完全相同。", "Has the same wording as {value}."),
    "two_questions": ("可能一題問了兩件事（{value}）。若是，請拆成兩題。", "May ask two things at once ({value}). If so, split it."),
    "leading": ("用語可能引導答案（{value}）。", "The wording may lead the respondent ({value})."),
    "double_negative": ("出現兩個以上否定詞，容易誤解。", "Two or more negations are easy to misread."),
    "negative_item": ("這是否定句，但沒有標為反向題。請確認計分方向。", "This is worded negatively but not marked as reverse scored. Check its direction."),
    "absolute": ("使用絕對用語（{value}），受訪者可能很難同意或不同意。", "Uses an absolute term ({value}), which is hard to agree or disagree with."),
    "vague_time": ("時間或頻率不明確（{value}）。可改為具體期間，例如「過去一個月」。", "The time or frequency is vague ({value}). Consider a fixed period, such as the past month."),
    "long_question": ("題目偏長，可考慮縮短。", "This is long; consider shortening it."),
    "abbreviation": ("受訪者可能不懂縮寫：{value}", "Respondents may not know this abbreviation: {value}"),
    "identifier": ("會收集可辨識個人的資料。請確認必要性，並在同意說明中交代。", "Collects data that identifies a person. Make sure it is needed and explained in the consent text."),
    "sensitive": ("敏感題應允許不作答：加入「不想回答」，或設為非必答。", "A sensitive question should be optional: add \"prefer not to answer\" or make it not required."),
    "number_codes": (
        "選項「{value}」的文字是數字，卻也是另一個選項的代碼，登錄後無法分辨。請讓代碼等於這個數字，或改寫文字，例如「1 個」。",
        "The option {value} is worded as a number that is also another option's code, so answers could not be told apart. Use the number itself as its code, or change the wording, for example to 1 child.",
    ),
    "options_overlap": ("選項範圍重疊：{value}", "Options overlap: {value}"),
    "options_gap": ("選項之間有缺口：{value}", "Options leave a gap: {value}"),
    "multi_none": ("複選題沒有「以上皆非」或類似選項，無法區分「都不符合」和「漏答」。", "This multi-select has no \"none of these\", so \"none apply\" and \"skipped\" look alike."),
    "multi_comma": ("複選題的選項含逗號。Google Forms 用逗號分隔答案，匯出後會無法拆分。", "A multi-select option contains a comma. Google Forms separates answers with commas, so the export could not be split."),
    "few_points": ("只有 {value} 點，信度通常較低；5 或 7 點較常見。", "Has only {value} points, which tends to lower reliability; 5 or 7 is more common."),
    "many_points": ("有 {value} 點，受訪者可能難以區分。", "Has {value} points, which may be hard to tell apart."),
    "no_midpoint": ("沒有中間選項。請確認這是刻意的設計。", "Has no midpoint. Check that this is intended."),
    "scale_codes": ("量尺代碼應為由小到大的連續整數。", "Scale codes should be consecutive integers from low to high."),
    "agree_format": ("使用「同意程度」量尺，容易出現附和傾向。沿用既有量表可保留；自編題可考慮改用針對內容的選項。", "Uses an agreement scale, which invites agreeable answers. Keep it for established scales; for new items consider options about the content."),
    "mixed_scales": ("構面「{value}」混用不同量尺，無法直接加總或計算信度。", "Construct {value} mixes different scales, so its items cannot simply be summed or tested for reliability."),
    "few_items": ("構面「{value}」只有 {count} 題量尺題。潛在構面通常至少需要 3 題。", "Construct {value} has only {count} rating items. A latent construct usually needs at least 3."),
    "unlinked_construct": ("構面「{value}」沒有出現在任何路徑。", "Construct {value} appears in no path."),
    "unused_questions": ("這些題目沒有連到研究模型，請確認是否需要：{value}", "These questions are not linked to the research model. Check that they are needed: {value}"),
    "reverse_alone": ("標為反向題，但不屬於任何多題構面，因此不會反向計分。", "Marked as reverse scored but not part of a multi-item construct, so it will not be reversed."),
    "same_source": ("自變數與依變數由同一人同時作答，可能有共同方法偏誤。請考慮分開放置、匿名或分次收集。", "The same person answers predictors and outcomes at once, which may cause common method bias. Consider separating them, anonymity, or collecting at different times."),
    "title_reveals": ("章節標題直接顯示構面名稱「{value}」，可能影響作答。可改用中性標題。", "The section title shows the construct name {value}, which may influence answers. Consider a neutral title."),
    "background_first": ("背景題或敏感題放在最前面。除非用於篩選，建議移到後面。", "Background or sensitive questions come first. Unless they screen respondents, move them later."),
    "too_long": ("預估需要約 {value} 分鐘，可能影響完成率與回答品質。", "Takes an estimated {value} minutes, which may hurt completion and answer quality."),
    "long_grid": ("連續 {value} 題使用同一量尺，容易出現機械式作答。可分段或穿插說明。", "{value} items in a row share one scale, which invites mechanical answers. Consider splitting them up."),
    "many_open": ("有 {value} 題開放題，負擔較重。", "Has {value} open-ended questions, which is a heavy burden."),
    "no_attention": ("量尺題達 {value} 題，但沒有注意力檢測題。可考慮加入一題。", "Has {value} rating items but no attention check. Consider adding one."),
    "minors": ("對象包含未成年人：請確認法定代理人同意與倫理審查要求。", "Includes minors: check guardian consent and ethics requirements."),
    "ethics_open": ("倫理審查狀態未定。取得學校的明確答覆前，不要發放。", "The ethics status is open. Do not distribute before the institution has given a clear answer."),
    "permission": ("使用許可未確認：{value}", "Permission is not confirmed: {value}"),
    "adapted": ("這些題目經過翻譯或改編，需要回譯、專家審查與預試：{value}", "These items were translated or adapted and need back-translation, expert review, and a pretest: {value}"),
    "self_made": ("這些量尺題是自編題，需要專家審查、預試與信效度檢驗：{value}", "These rating items are self-made and need expert review, a pretest, and validation: {value}"),
    "no_model": ("沒有填研究模型，因此無法檢查題目是否足以回答研究問題。", "No research model is given, so the questions cannot be checked against it."),
    "no_time": ("同意說明沒有交代作答時間或參與內容。", "The consent text does not say what taking part involves or how long it takes."),
    "form_logic": ("Google Forms 腳本不會自動跳題，只會在題目下顯示條件；這些題目在表單中設為非必答：{value}", "The Google Forms script does not skip questions; it shows the condition below them and makes them optional: {value}"),
}

CONSENT_FIELDS = ("purpose", "participation", "voluntary", "data_use", "retention", "contact", "risks", "compensation")
CONSENT_REQUIRED = ("purpose", "voluntary", "data_use", "retention", "contact")

# What respondents read, by questionnaire language.
RESPONDENT = {
    "ko": {
        "font": "Malgun Gothic", "locale": "ko-KR", "consent_title": "연구 참여 안내 및 동의",
        "purpose": "연구 목적", "participation": "참여 내용 및 소요 시간", "voluntary": "자발적 참여",
        "data_use": "자료 이용 및 비밀 보장", "retention": "보관 기간 및 폐기", "contact": "문의처",
        "risks": "예상되는 위험 및 불편", "compensation": "보상",
        "consent_question": "위 내용을 읽고 이해하였으며, 연구 참여에 동의하십니까?",
        "agree": "동의합니다", "disagree": "동의하지 않습니다",
        "single": "하나만 선택", "multi": "해당하는 것을 모두 선택", "optional": "선택 응답",
        "only_if": "{number}번 문항에서 {answers}에 응답한 분만 답해 주십시오.",
        "range": "{low}~{high}", "at_least": "{low} 이상", "at_most": "{high} 이하", "date": "______년 ____월 ____일", "closing": "설문에 참여해 주셔서 감사합니다.",
        "draft": "초안 – 배포 금지", "item": "문항",
    },
    "zh-Hant": {
        "font": "Microsoft JhengHei", "locale": "zh-TW", "consent_title": "研究說明與參與同意",
        "purpose": "研究目的", "participation": "參與內容與所需時間", "voluntary": "自願參與",
        "data_use": "資料使用與保密", "retention": "保存期限與銷毀", "contact": "聯絡方式",
        "risks": "可能的風險與不適", "compensation": "酬謝",
        "consent_question": "您是否已閱讀並了解以上內容，並同意參與本研究？",
        "agree": "同意", "disagree": "不同意",
        "single": "請選一項", "multi": "可複選", "optional": "可不作答",
        "only_if": "第 {number} 題回答{answers}者請作答。",
        "range": "{low}～{high}", "at_least": "{low} 以上", "at_most": "{high} 以下", "date": "______年____月____日", "closing": "感謝您填寫問卷。",
        "draft": "草稿－請勿發放", "item": "題目",
    },
    "zh-Hans": {
        "font": "Microsoft YaHei", "locale": "zh-CN", "consent_title": "研究说明与参与同意",
        "purpose": "研究目的", "participation": "参与内容与所需时间", "voluntary": "自愿参与",
        "data_use": "资料使用与保密", "retention": "保存期限与销毁", "contact": "联系方式",
        "risks": "可能的风险与不适", "compensation": "酬谢",
        "consent_question": "您是否已阅读并了解以上内容，并同意参与本研究？",
        "agree": "同意", "disagree": "不同意",
        "single": "请选一项", "multi": "可多选", "optional": "可不作答",
        "only_if": "第 {number} 题回答{answers}者请作答。",
        "range": "{low}～{high}", "at_least": "{low} 以上", "at_most": "{high} 以下", "date": "______年____月____日", "closing": "感谢您填写问卷。",
        "draft": "草稿－请勿发放", "item": "题目",
    },
    "en": {
        "font": "Calibri", "locale": "en-US", "consent_title": "Study information and consent",
        "purpose": "Purpose", "participation": "What taking part involves", "voluntary": "Voluntary participation",
        "data_use": "Use and confidentiality of data", "retention": "Storage and deletion", "contact": "Contact",
        "risks": "Possible risks and discomfort", "compensation": "Compensation",
        "consent_question": "Have you read and understood the information above, and do you agree to take part?",
        "agree": "I agree", "disagree": "I do not agree",
        "single": "Choose one", "multi": "Choose all that apply", "optional": "Optional",
        "only_if": "Answer only if you chose {answers} in question {number}.",
        "range": "{low} to {high}", "at_least": "{low} or more", "at_most": "up to {high}", "date": "Year ______  Month ____  Day ____", "closing": "Thank you for completing this questionnaire.",
        "draft": "DRAFT – do not distribute", "item": "Item",
    },
}

DECISIONS = {
    "study": ("研究目的、對象、施測方式與倫理狀態是否正確？", "Are the purpose, population, mode, and ethics status right?"),
    "research_model": ("這是您的研究模型嗎？構面與題目的對應是否正確？", "Is this your research model, and do the items belong to these constructs?"),
    "no_model": ("這份問卷沒有研究模型。是否仍要繼續？", "This questionnaire has no research model. Continue anyway?"),
    "question_sources": ("題目來源、改編方式與使用許可是否正確？", "Are the sources, adaptations, and permissions right?"),
    "reverse_items": ("這些題目是否需要反向計分？", "Are these items reverse scored?"),
    "personal_data": ("這些題目會收集個人或敏感資料，是否必要？", "These questions collect personal or sensitive data. Are they necessary?"),
    "consent_text": ("同意說明是否符合實際做法與學校規定？", "Does the consent text match what you will do and your institution's rules?"),
    "open_warnings": ("這些提醒尚未處理。是否接受，或要先修改？", "These warnings are still open. Do you accept them, or revise first?"),
}
