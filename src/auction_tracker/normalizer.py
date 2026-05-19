from __future__ import annotations

import re
from typing import Any

from .config import SearchArea
from .models import AuctionItem


def normalize_courtauction_rows(rows: list[dict[str, Any]], area: SearchArea | None = None) -> list[AuctionItem]:
    return [normalize_courtauction_row(row, area=area) for row in rows]


def normalize_courtauction_row(row: dict[str, Any], area: SearchArea | None = None) -> AuctionItem:
    court_code = _clean(row.get("boCd"))
    case_number_raw = _clean(row.get("srnSaNo"))
    case_number = case_number_raw or _clean(row.get("saNo"))
    item_number = _clean(row.get("maemulSer")) or "1"
    object_number = _clean(row.get("mokmulSer"))
    item_id = f"courtauction:{court_code}:{_clean(row.get('saNo'))}:{item_number}:{object_number}"

    sale_date = _date(row.get("maeGiil"))
    sale_time = _time(row.get("maeHh1"))
    if sale_date and sale_time:
        sale_date = f"{sale_date} {sale_time}"

    yuchal_count = _clean(row.get("yuchalCnt"))
    result_parts = []
    if yuchal_count:
        result_parts.append(f"\uc720\ucc30 {yuchal_count}\ud68c")
    if _clean(row.get("mulBigo")):
        result_parts.append(_clean(row.get("mulBigo")))
    appraisal_price = _parse_int(row.get("gamevalAmt"))
    minimum_price = _parse_int(row.get("minmaePrice") or row.get("notifyMinmaePrice1"))

    return AuctionItem(
        item_id=item_id,
        court_name=_clean(row.get("jiwonNm")),
        case_number=case_number,
        item_number=item_number,
        search_area=area.name if area else "",
        sido_name=area.sido_name if area else _clean(row.get("hjguSido")),
        sgg_name=area.sgg_name if area else _clean(row.get("hjguSigu")),
        case_name="",
        address=_clean(row.get("printSt")) or _compose_address(row),
        use_type=_clean(row.get("dspslUsgNm")),
        appraisal_price=appraisal_price,
        minimum_price=minimum_price,
        minimum_price_rate=_price_rate(minimum_price, appraisal_price),
        failed_bid_count=_parse_int(row.get("yuchalCnt")),
        sale_date=sale_date,
        sale_kind="\ub9e4\uac01\uae30\uc77c",
        sale_place=_clean(row.get("maePlace")),
        status=_clean(row.get("jinstatNm")) or _clean(row.get("mulStatNm")) or _clean(row.get("mulJinYn")),
        result_desc=" / ".join(result_parts),
        raw=row,
    )


def _compose_address(row: dict[str, Any]) -> str:
    return " ".join(
        part
        for part in (
            _clean(row.get("hjguSido")),
            _clean(row.get("hjguSigu")),
            _clean(row.get("hjguDong")),
            _clean(row.get("daepyoLotno")),
        )
        if part
    )


def _clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("<br/>", " ").replace("<br>", " ")
    return re.sub(r"\s+", " ", text).strip()


def _parse_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    digits = re.sub(r"[^\d-]", "", str(value))
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def _price_rate(minimum_price: int | None, appraisal_price: int | None) -> float | None:
    if minimum_price is None or appraisal_price in (None, 0):
        return None
    return round((minimum_price / appraisal_price) * 100, 1)


def _date(value: Any) -> str:
    text = re.sub(r"[^\d]", "", str(value or ""))
    if len(text) >= 8:
        return f"{text[0:4]}-{text[4:6]}-{text[6:8]}"
    return _clean(value)


def _time(value: Any) -> str:
    text = re.sub(r"[^\d]", "", str(value or ""))
    if len(text) >= 4:
        return f"{text[0:2]}:{text[2:4]}"
    return ""
