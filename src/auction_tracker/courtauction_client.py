from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import Any
from urllib.parse import urljoin

import requests

from .config import CourtAuctionConfig, SearchArea
from .models import AuctionItem


class CourtAuctionError(RuntimeError):
    pass


@dataclass(frozen=True)
class CourtAuctionSearchResult:
    area: SearchArea
    total_items: int
    total_cases: int
    rows: list[dict[str, Any]]


class CourtAuctionClient:
    def __init__(self, config: CourtAuctionConfig, *, session: requests.Session | None = None) -> None:
        self.config = config
        self.session = session or requests.Session()

    def search_area(self, area: SearchArea) -> CourtAuctionSearchResult:
        rows: list[dict[str, Any]] = []
        total_items = 0
        total_cases = 0
        page_no = 1
        total_pages = 1
        self._bootstrap_session()

        while page_no <= total_pages:
            payload = self._post_search(area, page_no, total_yn="Y" if page_no == 1 else "N")
            data = payload.get("data")
            if not isinstance(data, dict):
                raise CourtAuctionError("Court auction response did not include data.")
            page_info = data.get("dma_pageInfo") or {}
            page_rows = data.get("dlt_srchResult") or []
            if not isinstance(page_rows, list):
                raise CourtAuctionError("Court auction search result was not a list.")
            rows.extend(row for row in page_rows if isinstance(row, dict))

            if page_no == 1:
                total_items = _parse_int(page_info.get("totalCnt")) or len(page_rows)
                total_cases = _parse_int(page_info.get("groupTotalCount")) or 0
                total_pages = max(1, ceil(total_items / self.config.page_size))
            page_no += 1

        return CourtAuctionSearchResult(
            area=area,
            total_items=total_items,
            total_cases=total_cases,
            rows=rows,
        )

    def fetch_item_detail(self, item: AuctionItem) -> dict[str, Any]:
        raw = _original_raw(item)
        court_code = str(raw.get("boCd") or "").strip()
        case_number = str(raw.get("srnSaNo") or item.case_number).strip()
        item_number = str(raw.get("maemulSer") or item.item_number).strip()
        if not court_code or not case_number or not item_number:
            raise CourtAuctionError(f"Item is missing detail lookup keys: {item.item_id}")

        self._bootstrap_session()
        response = self.session.post(
            urljoin(f"{self.config.base_url}/", "pgj/pgj15B/selectAuctnCsSrchRslt.on"),
            headers=self._headers("PGJ15BM01"),
            json={
                "dma_srchGdsDtlSrch": {
                    "csNo": case_number,
                    "cortOfcCd": court_code,
                    "dspslGdsSeq": item_number,
                    "pgmId": "PGJ15BM01",
                    "srchInfo": {
                        "sideDvsCd": "2",
                        "menuNm": "경매물건",
                    },
                }
            },
            timeout=self.config.timeout_seconds,
        )
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise CourtAuctionError(f"Court auction detail request failed: {exc}") from exc
        payload = response.json()
        if payload.get("status") != 200:
            raise CourtAuctionError(f"Court auction detail API error: {payload}")
        data = payload.get("data") or {}
        result = data.get("dma_result")
        if not isinstance(result, dict):
            raise CourtAuctionError("Court auction detail response did not include dma_result.")
        return result

    def _bootstrap_session(self) -> None:
        try:
            self.session.get(
                urljoin(f"{self.config.base_url}/", self.config.index_path.lstrip("/")),
                headers={"User-Agent": self.config.user_agent},
                timeout=self.config.timeout_seconds,
            )
        except requests.RequestException:
            # The index page sometimes returns a transient 500 while the JSON API remains available.
            return

    def _post_search(self, area: SearchArea, page_no: int, *, total_yn: str) -> dict[str, Any]:
        response = self.session.post(
            urljoin(f"{self.config.base_url}/", self.config.search_endpoint.lstrip("/")),
            headers=self._headers("PGJ151M01"),
            json=self._search_body(area, page_no, total_yn),
            timeout=self.config.timeout_seconds,
        )
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise CourtAuctionError(f"Court auction API request failed: {exc}") from exc
        payload = response.json()
        if payload.get("status") != 200:
            raise CourtAuctionError(f"Court auction API error: {payload}")
        return payload

    def _headers(self, pgm_id: str) -> dict[str, str]:
        return {
            "User-Agent": self.config.user_agent,
            "Accept": "application/json",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": self.config.base_url,
            "Referer": urljoin(f"{self.config.base_url}/", self.config.index_path.lstrip("/")),
            "SC-Userid": "system",
            "SC-Pgmid": pgm_id,
        }

    def _search_body(self, area: SearchArea, page_no: int, total_yn: str) -> dict[str, Any]:
        return {
            "dma_pageInfo": {
                "pageNo": str(page_no),
                "pageSize": str(self.config.page_size),
                "totalYn": total_yn,
            },
            "dma_srchGdsDtlSrchInfo": {
                "cortAuctnSrchCondCd": "0004601",
                "mvprpRletDvsCd": "00031R",
                "cortStDvs": "2",
                "rprsAdongSdCd": area.sido_code,
                "rprsAdongSggCd": area.sgg_code,
                "rprsAdongEmdCd": area.emd_code,
                "rdnmSdCd": "",
                "rdnmSggCd": "",
                "rdnmNo": "",
                "cortOfcCd": "",
                "pgmId": "PGJ151M01",
            },
        }


def _parse_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(str(value).replace(",", ""))
    except ValueError:
        return None


def _original_raw(item: AuctionItem) -> dict[str, Any]:
    raw = item.raw.get("raw", item.raw)
    return raw if isinstance(raw, dict) else {}
