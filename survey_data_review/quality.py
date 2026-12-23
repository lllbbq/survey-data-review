"""Look for traces of generated or copied responses. Traces are not proof.

Every signal has ordinary explanations, and a capable AI can answer without leaving
any of them, so results are described as a signal level and never as a probability.
"""

from __future__ import annotations

import re
import zlib

import numpy as np
import pandas as pd

from . import checks, inspection
from .answers import to_number
from .reading import Survey

MINIMUM_ROWS = 30
# Everybody is compared with everybody among this many responses in a row; larger files are compared in parts.
PAIR_LIMIT = 10_000
TEXT_LIMIT = 5000
PERMUTATIONS = 40
LEVELS = ("insufficient", "low", "moderate", "high")
OPEN_QUESTION = re.compile(
    r"comment|feedback|opinion|suggest|describe|explain|why|open.?ended"
    r"|意見|意见|建議|建议|原因|看法|感想|說明|说明|請寫|请写|의견|이유|건의|제안|소감|서술|자유",
    re.IGNORECASE,
)
AI_PHRASES = re.compile(
    r"as an ai\b|as a language model|i(?:'m| am) an ai\b|i cannot answer (?:this|that) as"
    r"|作為(?:一個|一名)?\s?(?:ai|人工智[能慧]|語言模型)|作为(?:一个|一名)?\s?(?:ai|人工智能|语言模型)"
    r"|(?:ai|인공지능|언어 모델)(?:로서|으로서|이기 때문에)",
    re.IGNORECASE,
)

# code: (what it means, ordinary explanation), each in Chinese and English
SIGNALS = {
    "ai_phrases": (
        ("開放題出現 AI 自稱的語句。", "受訪者可能在引述或談論 AI。"),
        ("Open answers contain phrases an AI uses about itself.", "Respondents may be quoting or discussing AI."),
    ),
    "repeated_text": (
        ("不同受訪者的開放題有相同或幾乎相同的長句。", "題目可能提供範例文字，或同一人重複送出。"),
        ("Different respondents gave identical or nearly identical long answers.", "The question may offer sample wording, or one person may have submitted twice."),
    ),
    "copied_rows": (
        ("有些受訪者的量尺題答案與別人完全相同。", "題數少、選項少或群體相似時會自然發生；也可能是重複送出。"),
        ("Some respondents gave exactly the same set of rating answers.", "This happens naturally with few items, few options, or similar respondents. It can also be a double submission."),
    ),
    "near_copies": (
        ("有些受訪者的答案與別人只差極少數題目，明顯高於這份問卷的一般相似度。", "作答非常一致的人彼此會很像。"),
        ("Some respondents differ from another on very few items, well beyond what is usual in this survey.", "People who answer very uniformly resemble one another."),
    ),
    "unrelated_items": (
        ("量尺題之間幾乎沒有關聯，像是各題獨立產生。", "題目本來就測量互不相關的內容，或題目選取不當。"),
        ("Rating items are almost unrelated, as if each had been generated separately.", "The items may measure unrelated things, or the wrong items were included."),
    ),
    "few_extremes": (
        ("幾乎沒有人選擇最高或最低選項，答案異常集中。", "題目用語溫和、族群或文化上偏好中間選項。"),
        ("Almost nobody chose the highest or lowest option.", "Mild wording, or a group or culture that prefers middle options."),
    ),
    "uniform_duration": (
        ("每個人的作答時間異常接近。", "平台可能設定固定時間，或在課堂上統一填答。"),
        ("Completion times are unusually alike.", "The platform may set a fixed time, or a class may have answered together."),
    ),
    "fast_completion": (
        ("許多人每題平均不到一秒。", "欄位單位可能不是秒，或問卷有大量跳題。"),
        ("Many respondents averaged under one second per item.", "The column may not be in seconds, or many items may have been skipped."),
    ),
    "regular_submissions": (
        ("送出時間的間隔異常規律。", "資料可能是人工或排程批次登錄。"),
        ("Responses arrived at unusually regular intervals.", "Paper answers may have been entered in batches."),
    ),
    "repeated_ids": (
        ("有重複的受試者編號或 IP。", "同一機構或家庭可能共用 IP，或同一人修正後重送。"),
        ("Respondent IDs or IP addresses repeat.", "An institution or household may share an IP, or someone may have resubmitted."),
    ),
}
FAMILIES = {
    "ai_phrases": "open_text", "repeated_text": "open_text",
    "copied_rows": "rating_answers", "near_copies": "rating_answers",
    "unrelated_items": "rating_answers", "few_extremes": "rating_answers",
    "uniform_duration": "timing", "fast_completion": "timing", "regular_submissions": "timing",
    "repeated_ids": "identifiers",
}


