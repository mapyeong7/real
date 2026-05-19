from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from .cases import parse_case_number
from .models import AuctionItem, DetectedChange, ItemWithNote, TrackedCase, UserNote


SUMMARY_SOON_DAYS = 7
SUMMARY_RISK_LEVELS = {"높음", "보통", "중간"}


class StateStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tracked_cases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    court_name TEXT NOT NULL,
                    case_number TEXT NOT NULL,
                    case_number_year TEXT NOT NULL,
                    case_number_number TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(court_name, case_number)
                );

                CREATE TABLE IF NOT EXISTS auction_items (
                    item_id TEXT PRIMARY KEY,
                    court_name TEXT NOT NULL,
                    case_number TEXT NOT NULL,
                    item_number TEXT NOT NULL,
                    search_area TEXT,
                    sido_name TEXT,
                    sgg_name TEXT,
                    case_name TEXT,
                    address TEXT,
                    use_type TEXT,
                    appraisal_price INTEGER,
                    minimum_price INTEGER,
                    minimum_price_rate REAL,
                    failed_bid_count INTEGER,
                    sale_date TEXT,
                    sale_kind TEXT,
                    sale_place TEXT,
                    status TEXT,
                    result_desc TEXT,
                    document_risk_level TEXT,
                    risk_keywords TEXT,
                    risk_detail TEXT,
                    claim_amount INTEGER,
                    raw_json TEXT NOT NULL,
                    current_hash TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    last_change_kind TEXT,
                    last_change_fields TEXT,
                    last_change_at TEXT
                );

                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id TEXT NOT NULL,
                    seen_at TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_notes (
                    item_id TEXT PRIMARY KEY,
                    naver_land_url TEXT,
                    memo TEXT,
                    interest_level TEXT,
                    document_analysis_request TEXT,
                    hidden INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id TEXT NOT NULL,
                    change_kind TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    message_hash TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS run_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_cases INTEGER NOT NULL,
                    total_items INTEGER NOT NULL,
                    new_count INTEGER NOT NULL,
                    changed_count INTEGER NOT NULL,
                    excel_path TEXT,
                    error TEXT
                );
                """
            )
            _ensure_column(conn, "auction_items", "search_area", "TEXT")
            _ensure_column(conn, "auction_items", "sido_name", "TEXT")
            _ensure_column(conn, "auction_items", "sgg_name", "TEXT")
            _ensure_column(conn, "auction_items", "minimum_price_rate", "REAL")
            _ensure_column(conn, "auction_items", "failed_bid_count", "INTEGER")
            _ensure_column(conn, "auction_items", "document_risk_level", "TEXT")
            _ensure_column(conn, "auction_items", "risk_keywords", "TEXT")
            _ensure_column(conn, "auction_items", "risk_detail", "TEXT")
            _ensure_column(conn, "user_notes", "document_analysis_request", "TEXT")

    def add_tracked_case(self, court_name: str, case_number: str, *, active: bool = True) -> TrackedCase:
        year, number, normalized_case = parse_case_number(case_number)
        now = _now()
        tracked = TrackedCase(
            court_name=court_name.strip(),
            case_number=normalized_case,
            case_number_year=year,
            case_number_number=number,
            active=active,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tracked_cases (
                    court_name, case_number, case_number_year, case_number_number,
                    active, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(court_name, case_number)
                DO UPDATE SET active = excluded.active, updated_at = excluded.updated_at
                """,
                (
                    tracked.court_name,
                    tracked.case_number,
                    tracked.case_number_year,
                    tracked.case_number_number,
                    1 if tracked.active else 0,
                    now,
                    now,
                ),
            )
        return tracked

    def list_tracked_cases(self, *, active_only: bool = True) -> list[TrackedCase]:
        sql = "SELECT court_name, case_number, case_number_year, case_number_number, active FROM tracked_cases"
        params: tuple[Any, ...] = ()
        if active_only:
            sql += " WHERE active = ?"
            params = (1,)
        sql += " ORDER BY court_name, case_number"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            TrackedCase(
                court_name=row["court_name"],
                case_number=row["case_number"],
                case_number_year=row["case_number_year"],
                case_number_number=row["case_number_number"],
                active=bool(row["active"]),
            )
            for row in rows
        ]

    def upsert_items(self, items: list[AuctionItem], seen_at: datetime) -> list[DetectedChange]:
        seen = seen_at.isoformat(timespec="seconds")
        changes: list[DetectedChange] = []
        with self._connect() as conn:
            for item in items:
                payload_json = _json(item.payload())
                critical = item.critical_payload()
                critical_json = _json(critical)
                item_hash = _hash(critical_json)
                previous = conn.execute(
                    "SELECT current_hash, raw_json FROM auction_items WHERE item_id = ?",
                    (item.item_id,),
                ).fetchone()
                if previous is None:
                    changes.append(DetectedChange(item=item, kind="new"))
                    conn.execute(
                        """
                        INSERT INTO auction_items (
                            item_id, court_name, case_number, item_number, search_area,
                            sido_name, sgg_name, case_name, address, use_type,
                            appraisal_price, minimum_price, minimum_price_rate, failed_bid_count,
                            sale_date, sale_kind, sale_place, status, result_desc,
                            document_risk_level, risk_keywords, risk_detail, claim_amount, raw_json,
                            current_hash, first_seen_at, last_seen_at, last_change_kind,
                            last_change_fields, last_change_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        _item_values(item, payload_json, item_hash, seen, seen, "new", "", seen),
                    )
                else:
                    old_hash = previous["current_hash"]
                    change_kind = ""
                    changed_fields = ""
                    if old_hash != item_hash:
                        old_payload = json.loads(previous["raw_json"])
                        old_critical = {
                            key: old_payload.get(key)
                            for key in critical
                        }
                        fields = [key for key, value in critical.items() if old_critical.get(key) != value]
                        changes.append(DetectedChange(item=item, kind="changed", changed_fields=fields))
                        change_kind = "changed"
                        changed_fields = ", ".join(fields)
                    conn.execute(
                        """
                        UPDATE auction_items
                        SET court_name = ?, case_number = ?, item_number = ?, search_area = ?,
                            sido_name = ?, sgg_name = ?, case_name = ?, address = ?,
                            use_type = ?, appraisal_price = ?, minimum_price = ?,
                            minimum_price_rate = ?, failed_bid_count = ?, sale_date = ?,
                            sale_kind = ?, sale_place = ?, status = ?, result_desc = ?,
                            document_risk_level = CASE WHEN ? != '' THEN ? ELSE document_risk_level END,
                            risk_keywords = CASE WHEN ? != '' THEN ? ELSE risk_keywords END,
                            risk_detail = CASE WHEN ? != '' THEN ? ELSE risk_detail END,
                            claim_amount = ?, raw_json = ?, current_hash = ?,
                            last_seen_at = ?,
                            last_change_kind = CASE WHEN ? != '' THEN ? ELSE last_change_kind END,
                            last_change_fields = CASE WHEN ? != '' THEN ? ELSE last_change_fields END,
                            last_change_at = CASE WHEN ? != '' THEN ? ELSE last_change_at END
                        WHERE item_id = ?
                        """,
                        (
                            item.court_name,
                            item.case_number,
                            item.item_number,
                            item.search_area,
                            item.sido_name,
                            item.sgg_name,
                            item.case_name,
                            item.address,
                            item.use_type,
                            item.appraisal_price,
                            item.minimum_price,
                            item.minimum_price_rate,
                            item.failed_bid_count,
                            item.sale_date,
                            item.sale_kind,
                            item.sale_place,
                            item.status,
                            item.result_desc,
                            item.document_risk_level,
                            item.document_risk_level,
                            ", ".join(item.risk_keywords),
                            ", ".join(item.risk_keywords),
                            item.risk_detail,
                            item.risk_detail,
                            item.claim_amount,
                            payload_json,
                            item_hash,
                            seen,
                            change_kind,
                            change_kind,
                            change_kind,
                            changed_fields,
                            change_kind,
                            seen,
                            item.item_id,
                        ),
                    )
                conn.execute(
                    """
                    INSERT INTO snapshots (item_id, seen_at, payload_hash, payload_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (item.item_id, seen, item_hash, payload_json),
                )
        return changes

    def upsert_user_note(self, note: UserNote) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_notes (
                    item_id, naver_land_url, memo, interest_level,
                    document_analysis_request, hidden, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(item_id)
                DO UPDATE SET naver_land_url = excluded.naver_land_url,
                              memo = excluded.memo,
                              interest_level = excluded.interest_level,
                              document_analysis_request = excluded.document_analysis_request,
                              hidden = excluded.hidden,
                              updated_at = excluded.updated_at
                """,
                (
                    note.item_id,
                    note.naver_land_url,
                    note.memo,
                    note.interest_level,
                    note.document_analysis_request,
                    1 if note.hidden else 0,
                    now,
                ),
            )

    def get_item_with_note(self, item_id: str) -> ItemWithNote | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT i.*, n.naver_land_url, n.memo, n.interest_level,
                       n.document_analysis_request, n.hidden
                FROM auction_items i
                LEFT JOIN user_notes n ON n.item_id = i.item_id
                WHERE i.item_id = ?
                """,
                (item_id,),
            ).fetchone()
        if row is None:
            return None
        return _item_with_note_from_row(row, _note_from_row(row))

    def list_items_with_notes(self, *, include_hidden: bool = False) -> list[ItemWithNote]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT i.*, n.naver_land_url, n.memo, n.interest_level,
                       n.document_analysis_request, n.hidden
                FROM auction_items i
                LEFT JOIN user_notes n ON n.item_id = i.item_id
                ORDER BY i.sale_date, i.court_name, i.case_number, i.item_number
                """
            ).fetchall()
        result: list[ItemWithNote] = []
        for row in rows:
            note = _note_from_row(row)
            if note.hidden and not include_hidden:
                continue
            result.append(_item_with_note_from_row(row, note))
        return result

    def list_latest_changed_items(self, latest_run_started_at: str | None = None) -> list[ItemWithNote]:
        if latest_run_started_at is None:
            latest_run_started_at = self.latest_success_run_started_at()
        if not latest_run_started_at:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT i.*, n.naver_land_url, n.memo, n.interest_level,
                       n.document_analysis_request, n.hidden
                FROM auction_items i
                LEFT JOIN user_notes n ON n.item_id = i.item_id
                WHERE i.last_change_at = ?
                ORDER BY i.last_change_kind DESC, i.sale_date, i.court_name, i.case_number
                """,
                (latest_run_started_at,),
            ).fetchall()
        return [_item_with_note_from_row(row, _note_from_row(row)) for row in rows]

    def list_summary_items(self) -> list[ItemWithNote]:
        items = self.list_items_with_notes(include_hidden=False)
        return [item for item in items if _is_summary_item(item)]

    def latest_success_run_started_at(self) -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT started_at FROM run_logs WHERE status = 'success' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return row["started_at"] if row else ""

    def record_notifications(self, changes: list[DetectedChange], sent_at: datetime) -> None:
        sent = sent_at.isoformat(timespec="seconds")
        with self._connect() as conn:
            for change in changes:
                if not change.should_notify:
                    continue
                message_hash = _hash(_json({"item_id": change.item.item_id, "kind": change.kind}))
                conn.execute(
                    """
                    INSERT INTO notifications (item_id, change_kind, sent_at, message_hash)
                    VALUES (?, ?, ?, ?)
                    """,
                    (change.item.item_id, change.kind, sent, message_hash),
                )

    def record_run_log(
        self,
        *,
        started_at: datetime,
        finished_at: datetime,
        status: str,
        total_cases: int,
        total_items: int,
        new_count: int,
        changed_count: int,
        excel_path: str = "",
        error: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO run_logs (
                    started_at, finished_at, status, total_cases, total_items,
                    new_count, changed_count, excel_path, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    started_at.isoformat(timespec="seconds"),
                    finished_at.isoformat(timespec="seconds"),
                    status,
                    total_cases,
                    total_items,
                    new_count,
                    changed_count,
                    excel_path,
                    error,
                ),
            )

    def list_run_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT started_at, finished_at, status, total_cases, total_items,
                       new_count, changed_count, excel_path, error
                FROM run_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_items(self, item_ids: list[str]) -> int:
        item_ids = sorted({item_id for item_id in item_ids if item_id})
        if not item_ids:
            return 0
        placeholders = ",".join("?" for _ in item_ids)
        with self._connect() as conn:
            conn.execute(f"DELETE FROM snapshots WHERE item_id IN ({placeholders})", item_ids)
            conn.execute(f"DELETE FROM notifications WHERE item_id IN ({placeholders})", item_ids)
            conn.execute(f"DELETE FROM user_notes WHERE item_id IN ({placeholders})", item_ids)
            result = conn.execute(f"DELETE FROM auction_items WHERE item_id IN ({placeholders})", item_ids)
        return result.rowcount

    def backup_database(self, backup_dir: Path) -> Path:
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = backup_dir / f"{self.db_path.stem}_{timestamp}.sqlite3"
        source = sqlite3.connect(self.db_path)
        target = sqlite3.connect(backup_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        return backup_path

    def delete_old_snapshots(self, keep_days: int, *, dry_run: bool = True) -> int:
        cutoff = (datetime.now() - timedelta(days=keep_days)).isoformat(timespec="seconds")
        with self._connect() as conn:
            if dry_run:
                row = conn.execute("SELECT COUNT(*) FROM snapshots WHERE seen_at < ?", (cutoff,)).fetchone()
                return int(row[0])
            result = conn.execute("DELETE FROM snapshots WHERE seen_at < ?", (cutoff,))
        return result.rowcount

    def clear_document_analysis(self) -> int:
        with self._connect() as conn:
            result = conn.execute(
                """
                UPDATE auction_items
                SET document_risk_level = '', risk_keywords = '', risk_detail = ''
                WHERE COALESCE(document_risk_level, '') != ''
                   OR COALESCE(risk_keywords, '') != ''
                   OR COALESCE(risk_detail, '') != ''
                """
            )
        return result.rowcount

    def save_document_analysis(
        self,
        item_id: str,
        *,
        risk_level: str,
        risk_keywords: list[str],
        risk_detail: str,
        request_status: str = "완료",
    ) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE auction_items
                SET document_risk_level = ?, risk_keywords = ?, risk_detail = ?
                WHERE item_id = ?
                """,
                (risk_level, ", ".join(risk_keywords), risk_detail, item_id),
            )
            conn.execute(
                """
                INSERT INTO user_notes (item_id, document_analysis_request, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(item_id)
                DO UPDATE SET document_analysis_request = excluded.document_analysis_request,
                              updated_at = excluded.updated_at
                """,
                (item_id, request_status, now),
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _item_values(
    item: AuctionItem,
    raw_json: str,
    item_hash: str,
    first_seen_at: str,
    last_seen_at: str,
    last_change_kind: str,
    last_change_fields: str,
    last_change_at: str,
) -> tuple[Any, ...]:
    return (
        item.item_id,
        item.court_name,
        item.case_number,
        item.item_number,
        item.search_area,
        item.sido_name,
        item.sgg_name,
        item.case_name,
        item.address,
        item.use_type,
        item.appraisal_price,
        item.minimum_price,
        item.minimum_price_rate,
        item.failed_bid_count,
        item.sale_date,
        item.sale_kind,
        item.sale_place,
        item.status,
        item.result_desc,
        item.document_risk_level,
        ", ".join(item.risk_keywords),
        item.risk_detail,
        item.claim_amount,
        raw_json,
        item_hash,
        first_seen_at,
        last_seen_at,
        last_change_kind,
        last_change_fields,
        last_change_at,
    )


def _item_with_note_from_row(row: sqlite3.Row, note: UserNote) -> ItemWithNote:
    raw_payload = json.loads(row["raw_json"])
    risk_keywords = _split_keywords(_optional_row(row, "risk_keywords"))
    appraisal_price = row["appraisal_price"]
    minimum_price = row["minimum_price"]
    minimum_price_rate = _optional_float(row, "minimum_price_rate")
    failed_bid_count = _optional_int(row, "failed_bid_count")
    return ItemWithNote(
        item=AuctionItem(
            item_id=row["item_id"],
            court_name=row["court_name"],
            case_number=row["case_number"],
            item_number=row["item_number"],
            search_area=_optional_row(row, "search_area"),
            sido_name=_optional_row(row, "sido_name"),
            sgg_name=_optional_row(row, "sgg_name"),
            case_name=row["case_name"] or "",
            address=row["address"] or "",
            use_type=row["use_type"] or "",
            appraisal_price=appraisal_price,
            minimum_price=minimum_price,
            minimum_price_rate=minimum_price_rate if minimum_price_rate is not None else _price_rate(minimum_price, appraisal_price),
            failed_bid_count=failed_bid_count if failed_bid_count is not None else _failed_bid_count(row["result_desc"] or "", raw_payload),
            sale_date=row["sale_date"] or "",
            sale_kind=row["sale_kind"] or "",
            sale_place=row["sale_place"] or "",
            status=row["status"] or "",
            result_desc=row["result_desc"] or "",
            document_risk_level=_optional_row(row, "document_risk_level"),
            risk_keywords=risk_keywords,
            risk_detail=_optional_row(row, "risk_detail"),
            claim_amount=row["claim_amount"],
            raw=raw_payload,
        ),
        note=note,
        first_seen_at=row["first_seen_at"] or "",
        last_seen_at=row["last_seen_at"] or "",
        last_change_kind=row["last_change_kind"] or "",
        last_change_fields=row["last_change_fields"] or "",
        last_change_at=row["last_change_at"] or "",
    )


def _note_from_row(row: sqlite3.Row) -> UserNote:
    return UserNote(
        item_id=row["item_id"],
        naver_land_url=row["naver_land_url"] or "",
        memo=row["memo"] or "",
        interest_level=row["interest_level"] or "",
        document_analysis_request=_optional_row(row, "document_analysis_request"),
        hidden=bool(row["hidden"] or 0),
    )


def _is_summary_item(row: ItemWithNote) -> bool:
    return bool(
        row.note.interest_level.strip()
        or row.note.document_analysis_request.strip()
        or row.item.document_risk_level.strip() in SUMMARY_RISK_LEVELS
        or _is_sale_date_within_days(row.item.sale_date, SUMMARY_SOON_DAYS)
    )


def _is_sale_date_within_days(value: str, days: int) -> bool:
    sale_date = _parse_sale_date(value)
    if sale_date is None:
        return False
    delta = (sale_date - date.today()).days
    return 0 <= delta <= days


def _parse_sale_date(value: str) -> date | None:
    text = value.strip()
    for fmt, length in (("%Y-%m-%d", 10), ("%Y%m%d", 8)):
        try:
            return datetime.strptime(text[:length], fmt).date()
        except ValueError:
            continue
    return None


def _ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, column_type: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})")}
    if column_name not in columns:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")


def _optional_row(row: sqlite3.Row, key: str) -> str:
    if key not in row.keys():
        return ""
    return row[key] or ""


def _optional_int(row: sqlite3.Row, key: str) -> int | None:
    if key not in row.keys() or row[key] is None:
        return None
    return int(row[key])


def _optional_float(row: sqlite3.Row, key: str) -> float | None:
    if key not in row.keys() or row[key] is None:
        return None
    return float(row[key])


def _split_keywords(value: str) -> list[str]:
    return [keyword.strip() for keyword in value.split(",") if keyword.strip()]


def _price_rate(minimum_price: int | None, appraisal_price: int | None) -> float | None:
    if minimum_price is None or appraisal_price in (None, 0):
        return None
    return round((minimum_price / appraisal_price) * 100, 1)


def _failed_bid_count(result_desc: str, raw_payload: dict[str, Any]) -> int | None:
    match = re.search(r"유찰\s*(\d+)회", result_desc)
    if match:
        return int(match.group(1))
    raw = raw_payload.get("raw", raw_payload)
    value = raw.get("yuchalCnt") if isinstance(raw, dict) else None
    if value in (None, ""):
        return None
    try:
        return int(str(value))
    except ValueError:
        return None


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
