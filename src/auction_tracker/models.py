from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TrackedCase:
    court_name: str
    case_number: str
    case_number_year: str
    case_number_number: str
    active: bool = True


@dataclass(frozen=True)
class AuctionItem:
    item_id: str
    court_name: str
    case_number: str
    item_number: str
    search_area: str = ""
    sido_name: str = ""
    sgg_name: str = ""
    case_name: str = ""
    address: str = ""
    use_type: str = ""
    appraisal_price: int | None = None
    minimum_price: int | None = None
    minimum_price_rate: float | None = None
    failed_bid_count: int | None = None
    sale_date: str = ""
    sale_kind: str = ""
    sale_place: str = ""
    status: str = ""
    result_desc: str = ""
    document_risk_level: str = ""
    risk_keywords: list[str] = field(default_factory=list)
    risk_detail: str = ""
    claim_amount: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def critical_payload(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "use_type": self.use_type,
            "appraisal_price": self.appraisal_price,
            "minimum_price": self.minimum_price,
            "minimum_price_rate": self.minimum_price_rate,
            "failed_bid_count": self.failed_bid_count,
            "sale_date": self.sale_date,
            "sale_kind": self.sale_kind,
            "sale_place": self.sale_place,
            "status": self.status,
            "result_desc": self.result_desc,
        }

    def payload(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "court_name": self.court_name,
            "case_number": self.case_number,
            "item_number": self.item_number,
            "search_area": self.search_area,
            "sido_name": self.sido_name,
            "sgg_name": self.sgg_name,
            "case_name": self.case_name,
            "address": self.address,
            "use_type": self.use_type,
            "appraisal_price": self.appraisal_price,
            "minimum_price": self.minimum_price,
            "sale_date": self.sale_date,
            "sale_kind": self.sale_kind,
            "sale_place": self.sale_place,
            "status": self.status,
            "result_desc": self.result_desc,
            "document_risk_level": self.document_risk_level,
            "risk_keywords": self.risk_keywords,
            "risk_detail": self.risk_detail,
            "claim_amount": self.claim_amount,
            "raw": self.raw,
        }


@dataclass(frozen=True)
class UserNote:
    item_id: str
    naver_land_url: str = ""
    memo: str = ""
    interest_level: str = ""
    document_analysis_request: str = ""
    hidden: bool = False


@dataclass(frozen=True)
class ItemWithNote:
    item: AuctionItem
    note: UserNote
    first_seen_at: str = ""
    last_seen_at: str = ""
    last_change_kind: str = ""
    last_change_fields: str = ""
    last_change_at: str = ""


@dataclass(frozen=True)
class DetectedChange:
    item: AuctionItem
    kind: str
    changed_fields: list[str] = field(default_factory=list)

    @property
    def should_notify(self) -> bool:
        return self.kind in {"new", "changed"}


@dataclass(frozen=True)
class ExcelExportResult:
    latest_path: str
    archive_path: str


@dataclass(frozen=True)
class RunResult:
    total_cases: int
    total_items: int
    new_count: int
    changed_count: int
    telegram_sent: bool
    email_sent: bool = False
    excel_path: str = ""
