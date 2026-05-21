from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import requests

from .config import TelegramConfig
from .models import DetectedChange, ItemWithNote, UserNote
from .presentation import format_alert_item


class TelegramError(RuntimeError):
    pass


class TelegramNotifier:
    def __init__(self, config: TelegramConfig, *, session: requests.Session | None = None) -> None:
        self.config = config
        self.session = session or requests.Session()

    def send_changes(
        self,
        changes: list[DetectedChange],
        excel_path: str = "",
        *,
        item_notes: dict[str, UserNote] | None = None,
    ) -> bool:
        notify_changes = [change for change in changes if change.should_notify]
        if not self.config.enabled or not notify_changes:
            return False
        for chunk in _split_message(format_changes_message(notify_changes, self.config.max_detail_items, item_notes=item_notes)):
            self._post("sendMessage", {"chat_id": self.config.chat_id, "text": chunk})
        if self.config.attach_excel_on_changes and excel_path:
            self._send_document(Path(excel_path))
        return True

    def send_document_analysis(self, rows: list[ItemWithNote], excel_path: str = "") -> bool:
        if not self.config.enabled or not rows:
            return False
        for chunk in _split_message(format_document_analysis_message(rows, self.config.max_detail_items)):
            self._post("sendMessage", {"chat_id": self.config.chat_id, "text": chunk})
        if self.config.attach_excel_on_changes and excel_path:
            self._send_document(Path(excel_path))
        return True

    def send_failure(self, title: str, error: str, *, details: list[str] | None = None) -> bool:
        if not self.config.enabled:
            return False
        for chunk in _split_message(format_failure_message(title, error, details or [])):
            self._post("sendMessage", {"chat_id": self.config.chat_id, "text": chunk})
        return True

    def _post(self, method: str, data: dict[str, str]) -> None:
        url = f"https://api.telegram.org/bot{self.config.bot_token}/{method}"
        try:
            response = self.session.post(url, json=data, timeout=20)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise TelegramError(f"Telegram API request failed: {_sanitize_error(exc, self.config.bot_token)}") from exc
        payload = response.json()
        if not payload.get("ok", False):
            raise TelegramError(f"Telegram API error: {payload}")

    def _send_document(self, path: Path) -> None:
        url = f"https://api.telegram.org/bot{self.config.bot_token}/sendDocument"
        try:
            with path.open("rb") as file:
                response = self.session.post(
                    url,
                    data={"chat_id": self.config.chat_id},
                    files={"document": (path.name, file)},
                    timeout=60,
                )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise TelegramError(f"Telegram document upload failed: {_sanitize_error(exc, self.config.bot_token)}") from exc
        payload = response.json()
        if not payload.get("ok", False):
            raise TelegramError(f"Telegram document upload error: {payload}")


def format_changes_message(
    changes: list[DetectedChange],
    max_detail_items: int,
    *,
    item_notes: dict[str, UserNote] | None = None,
    today: date | None = None,
) -> str:
    new_count = sum(1 for change in changes if change.kind == "new")
    changed_count = sum(1 for change in changes if change.kind == "changed")
    high_risk_count = sum(1 for change in changes if change.item.document_risk_level == "높음")
    priority_changes = _prioritize_changes(changes, item_notes or {}, today=today)
    lines = [
        "[\ubc95\uc6d0\uacbd\ub9e4 \uc54c\ub9bc]",
        f"\uc2e0\uaddc {new_count}\uac74, \uc911\uc694 \ubcc0\uacbd {changed_count}\uac74",
    ]
    if high_risk_count:
        lines.append(f"문서위험도 높음 {high_risk_count}건")
    area_counts = _area_counts(changes)
    if area_counts:
        lines.append("")
        lines.extend(f"{area} {count}\uac74" for area, count in area_counts)
    lines.append("")
    shown = priority_changes[:max_detail_items]
    for idx, change in enumerate(shown, start=1):
        item = change.item
        fields = f" / \ubcc0\uacbd: {', '.join(change.changed_fields)}" if change.changed_fields else ""
        label = "\uc2e0\uaddc" if change.kind == "new" else "\ubcc0\uacbd"
        risk = f" / 위험도 {item.document_risk_level}" if item.document_risk_level else ""
        points = _priority_labels(change, item_notes or {}, today=today)
        point_text = f" / 포인트: {', '.join(points)}" if points else ""
        lines.extend(
            [
                f"{idx}. [{label}] {item.search_area or '-'}{fields}{risk}{point_text}",
                format_alert_item(item),
                "",
            ]
        )
    remaining = len(changes) - len(shown)
    if remaining > 0:
        lines.append(f"\uc678 {remaining}\uac74\uc740 \ucca8\ubd80 \uc5d1\uc140\uc5d0\uc11c \ud655\uc778\ud558\uc138\uc694.")
    return "\n".join(lines).strip()


