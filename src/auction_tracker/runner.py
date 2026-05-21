from __future__ import annotations

from datetime import datetime

from .config import Settings
from .courtauction_client import CourtAuctionClient
from .email_notifier import EmailNotifier
from .excel import export_excel, import_notes_from_excel
from .filters import matches_filters
from .models import AuctionItem, DetectedChange, RunResult
from .normalizer import normalize_courtauction_rows
from .state import StateStore
from .telegram import TelegramNotifier


def run(settings: Settings, *, send_telegram: bool = True, sync_excel_notes: bool = True) -> RunResult:
    started_at = datetime.now()
    store = StateStore(settings.app.state_db)
    store.initialize()
    items: list[AuctionItem] = []
    changes: list[DetectedChange] = []
    excel_path = ""
    errors: list[str] = []
    notification_warnings: list[str] = []
    total_cases = 0

    try:
        if sync_excel_notes:
            try:
                _sync_latest_excel_notes(settings, store)
            except Exception as exc:
                errors.append(f"Excel note sync failed: {exc}")

        client = CourtAuctionClient(settings.courtauction)
        for area in settings.search.areas:
            try:
                result = client.search_area(area)
                total_cases += result.total_cases
                for item in normalize_courtauction_rows(result.rows, area=area):
                    if matches_filters(item, settings.filters):
                        items.append(item)
            except Exception as exc:
                errors.append(f"{area.name or area.sido_code + '-' + area.sgg_code}: {exc}")

        items = _dedupe_items(items)
        changes = store.upsert_items(items, started_at)
        notify_changes = [change for change in changes if change.should_notify]

        telegram_sent = False
        email_sent = False
        excel_path = export_excel(
            store,
            settings.app.output_dir,
            latest_run_started_at=started_at.isoformat(timespec="seconds"),
            item_filter=settings.filters,
            search_areas=[area.name for area in settings.search.areas],
        ).latest_path
        if send_telegram and notify_changes:
            item_notes = {
                row.item.item_id: row.note
                for row in store.list_items_with_notes(include_hidden=True)
                if row.item.item_id in {change.item.item_id for change in notify_changes}
            }
            telegram_sent, email_sent, notification_error = _send_change_alert(
                settings,
                notify_changes,
                excel_path=excel_path,
                item_notes=item_notes,
            )
            if notification_error:
                notification_warnings.append(notification_error)
            if telegram_sent or email_sent:
                store.record_notifications(notify_changes, datetime.now())
        if send_telegram and errors:
            failure_telegram_sent, failure_email_sent = _send_failure_alert(
                settings,
                title="auction run 일부 실패",
                error="일부 지역 또는 엑셀 메모 동기화에 실패했습니다.",
                details=errors,
            )
            telegram_sent = failure_telegram_sent or telegram_sent
            email_sent = failure_email_sent or email_sent

        finished_at = datetime.now()
        store.record_run_log(
            started_at=started_at,
            finished_at=finished_at,
            status="success",
            total_cases=total_cases,
            total_items=len(items),
            new_count=sum(1 for change in notify_changes if change.kind == "new"),
            changed_count=sum(1 for change in notify_changes if change.kind == "changed"),
            excel_path=excel_path,
            error="\n".join(errors + notification_warnings),
        )
        return RunResult(
            total_cases=total_cases,
            total_items=len(items),
            new_count=sum(1 for change in notify_changes if change.kind == "new"),
            changed_count=sum(1 for change in notify_changes if change.kind == "changed"),
            telegram_sent=telegram_sent,
            email_sent=email_sent,
            excel_path=excel_path,
        )
    except Exception as exc:
        alert_error = ""
        if send_telegram:
            try:
                _send_failure_alert(
                    settings,
                    title="auction run 실패",
                    error=f"{type(exc).__name__}: {exc}",
                    details=errors,
                )
            except Exception as alert_exc:
                alert_error = f"\nFailure alert failed: {alert_exc}"
        store.record_run_log(
            started_at=started_at,
            finished_at=datetime.now(),
            status="failed",
            total_cases=total_cases,
            total_items=len(items),
            new_count=sum(1 for change in changes if change.kind == "new"),
            changed_count=sum(1 for change in changes if change.kind == "changed"),
            excel_path=excel_path,
            error=f"{exc}{alert_error}",
        )
        raise


def _dedupe_items(items: list[AuctionItem]) -> list[AuctionItem]:
    seen: dict[str, AuctionItem] = {}
    for item in items:
        seen[item.item_id] = item
    return list(seen.values())


def _sync_latest_excel_notes(settings: Settings, store: StateStore) -> int:
    latest_path = settings.app.output_dir / "latest.xlsx"
    if not latest_path.exists():
        return 0
    return import_notes_from_excel(latest_path, store)


def _send_change_alert(
    settings: Settings,
    changes: list[DetectedChange],
    *,
    excel_path: str,
    item_notes,
) -> tuple[bool, bool, str]:
    telegram_error = ""
    if settings.telegram.enabled:
        try:
            telegram_sent = TelegramNotifier(settings.telegram).send_changes(
                changes,
                excel_path=excel_path,
                item_notes=item_notes,
            )
            return telegram_sent, False, ""
        except Exception as exc:
            telegram_error = f"Telegram notification failed: {exc}"

    if settings.email.enabled:
        try:
            email_sent = EmailNotifier(settings.email).send_changes(
                changes,
                excel_path=excel_path,
                item_notes=item_notes,
                max_detail_items=settings.telegram.max_detail_items,
            )
            return False, email_sent, telegram_error
        except Exception as exc:
            if telegram_error:
                raise RuntimeError(f"{telegram_error}\nEmail fallback failed: {exc}") from exc
            raise

    if telegram_error:
        raise RuntimeError(telegram_error)
    return False, False, ""


def _send_failure_alert(settings: Settings, *, title: str, error: str, details: list[str] | None = None) -> tuple[bool, bool]:
    telegram_sent = False
    if settings.telegram.enabled:
        try:
            telegram_sent = TelegramNotifier(settings.telegram).send_failure(title, error, details=details)
        except Exception:
            telegram_sent = False
    if telegram_sent:
        return True, False
    if settings.email.enabled:
        try:
            return False, EmailNotifier(settings.email).send_failure(title, error, details=details)
        except Exception:
            return False, False
    return False, False
