from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


RISK_KEYWORDS = [
    "선순위",
    "가등기",
    "가처분",
    "가압류",
    "압류",
    "유치권",
    "법정지상권",
    "대항력",
    "임차권",
    "전세권",
    "별도등기",
    "토지별도등기",
    "지분",
    "공유자",
    "인수",
    "미상",
    "제시외",
    "매각제외",
    "특별매각조건",
    "농지취득자격증명",
    "재매각",
    "대금미납",
    "분묘기지권",
]

HIGH_IMPACT_KEYWORDS = {
    "선순위",
    "가등기",
    "가처분",
    "유치권",
    "법정지상권",
    "대항력",
    "임차권",
    "전세권",
    "별도등기",
    "토지별도등기",
    "인수",
}


@dataclass(frozen=True)
class DocumentRisk:
    level: str
    keywords: list[str]
    detail: str


def analyze_document_risk(value: Any) -> DocumentRisk:
    text = _flatten_text(value)
    keywords = [keyword for keyword in RISK_KEYWORDS if keyword in text]
    level = _risk_level(keywords)
    if keywords:
        detail = f"위험 키워드 {len(keywords)}개 발견: {', '.join(keywords)}"
    else:
        detail = "위험 키워드 없음"
    return DocumentRisk(level=level, keywords=keywords, detail=detail)


def _risk_level(keywords: list[str]) -> str:
    if len(keywords) >= 5 or any(keyword in HIGH_IMPACT_KEYWORDS for keyword in keywords):
        return "높음"
    if len(keywords) >= 2:
        return "보통"
    if len(keywords) == 1:
        return "낮음"
    return "낮음"


def _flatten_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value)
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except TypeError:
        return str(value)