def _rating_matrix(survey: Survey, columns: list[dict[str, object]]) -> pd.DataFrame:
    """Rating items as numbers; text categories become codes, missing codes are dropped."""
    frame = pd.DataFrame(index=survey.frame.index)
    for entry in columns:
        if entry["suggested_role"] != "item":
            continue
        name = entry["name"]
        if entry["suggested_question_type"] == "numeric":
            numbers = to_number(survey.frame[name]).astype(float)
            codes = [
                code for code in entry.get("possible_missing_codes", [])
                if isinstance(code, int)
            ]
            frame[name] = numbers.mask(numbers.isin(codes))
        elif entry["suggested_question_type"] == "single_select":
            frame[name] = survey.frame[name]
    rating = checks.suggest_rating_items(frame, list(frame.columns))
    coded = pd.DataFrame(index=frame.index)
    for name in rating:
        if pd.api.types.is_numeric_dtype(frame[name].dtype):
            coded[name] = frame[name]
        else:
            codes = pd.factorize(frame[name], sort=True)[0].astype(float)
            coded[name] = np.where(codes < 0, np.nan, codes)
    return coded


def _signal(code: str, strength: str, value: object, rows: list[int] | None = None) -> dict:
    return {
        "code": code, "family": FAMILIES[code], "strength": strength,
        "value": value, "rows": sorted(rows or []),
    }


def _parts(count: int, limit: int) -> list[slice]:
    return [slice(start, start + limit) for start in range(0, count, limit)]


def _closest(matrix: np.ndarray) -> np.ndarray:
    """For each row, the largest share of answers that it has in common with another row."""
    marks = np.concatenate([matrix == value for value in np.unique(matrix)], axis=1).astype(np.float32)
    best = np.zeros(len(matrix))
    for part in _parts(len(matrix), 500):
        same = marks[part] @ marks.T
        same[np.arange(len(same)), np.arange(part.start, part.start + len(same))] = 0
        best[part] = same.max(axis=1)
    return best / matrix.shape[1]


def _copies(rating: pd.DataFrame, partly: dict[str, int]) -> list[dict]:
    complete = rating.dropna()
    # Flat response styles match each other without any copying.
    values = complete.to_numpy()
    if len(complete) < MINIMUM_ROWS or values.shape[1] < 10:
        return []
    top_share = np.array([np.unique(row, return_counts=True)[1].max() / len(row) for row in values])
    varied = complete[top_share <= 0.6]
    if len(varied) < MINIMUM_ROWS:
        return []
    found: list[dict] = []
    copied = varied.duplicated(keep=False)
    if copied.any():
        share = float(copied.mean())
        found.append(
            _signal(
                "copied_rows", "strong" if share >= 0.05 and copied.sum() >= 4 else "notice",
                {"rows": int(copied.sum()), "share": round(share, 3)},
                [int(row) for row in varied.index[copied]],
            )
        )
    rest = varied[~copied]
    width = rest.shape[1]
    if width >= 15 and len(rest) >= MINIMUM_ROWS:
        matrix = rest.to_numpy()
        best = np.concatenate([_closest(matrix[part]) for part in _parts(len(matrix), PAIR_LIMIT)])
        if len(matrix) > PAIR_LIMIT:
            partly["rating_answers"] = PAIR_LIMIT
        # Compare with this survey's own usual similarity, not a fixed cut-off alone.
        middle = float(np.median(best))
        spread = float(np.median(np.abs(best - middle))) * 1.4826
        near = (best >= 0.85) & (best >= middle + max(0.15, 4 * spread))
        if near.sum() >= 2:
            share = float(near.mean())
            found.append(
                _signal(
                    "near_copies", "strong" if share >= 0.05 and near.sum() >= 4 else "notice",
                    {"rows": int(near.sum()), "share": round(share, 3), "usual_match": round(middle, 2)},
                    [int(row) for row in rest.index[near]],
                )
            )
    return found


