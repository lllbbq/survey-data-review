"""Recognize common answer wordings, to suggest which score each one stands for.

A suggestion is never applied by itself: the researcher confirms the direction and
the number of points first.
"""

from __future__ import annotations

import re
import unicodedata

import pandas as pd

# Each family lists seven positions from low to high; short scales use some of them.
FAMILIES: dict[str, tuple[str, ...]] = {
    "agree_ko": (
        "전혀 그렇지 않다|전혀 아니다|매우 그렇지 않다|전혀 동의하지 않는다|전혀 동의하지 않음|매우 동의하지 않는다|매우 동의하지 않음",
        "그렇지 않다|별로 그렇지 않다|대체로 그렇지 않다|아니다|동의하지 않는다|동의하지 않음",
        "약간 그렇지 않다|조금 그렇지 않다|약간 동의하지 않는다|약간 동의하지 않음",
        "보통이다|보통|중간이다|중간|그저 그렇다",
        "약간 그렇다|조금 그렇다|약간 동의한다|약간 동의함",
        "그렇다|대체로 그렇다|동의한다|동의함",
        "매우 그렇다|매우 동의한다|매우 동의함|전적으로 동의한다",
    ),
    "satisfied_ko": (
        "매우 불만족|매우 불만족한다|매우 불만족스럽다", "불만족|불만족한다|불만족스럽다",
        "약간 불만족|약간 불만족한다", "보통|보통이다", "약간 만족|약간 만족한다",
        "만족|만족한다|만족스럽다", "매우 만족|매우 만족한다|매우 만족스럽다",
    ),
    "important_ko": (
        "전혀 중요하지 않다|전혀 중요하지 않음", "중요하지 않다|중요하지 않음|별로 중요하지 않다", "약간 중요하지 않다",
        "보통이다|보통", "약간 중요하다", "중요하다|중요함", "매우 중요하다|매우 중요함",
    ),
    "often_ko": (
        "전혀 없다|전혀 없음|전혀 하지 않는다|전혀 그런 적 없다", "거의 없다|거의 없음|거의 하지 않는다|드물게", "",
        "가끔|가끔 있다|때때로|가끔 한다", "", "자주|자주 있다|자주 한다", "항상|항상 있다|매우 자주|항상 그렇다",
    ),
    "agree_zh": (
        "非常不同意|完全不同意|極不同意|极不同意|很不同意", "不同意",
        "有點不同意|有点不同意|稍微不同意|略不同意|比較不同意|比较不同意",
        "普通|一般|中立|沒意見|没意见|無意見|无意见|不確定|不确定|尚可",
        "有點同意|有点同意|稍微同意|略同意|比較同意|比较同意", "同意", "非常同意|完全同意|極同意|极同意|很同意",
    ),
    "fits_zh": (
        "非常不符合|完全不符合|很不符合", "不符合|比較不符合|比较不符合", "有點不符合|有点不符合|稍微不符合",
        "普通|一般|不確定|不确定", "有點符合|有点符合|稍微符合", "符合|比較符合|比较符合", "非常符合|完全符合|很符合",
    ),
    "satisfied_zh": (
        "非常不滿意|非常不满意|很不滿意|很不满意", "不滿意|不满意", "有點不滿意|有点不满意|稍微不滿意|稍微不满意",
        "普通|一般|尚可", "有點滿意|有点满意|稍微滿意|稍微满意", "滿意|满意", "非常滿意|非常满意|很滿意|很满意",
    ),
    "often_zh": (
        "從不|从不|從未|从未|從來沒有|从来没有", "很少|極少|极少", "", "有時|有时|偶爾|偶尔", "",
        "經常|经常|常常|時常|时常", "總是|总是|一直",
    ),
    "agree_ja": (
        "全くそう思わない|まったくそう思わない|全く当てはまらない|まったく当てはまらない|全く同意しない", "そう思わない|当てはまらない|同意しない",
        "あまりそう思わない|どちらかといえばそう思わない|やや当てはまらない|あまり当てはまらない",
        "どちらともいえない|どちらでもない|普通", "ややそう思う|まあそう思う|どちらかといえばそう思う|やや当てはまる",
        "そう思う|当てはまる|同意する", "とてもそう思う|非常にそう思う|強くそう思う|とても当てはまる|非常に当てはまる|強く同意する",
    ),
    "satisfied_ja": (
        "非常に不満|とても不満|大変不満", "不満", "やや不満", "どちらともいえない|普通", "やや満足", "満足", "非常に満足|とても満足|大変満足",
    ),
    "often_ja": ("全くない|まったくない", "ほとんどない|めったにない", "", "ときどき|時々|たまに", "", "よくある|しばしば", "いつも"),
    "agree_en": (
        "strongly disagree|completely disagree", "disagree", "somewhat disagree|slightly disagree",
        "neutral|neither agree nor disagree|neither|undecided", "somewhat agree|slightly agree", "agree",
        "strongly agree|completely agree",
    ),
    "satisfied_en": (
        "very dissatisfied|very unsatisfied", "dissatisfied|unsatisfied", "somewhat dissatisfied",
        "neutral|neither satisfied nor dissatisfied", "somewhat satisfied", "satisfied", "very satisfied",
    ),
    "agree_es": (
        "totalmente en desacuerdo|muy en desacuerdo|completamente en desacuerdo", "en desacuerdo",
        "algo en desacuerdo|parcialmente en desacuerdo|ligeramente en desacuerdo",
        "neutral|ni de acuerdo ni en desacuerdo|indiferente", "algo de acuerdo|parcialmente de acuerdo|ligeramente de acuerdo",
        "de acuerdo", "totalmente de acuerdo|muy de acuerdo|completamente de acuerdo",
    ),
    "agree_fr": (
        "pas du tout d'accord|pas du tout d’accord|fortement en désaccord|totalement en désaccord",
        "pas d'accord|pas d’accord|en désaccord", "plutôt pas d'accord|plutôt pas d’accord|plutôt en désaccord",
        "neutre|ni d'accord ni pas d'accord|ni d’accord ni pas d’accord|ni en accord ni en désaccord",
        "plutôt d'accord|plutôt d’accord|plutôt en accord", "d'accord|d’accord|en accord",
        "tout à fait d'accord|tout à fait d’accord|fortement en accord|totalement d'accord|totalement d’accord",
    ),
    "agree_pt": (
        "discordo totalmente|discordo fortemente|discordo completamente", "discordo", "discordo parcialmente|discordo em parte",
        "neutro|não concordo nem discordo|nem concordo nem discordo|indiferente", "concordo parcialmente|concordo em parte",
        "concordo", "concordo totalmente|concordo fortemente|concordo completamente",
    ),
    "agree_de": (
        "stimme überhaupt nicht zu|stimme gar nicht zu|trifft überhaupt nicht zu|trifft gar nicht zu", "stimme nicht zu|trifft nicht zu",
        "stimme eher nicht zu|trifft eher nicht zu", "teils/teils|teils teils|teils, teils|neutral|weder noch|unentschieden",
        "stimme eher zu|trifft eher zu", "stimme zu|trifft zu",
        "stimme voll und ganz zu|stimme völlig zu|stimme voll zu|trifft voll und ganz zu|trifft völlig zu|trifft voll zu",
    ),
    "satisfied_de": (
        "sehr unzufrieden", "unzufrieden", "eher unzufrieden", "neutral|teils/teils|weder noch", "eher zufrieden", "zufrieden",
        "sehr zufrieden",
    ),
    "often_de": ("nie|niemals", "selten", "", "manchmal|gelegentlich", "", "oft|häufig", "immer"),
    "agree_ar": (
        "لا أوافق بشدة|غير موافق بشدة|أعارض بشدة", "لا أوافق|غير موافق|أعارض", "لا أوافق إلى حد ما|غير موافق إلى حد ما",
        "محايد", "أوافق إلى حد ما|موافق إلى حد ما", "أوافق|موافق", "أوافق بشدة|موافق بشدة",
    ),
    "often_en": ("never", "rarely|seldom", "", "sometimes|occasionally", "", "often|frequently", "always"),
}
# Five points use these positions: with "strongly" and plain wording, with "strongly" and
# "somewhat", or with plain and "somewhat". Four points leave out the middle.
WITH_STRONGLY = ((0, 1, 3, 5, 6), (0, 2, 3, 4, 6))
WITHOUT_STRONGLY = (1, 2, 3, 4, 5)
SEVEN_POINTS = tuple(range(7))
MIDDLE = 3


