from __future__ import annotations

from dataclasses import dataclass, field

from .config import FilterConfig
from .filters import matches_filters
from .models import ItemWithNote
from .state import StateStore


@dataclass(frozen=True)
class DbStats:
    total_items: int
    hidden_items: int
    matching_current_filter: int
    outside_current_filter: int
    by_area: dict[str, int] = field(default_factory=dict)
    by_use_type: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class PruneResult:
    scanned: int
    candidates: int
    skipped_with_notes: int
    deleted: int
    dry_run: bool


def build_db_stats(store: StateStore, current_filter: FilterConfig) -> DbStats:
    rows = store.list_items_with_notes(include_hidden=True)
    matching = [row for row in rows if matches_filters(row.item, current_filter)]
    return DbStats(
        total_items=len(rows),
        hidden_items=sum(1 for row in rows if row.note.hidden),
        matching_current_filter=len(matching),
        outside_current_filter=len(rows) - len(matching),
        by_area=_count_by(rows, lambda row: row.item.search_area or "unknown"),
        by_use_type=_count_by(rows, lambda row: row.item.use_type or "unknown"),
    )


def prune_outside_current_filter(
    store: StateStore,
    current_filter: FilterConfig,
    *,
    dry_run: bool = True,
    include_notes: bool = False,
) -> PruneResult:
    rows = store.list_items_with_notes(include_hidden=True)
    outside = [row for row in rows if not matches_filters(row.item, current_filter)]
    prunable = [row for row in outside if include_notes or not _has_manual_note(row)]
    skipped = len(outside) - len(prunable)
    deleted = 0 if dry_run else store.delete_items([row.item.item_id for row in prunable])
    return PruneResult(
        scanned=len(rows),
        candidates=len(prunable),
        skipped_with_notes=skipped,
        deleted=deleted,
        dry_run=dry_run,
    )


def _count_by(rows: list[ItemWithNote], key_fn) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        key = str(key_fn(row)).strip() or "unknown"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _has_manual_note(row: ItemWithNote) -> bool:
    return bool(
        row.note.naver_land_url
        or row.note.memo
        or row.note.interest_level
        or row.note.document_analysis_request
        or row.note.hidden
    )
