from __future__ import annotations

from datetime import datetime

from .config import FilterConfig
from .models import AuctionItem


def matches_filters(item: AuctionItem, filters: FilterConfig) -> bool:
    return (
        _matches_regions(item, filters.regions)
        and _matches_price(item, filters)
        and _matches_property_type(item, filters.property_types)
        and _matches_status(item, filters.statuses)
        and _matches_bid_date(item, filters)
    )


def _matches_regions(item: AuctionItem, regions: list[str]) -> bool:
    if not regions:
        return True
    haystack = f"{item.address} {item.court_name}".lower()
    return any(region.lower() in haystack for region in regions)


def _matches_price(item: AuctionItem, filters: FilterConfig) -> bool:
    if filters.price.min is None and filters.price.max is None:
        return True
    if item.minimum_price is None:
        return False
    if filters.price.min is not None and item.minimum_price < filters.price.min:
        return False
    if filters.price.max is not None and item.minimum_price > filters.price.max:
        return False
    return True


def _matches_property_type(item: AuctionItem, property_types: list[str]) -> bool:
    if not property_types:
        return True
    haystack = f"{item.use_type} {item.case_name}".lower()
    return any(value.lower() in haystack for value in property_types)


def _matches_status(item: AuctionItem, statuses: list[str]) -> bool:
    if not statuses:
        return True
    haystack = f"{item.status} {item.result_desc}".lower()
    return any(value.lower() in haystack for value in statuses)


def _matches_bid_date(item: AuctionItem, filters: FilterConfig) -> bool:
    start = _parse_yyyymmdd(filters.bid_date.start)
    end = _parse_yyyymmdd(filters.bid_date.end)
    if start is None and end is None:
        return True
    sale_date = _parse_item_date(item.sale_date)
    if sale_date is None:
        return False
    if start is not None and sale_date < start:
        return False
    if end is not None and sale_date > end:
        return False
    return True


def _parse_yyyymmdd(value: str) -> datetime | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y%m%d")


def _parse_item_date(value: str) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    for fmt, length in (("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10), ("%Y%m%d", 8)):
        try:
            return datetime.strptime(text[:length], fmt)
        except ValueError:
            continue
    return None