def plain(value: object) -> str:
    text = unicodedata.normalize("NFKC", str(value))
    return re.sub(r"\s+", " ", text).strip(" .。!").casefold()


def _positions(family: str) -> dict[str, int]:
    return {
        plain(word): position
        for position, words in enumerate(FAMILIES[family])
        for word in words.split("|")
        if word
    }


def number_in(value: object) -> int | None:
    """The score written in an answer such as "5점", "⑤ 매우 그렇다", or "Agree (4)"."""
    text = plain(value)
    # Between the number and the wording stands a mark; a second number makes it a range.
    match = re.match(r"(\d{1,2})(?:$|\s*(?:점|分|點|点|points?)$|[\s.):~〜–—\-]+[^\d\s.):~〜–—\-])", text) or re.search(
        r"\D\((\d{1,2})\)$", text
    )
    return int(match[1]) if match and int(match[1]) <= 11 else None


def suggest(answers: dict[str, pd.Series]) -> dict[str, dict[str, object]]:
    """Suggest ``value_codes`` for text items. Items sharing a wording are judged together."""
    distinct = {
        column: {plain(value): str(value).strip() for value in values.dropna().unique()}
        for column, values in answers.items()
    }
    # The number is read from each answer, so no wording has to be shown.
    found: dict[str, dict[str, object]] = {
        column: {"value_codes": "#", "basis": "number_in_answer"} for column, words in distinct.items()
        if 2 <= len(words) <= 11 and all(number_in(word) is not None for word in words)
    }
    for family in FAMILIES:
        known = _positions(family)
        members = {
            column: {known[word] for word in words} for column, words in distinct.items()
            if column not in found and len(words) >= 2 and all(word in known for word in words)
        }
        # Two wordings for one position in one item mean that the item uses another scale.
        members = {column: places for column, places in members.items() if len(places) == len(distinct[column])}
        if not members:
            continue
        layout, alternatives = _layout(set().union(*members.values()))
        score = {place: number for number, place in enumerate(layout, start=1)}
        wording: dict[int, dict[str, None]] = {}
        for column in members:
            for word, original in distinct[column].items():
                wording.setdefault(known[word], {})[original] = None
        codes = "|".join(f"{label}={score[place]}" for place in sorted(wording) for label in wording[place])
        for column, places in members.items():
            others = alternatives or ([5] if len(layout) == 7 and len(_layout(places)[0]) == 5 else [])
            found[column] = {
                "value_codes": codes, "basis": "known_wording", "points": len(layout),
                **({"other_possible_points": others} if others else {}),
            }
    return found


def _layout(places: set[int]) -> tuple[tuple[int, ...], list[int]]:
    """The shortest scale that holds these positions, and what else it could be."""
    # Nobody chose the middle: the scale may lack one, or it went unused.
    without_middle = [] if MIDDLE in places else [4]
    for layout in WITH_STRONGLY:
        if places <= set(layout):
            return layout, without_middle
    if {WITHOUT_STRONGLY[0], WITHOUT_STRONGLY[-1]} <= places <= set(WITHOUT_STRONGLY):
        # Or nobody chose the ends of a seven-point scale.
        return WITHOUT_STRONGLY, [*without_middle, 7]
    return SEVEN_POINTS, []
