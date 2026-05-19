from __future__ import annotations

from datetime import date, datetime

from .models import AuctionItem


def format_alert_item(item: AuctionItem) -> str:
    lines = [
        f"법원: {item.court_name or '-'}",
        f"사건번호: {item.case_number or '-'}",
        f"주소: {item.address or '-'}",
        f"감정가: {format_korean_money(item.appraisal_price)}",
        f"최저가: {format_korean_money(item.minimum_price)}",
        f"최저가율: {format_price_rate(item.minimum_price_rate)}",
        f"유찰횟수: {format_failed_bid_count(item.failed_bid_count)}",
        f"매각기일: {format_sale_date_with_dday(item.sale_date)}",
    ]
    if item.document_risk_level or item.risk_detail or item.risk_keywords:
        detail = item.risk_detail or ", ".join(item.risk_keywords)
        lines.extend(
            [
                "",
                f"[문서 분석] 위험도: {item.document_risk_level or '-'}",
                f"상세: {detail or '-'}",
            ]
        )
    return "\n".join(lines).strip()


def format_korean_money(value: int | None) -> str:
    if value is None:
        return "가격 미상"
    if value == 0:
        return "0원"
    sign = "-" if value < 0 else ""
    value = abs(value)
    eok = value // 100_000_000
    man = (value % 100_000_000) // 10_000
    if eok and man:
        return f"{sign}{eok}억 {man:,}만원"
    if eok:
        return f"{sign}{eok}억원"
    if man:
        return f"{sign}{man:,}만원"
    return f"{sign}{value:,}원"


def format_price_rate(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.1f}%"


def format_failed_bid_count(value: int | None) -> str:
    if value is None:
        return "-"
    return f"{value}회"


def format_sale_date_with_dday(value: str, *, today: date | None = None) -> str:
    if not value:
        return "-"
    sale_date = _parse_sale_date(value)
    if sale_date is None:
        return value
    today = today or date.today()
    delta = (sale_date - today).days
    if delta > 0:
        suffix = f"{delta}일 후"
    elif delta == 0:
        suffix = "오늘"
    else:
        suffix = f"{abs(delta)}일 지남"
    return f"{sale_date.isoformat()} ({suffix})"


def _parse_sale_date(value: str) -> date | None:
    text = value.strip()
    for fmt, length in (("%Y-%m-%d", 10), ("%Y%m%d", 8)):
        try:
            return datetime.strptime(text[:length], fmt).date()
        except ValueError:
            continue
    return None
