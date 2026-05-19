from __future__ import annotations

from pathlib import Path

import requests

from .config import TelegramConfig
from .models import DetectedChange, ItemWithNote
from .presentation import format_alert_item


class TelegramError(RuntimeError):
    pass


class TelegramNotifier:
    def __init__(self, config: TelegramConfig, *, session: requests.Session | None = None) -> None:
        self.config = config
        self.session = session or requests.Session()

    def send_changes(self, changes: list[DetectedChange], excel_path: str = "") -> bool:
        notify_changes = [change for change in changes if change.should_notify]
        if not self.config.enabled or not notify_changes:
            return False
        for chunk in _split_message(format_changes_message(notify_changes, self.config.max_detail_items)):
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
        response = self.session.post(url, json=data, timeout=20)
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise TelegramError(f"Telegram API request failed: {exc}") from exc
        payload = response.json()
        if not payload.get("ok", False):
            raise TelegramError(f"Telegram API error: {payload}")

    def _send_document(self, path: Path) -> None:
        url = f"https://api.telegram.org/bot{self.config.bot_token}/sendDocument"
        with path.open("rb") as file:
            response = self.session.post(
                url,
                data={"chat_id": self.config.chat_id},
                files={"document": (path.name, file)},
                timeout=60,
            )
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise TelegramError(f"Telegram document upload failed: {exc}") from exc
        payload = response.json()
        if not payload.get("ok", False):
            raise TelegramError(f"Telegram document upload error: {payload}")


def format_changes_message(changes: list[DetectedChange], max_detail_items: int) -> str:
    new_count = sum(1 for change in changes if change.kind == "new")
    changed_count = sum(1 for change in changes if change.kind == "changed")
    high_risk_count = sum(1 for change in changes if change.item.document_risk_level == "높음")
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
    shown = changes[:max_detail_items]
    for idx, change in enumerate(shown, start=1):
        item = change.item
        fields = f" / \ubcc0\uacbd: {', '.join(change.changed_fields)}" if change.changed_fields else ""
        label = "\uc2e0\uaddc" if change.kind == "new" else "\ubcc0\uacbd"
        risk = f" / 위험도 {item.document_risk_level}" if item.document_risk_level else ""
        lines.extend(
            [
                f"{idx}. [{label}] {item.search_area or '-'}{fields}{risk}",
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


def _shorten(value: str, limit: int) -> str:
    text = str(value).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."