def _structure(rating: pd.DataFrame) -> list[dict]:
    complete = rating.dropna()
    varying = complete.loc[:, complete.nunique() > 1]
    rows, width = varying.shape
    found: list[dict] = []
    if rows >= 50 and width >= 6:
        values = varying.to_numpy(dtype=float)

        def strongest(matrix: np.ndarray) -> float:
            return float(np.linalg.eigvalsh(np.corrcoef(matrix, rowvar=False))[-1])

        random = np.random.default_rng(0)
        shuffled = [strongest(random.permuted(values, axis=0)) for _ in range(PERMUTATIONS)]
        observed, usual = strongest(values), max(shuffled)
        if observed <= usual:
            found.append(
                _signal(
                    "unrelated_items", "strong",
                    {"first_eigenvalue": round(observed, 2), "if_unrelated": round(usual, 2)},
                )
            )
    if len(complete) >= MINIMUM_ROWS and width >= 6:
        low, high = float(np.nanmin(complete)), float(np.nanmax(complete))
        if high - low >= 4:
            values = complete.to_numpy(dtype=float)
            share = float(((values == low) | (values == high)).mean())
            if share < 0.03:
                found.append(_signal("few_extremes", "notice", {"share": round(share, 3)}))
    return found


def _alike(grams: list[set[str]], share: float = 0.7) -> list[int]:
    """Positions whose text shares at least this much with some other text."""
    buckets = 2048
    marks = np.zeros((len(grams), buckets), dtype=np.float32)
    for place, pieces in enumerate(grams):
        marks[place, [zlib.crc32(piece.encode()) % buckets for piece in pieces]] = 1
    sizes = marks.sum(axis=1)
    found: set[int] = set()
    for start in range(0, len(grams), 500):
        common = marks[start:start + 500] @ marks.T
        rough = common / (sizes[start:start + 500, None] + sizes[None, :] - common)
        rough[np.arange(len(rough)), np.arange(start, start + len(rough))] = 0
        # Buckets can collide, so confirm the closest few on the real pieces.
        nearest = np.argpartition(-rough, min(3, len(grams) - 1), axis=1)[:, :3]
        for row, others in enumerate(nearest):
            own = grams[start + row]
            for other in others:
                if other == start + row or rough[row, other] < share - 0.1:
                    continue
                if len(own & grams[other]) / len(own | grams[other]) >= share:
                    found |= {start + row, int(other)}
    return sorted(found)


def _open_text(survey: Survey, names: list[str], partly: dict[str, int]) -> list[dict]:
    phrases: list[int] = []
    repeated: set[int] = set()
    answered = 0
    for name in names:
        text = survey.frame[name].dropna().astype(str).str.strip()
        phrases += [int(row) for row in text.index[text.str.contains(AI_PHRASES)]]
        # Short replies such as "none" repeat in any survey.
        long = text[text.str.len() >= 15].str.lower().str.replace(r"\s+", " ", regex=True)
        answered += len(long)
        if len(long) < 5:
            continue
        repeated |= set(map(int, long.index[long.duplicated(keep=False)]))
        # Exact copies are found; what is left to compare are the different texts.
        texts = long.drop_duplicates()
        for part in _parts(len(texts), TEXT_LIMIT):
            chosen = texts.iloc[part]
            grams = [{word[i:i + 3] for i in range(len(word) - 2)} for word in chosen]
            repeated |= {int(chosen.index[place]) for place in _alike(grams)}
        if len(texts) > TEXT_LIMIT:
            partly["open_text"] = TEXT_LIMIT
    found = []
    if phrases:
        found.append(
            _signal("ai_phrases", "strong", {"rows": len(set(phrases))}, list(set(phrases)))
        )
    if repeated:
        share = len(repeated) / max(answered, 1)
        strong = len(repeated) >= 4 and share >= 0.1
        found.append(
            _signal(
                "repeated_text", "strong" if strong else "notice",
                {"rows": len(repeated), "share": round(share, 3)}, list(repeated),
            )
        )
    return found


