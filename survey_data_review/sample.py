"""Fictional answers for trying the tool. They contain what real exports contain."""

from __future__ import annotations

import csv
import io
import random

WORDS = {
    "zh": {
        "columns": ["編號", "提交時間", "性別", "年齡", "滿意1", "滿意2", "滿意3", "滿意4_反向", "信任1", "信任2", "信任3", "信任4", "得知管道", "意見"],
        "gender": ["女", "男"], "agree": ["非常不同意", "不同意", "普通", "同意", "非常同意"],
        "channels": ["朋友推薦", "網路搜尋", "廣告", "社群媒體"],
        "comments": [
            "結帳速度可以再快一點", "店員說明得很清楚", "週末人太多了", "希望延長營業時間", "停車不方便", "餐點溫度剛好",
            "價格比附近高", "座位有點擠", "整體很滿意，會再來",
        ],
    },
    "en": {
        "columns": ["ID", "Submitted at", "Gender", "Age", "Satisfaction 1", "Satisfaction 2", "Satisfaction 3", "Satisfaction 4 (reverse)", "Trust 1", "Trust 2", "Trust 3", "Trust 4", "Heard about us", "Comment"],
        "gender": ["Female", "Male"], "agree": ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"],
        "channels": ["Friend", "Web search", "Advertisement", "Social media"],
        "comments": [
            "Checkout could be faster", "The staff explained everything clearly", "Too crowded at weekends", "Please open longer",
            "Parking is difficult", "The food was just warm enough", "Dearer than the places nearby", "Seats are a bit cramped",
            "Very satisfied, I will come back",
        ],
    },
    "ko": {
        "columns": ["번호", "제출 시간", "성별", "나이", "만족1", "만족2", "만족3", "만족4_역", "신뢰1", "신뢰2", "신뢰3", "신뢰4", "알게 된 경로", "의견"],
        "gender": ["여성", "남성"], "agree": ["전혀 그렇지 않다", "그렇지 않다", "보통이다", "그렇다", "매우 그렇다"],
        "channels": ["지인 추천", "인터넷 검색", "광고", "SNS"],
        "comments": [
            "계산이 조금 더 빨랐으면 좋겠습니다", "직원이 자세히 설명해 주었습니다", "주말에는 너무 붐빕니다", "영업시간을 늘려 주세요",
            "주차가 불편합니다", "음식 온도가 적당했습니다", "주변보다 가격이 높습니다", "자리가 조금 좁습니다", "만족해서 다시 오겠습니다",
        ],
    },
    "ja": {
        "columns": ["番号", "送信日時", "性別", "年齢", "満足1", "満足2", "満足3", "満足4_逆転", "信頼1", "信頼2", "信頼3", "信頼4", "知ったきっかけ", "意見"],
        "gender": ["女性", "男性"], "agree": ["全くそう思わない", "あまりそう思わない", "どちらともいえない", "ややそう思う", "とてもそう思う"],
        "channels": ["知人の紹介", "ネット検索", "広告", "SNS"],
        "comments": [
            "会計がもう少し早いと助かります", "店員の説明が分かりやすかったです", "週末は混みすぎています", "営業時間を延ばしてほしいです",
            "駐車場が不便です", "料理の温度がちょうどよかったです", "近くの店より高いです", "席が少し狭いです", "とても満足したのでまた来ます",
        ],
    },
}


def sample_csv(lang: str = "zh", rows: int = 120) -> bytes:
    """Rating items with 99 for no answer, wording to score, multi-select, and careless rows."""
    words = WORDS.get(lang.split("-")[0], WORDS["en"])
    chance = random.Random(20261223)

    def rate(level: float) -> int:
        return min(5, max(1, round(3.2 + level + chance.gauss(0, 0.8))))

    table = [words["columns"]]
    for number in range(1, rows + 1):
        mood = chance.gauss(0, 0.9)
        rated: list[object] = [99 if chance.random() < 0.04 else rate(mood) for _ in range(3)]
        rated.append(rate(-mood))
        trust = [rate(mood * 0.8) for _ in range(4)]
        if 61 <= number <= 68:
            rated, trust = [4] * 4, [4] * 4
        worded: list[str] = [words["agree"][score - 1] for score in trust]
        if number in {15, 90}:
            rated, worded = [""] * 4, [""] * 4
        chosen = [name for name in words["channels"] if chance.random() < 0.4]
        table.append(
            [
                f"R{number:03d}", f"2026-12-{1 + number // 9:02d} {9 + number % 9:02d}:{chance.randrange(60):02d}",
                chance.choice(words["gender"]), chance.randrange(19, 66), *rated, *worded, ";".join(chosen),
                words["comments"][number // 13 - 1] if number % 13 == 0 else "",
            ]
        )
    output = io.StringIO()
    csv.writer(output, lineterminator="\n").writerows(table)
    return output.getvalue().encode("utf-8-sig")