def format_document_analysis_message(rows: list[ItemWithNote], max_detail_items: int) -> str:
    high_risk_count = sum(1 for row in rows if row.item.document_risk_level == "높음")
    lines = [
        "[문서분석 완료]",
        f"분석 {len(rows)}건",
    ]
    if high_risk_count:
        lines.append(f"문서위험도 높음 {high_risk_count}건")
    lines.append("")
    shown = rows[:max_detail_items]
    for idx, row in enumerate(shown, start=1):
        risk = f" / 위험도 {row.item.document_risk_level}" if row.item.document_risk_level else ""
        lines.extend(
            [
                f"{idx}. {row.item.search_area or '-'}{risk}",
                format_alert_item(row.item),
                "",
            ]
        )
    remaining = len(rows) - len(shown)
    if remaining > 0:
        lines.append(f"외 {remaining}건은 첨부 엑셀에서 확인하세요.")
    return "\n".join(lines).strip()


def format_failure_message(title: str, error: str, details: list[str]) -> str:
    lines = [
        "[경매 프로그램 오류]",
        f"작업: {title}",
        f"오류: {_shorten(error, 900)}",
    ]
    if details:
        lines.append("")
        lines.append("상세:")
        lines.extend(f"- {_shorten(detail, 700)}" for detail in details[:10])
        remaining = len(details) - 10
        if remaining > 0:
            lines.append(f"외 {remaining}건")
    return "\n".join(lines).strip()


def _area_counts(changes: list[DetectedChange]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for change in changes:
        area = change.item.search_area or "\uc9c0\uc5ed \ubbf8\uc0c1"
        counts[area] = counts.get(area, 0) + 1
    return sorted(counts.items(), key=lambda value: value[0])


def _prioritize_changes(
    changes: list[DetectedChange],
    item_notes: dict[str, UserNote],
    *,
    today: date | None = None,
) -> list[DetectedChange]:
    return sorted(
        changes,
        key=lambda change: (
            *_priority_flags(change, item_notes, today=today),
            _sale_urgency_score(change.item.sale_date, today=today),
            change.item.search_area,
            change.item.case_number,
            change.item.item_number,
        ),
        reverse=True,
    )


def _priority_flags(
    change: DetectedChange,
    item_notes: dict[str, UserNote],
    *,
    today: date | None = None,
) -> tuple[int, int, int, int, int]:
    return (
        1 if _is_sale_date_within_days(change.item.sale_date, days=7, today=today) else 0,
        1 if (change.item.failed_bid_count or 0) >= 1 else 0,
        1 if change.kind == "new" else 0,
        1 if _has_important_changed_field(change) else 0,
        1 if _is_high_interest(change, item_notes) else 0,
    )


def _priority_labels(
    change: DetectedChange,
    item_notes: dict[str, UserNote],
    *,
    today: date | None = None,
) -> list[str]:
    labels: list[str] = []
    if _is_sale_date_within_days(change.item.sale_date, days=7, today=today):
        labels.append("D-7")
    if (change.item.failed_bid_count or 0) >= 1:
        labels.append("유찰")
    if change.kind == "new":
        labels.append("신규")
    if _has_important_changed_field(change):
        labels.append("중요변경")
    if _is_high_interest(change, item_notes):
        labels.append("관심도 상")
    return labels


def _has_important_changed_field(change: DetectedChange) -> bool:
    return bool({"minimum_price", "sale_date", "status"} & set(change.changed_fields))


def _is_high_interest(change: DetectedChange, item_notes: dict[str, UserNote]) -> bool:
    note = item_notes.get(change.item.item_id)
    return bool(note and note.interest_level.strip() == "상")


def _is_sale_date_within_days(value: str, *, days: int, today: date | None = None) -> bool:
    sale_date = _parse_sale_date(value)
    if sale_date is None:
        return False
    delta = (sale_date - (today or date.today())).days
    return 0 <= delta <= days


def _sale_urgency_score(value: str, *, today: date | None = None) -> int:
    sale_date = _parse_sale_date(value)
    if sale_date is None:
        return 0
    delta = (sale_date - (today or date.today())).days
    if delta < 0:
        return 0
    return 10_000 - delta


def _parse_sale_date(value: str) -> date | None:
    if not value:
        return None
    text = value.strip()
    for fmt, length in (("%Y-%m-%d", 10), ("%Y%m%d", 8)):
        try:
            return datetime.strptime(text[:length], fmt).date()
        except ValueError:
            continue
    return None


def _split_message(message: str, limit: int = 3500) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in message.splitlines():
        line_len = len(line) + 1
        if current and current_len + line_len > limit:
            chunks.append("\n".join(current))
            current = []
            current_len = 0
        current.append(line)
        current_len += line_len
    if current:
        chunks.append("\n".join(current))
    return chunks


def _sanitize_error(exc: requests.RequestException, token: str) -> str:
    message = str(exc)
    if token:
        message = message.replace(token, "<redacted>")
    return message


def _shorten(value: str, limit: int) -> str:
    text = str(value).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."
