from __future__ import annotations

from datetime import datetime

from .config import Settings
from .courtauction_client import CourtAuctionClient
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
        excel_path = export_excel(
            store,
            settings.app.output_dir,
            latest_run_started_at=started_at.isoformat(timespec="seconds"),
            item_filter=settings.filters,
        ).latest_path
        if send_telegram and settings.telegram.enabled and notify_changes:
            telegram_sent = TelegramNotifier(settings.telegram).send_changes(notify_changes, excel_path=excel_path)
            if telegram_sent:
                store.record_notifications(notify_changes, datetime.now())
        if send_telegram and settings.telegram.enabled and errors:
            telegram_sent = _send_failure_alert(
                settings,
                title="auction run 일부 실패",
                error="일부 지역 또는 엑셀 메모 동기화에 실패했습니다.",
                details=errors,
            ) or telegram_sent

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
            error="\n".join(errors),
        )
        return RunResult(
            total_cases=total_cases,
            total_items=len(items),
            new_count=sum(1 for change in notify_changes if change.kind == "new"),
            changed_count=sum(1 for change in notify_changes if change.kind == "changed"),
            telegram_sent=telegram_sent,
            excel_path=excel_path,
        )
    except Exception as exc:
        alert_error = ""
        if send_telegram and settings.telegram.enabled:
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


def _send_failure_alert(settings: Settings, *, title: str, error: str, details: list[str] | None = None) -> bool:
    try:
        return TelegramNotifier(settings.telegram).send_failure(title, error, details=details)
    except Exception:
        return False