def _timing(survey: Survey, by_role: dict[str, list[str]], items: int) -> tuple[list[dict], bool]:
    found: list[dict] = []
    checked = False
    for name in by_role.get("duration", [])[:1]:
        seconds = checks.parse_durations(survey.frame[name]).dropna()
        if len(seconds) < MINIMUM_ROWS or seconds.median() <= 0:
            continue
        checked = True
        middle = seconds[seconds.between(seconds.quantile(0.05), seconds.quantile(0.95))]
        variation = float(middle.std() / middle.mean())
        if variation < 0.1:
            found.append(_signal("uniform_duration", "strong", {"variation": round(variation, 3)}))
        fast = seconds < items
        if items >= 10 and fast.mean() >= 0.1:
            found.append(
                _signal(
                    "fast_completion", "strong" if fast.mean() >= 0.3 else "notice",
                    {"rows": int(fast.sum()), "share": round(float(fast.mean()), 3)},
                    [int(row) for row in fast.index[fast]],
                )
            )
    for name in by_role.get("timestamp", [])[-1:]:
        times = checks.timestamps(survey.frame[name]).dropna().sort_values()
        gaps = times.diff().dropna().dt.total_seconds()
        gaps = gaps[gaps > 0]
        # Dates without a time of day say nothing about intervals.
        if len(gaps) < MINIMUM_ROWS or (gaps % 60 == 0).all() and gaps.median() >= 43_200:
            continue
        checked = True
        middle = gaps[gaps.between(gaps.quantile(0.1), gaps.quantile(0.9))]
        variation = float(middle.std() / middle.mean())
        if variation < 0.25 and gaps.nunique() > 1 or gaps.nunique() == 1:
            found.append(_signal("regular_submissions", "strong", {"variation": round(variation, 3)}))
    return found, checked


def _identifiers(survey: Survey, by_role: dict[str, list[str]]) -> list[dict]:
    names = by_role.get("id", [])[:1] + [
        name for name in by_role.get("contact", []) if re.search(r"ip", name, re.IGNORECASE)
    ]
    rows: set[int] = set()
    for name in names:
        values = survey.frame[name].dropna().astype(str).str.strip()
        rows |= {int(row) for row in values.index[values.duplicated(keep=False)]}
    if not rows:
        return []
    return [_signal("repeated_ids", "notice", {"rows": len(rows)}, list(rows))]


def overall_level(signals: list[dict], checked: list[str]) -> str:
    strong = {
        "copies" if signal["code"] in {"copied_rows", "near_copies"} else signal["code"]
        for signal in signals
        if signal["strength"] == "strong"
    }
    certain = any(signal["code"] == "ai_phrases" for signal in signals)
    if certain or len(strong) >= 2:
        return "high"
    if strong or len({signal["family"] for signal in signals}) >= 2:
        return "moderate"
    # Without answers to compare, silence is not reassurance.
    if not {"rating_answers", "open_text"} & set(checked):
        return "insufficient"
    return "low"


def analyze(survey: Survey) -> dict[str, object]:
    columns = inspection.describe_columns(survey)
    by_role: dict[str, list[str]] = {}
    for entry in columns:
        by_role.setdefault(str(entry["suggested_role"]), []).append(str(entry["name"]))
    open_text = [
        str(entry["name"]) for entry in columns
        if entry["suggested_role"] == "item" and entry["stored_as"] == "text"
        # Copied comments repeat, so by themselves they can look like a closed question.
        and (
            entry["suggested_question_type"] == "text"
            or OPEN_QUESTION.search(str(entry["name"]))
        )
    ]
    rating = _rating_matrix(survey, columns)
    signals: list[dict] = []
    checked: list[str] = []
    skipped: list[str] = []
    partly: dict[str, int] = {}
    if len(rating.dropna()) >= MINIMUM_ROWS and rating.shape[1] >= 6:
        checked.append("rating_answers")
        signals += _copies(rating, partly) + _structure(rating)
    else:
        skipped.append("rating_answers")
    long_answers = sum(
        int(survey.frame[name].dropna().astype(str).str.len().ge(15).sum()) for name in open_text
    )
    signals += _open_text(survey, open_text, partly)
    (checked if long_answers >= 10 else skipped).append("open_text")
    timing, timing_checked = _timing(survey, by_role, len(by_role.get("item", [])))
    signals += timing
    (checked if timing_checked else skipped).append("timing")
    signals += _identifiers(survey, by_role)
    (checked if by_role.get("id") or by_role.get("contact") else skipped).append("identifiers")
    return {
        "level": overall_level(signals, checked),
        "rows": len(survey.frame),
        "rating_items": rating.shape[1],
        "open_text_items": len(open_text),
        "signals": signals,
        "checked": checked,
        "not_checked": skipped,
        "partly_checked": partly,
    }
