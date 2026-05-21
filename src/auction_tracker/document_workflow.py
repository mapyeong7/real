from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Settings
from .courtauction_client import CourtAuctionClient
from .document_analysis import DocumentRisk, analyze_document_risk
from .email_notifier import EmailNotifier
from .excel import export_excel, import_notes_from_excel
from .models import ItemWithNote
from .state import StateStore
from .telegram import TelegramNotifier


REQUEST_VALUES = {"y", "yes", "1", "true"}


@dataclass(frozen=True)
class DocumentAnalysisRunResult:
    requested_count: int
    analyzed_count: int
    failed_count: int
    excel_path: str = ""
    failures: list[str] = field(default_factory=list)


def analyze_requested_documents(
    settings: Settings,
    *,
    excel_path: Path | None = None,
    send_telegram: bool = True,
) -> DocumentAnalysisRunResult:
    store = StateStore(settings.app.state_db)
    store.initialize()
    if excel_path and excel_path.exists():
        import_notes_from_excel(excel_path, store)

    requested = _requested_rows(store)
    client = CourtAuctionClient(settings.courtauction)
    analyzed_ids: list[str] = []
    failures: list[str] = []

    for row in requested:
        try:
            detail = client.fetch_item_detail(row.item)
            risk = _risk_from_detail(detail)
            store.save_document_analysis(
                row.item.item_id,
                risk_level=risk.level,
                risk_keywords=risk.keywords,
                risk_detail=risk.detail,
            )
            analyzed_ids.append(row.item.item_id)
        except Exception as exc:
            failures.append(f"{row.item.case_number} #{row.item.item_number}: {exc}")

    export = export_excel(
        store,
        settings.app.output_dir,
        item_filter=settings.filters,
        search_areas=[area.name for area in settings.search.areas],
    )

    if send_telegram and analyzed_ids and (settings.telegram.enabled or settings.email.enabled):
        analyzed_rows = [
            row
            for row in store.list_items_with_notes(include_hidden=True)
            if row.item.item_id in set(analyzed_ids)
        ]
        try:
            if settings.telegram.enabled:
                TelegramNotifier(settings.telegram).send_document_analysis(analyzed_rows, export.latest_path)
            elif settings.email.enabled:
                EmailNotifier(settings.email).send_document_analysis(
                    analyzed_rows,
                    export.latest_path,
                    max_detail_items=settings.telegram.max_detail_items,
                )
        except Exception:
            if settings.email.enabled:
                EmailNotifier(settings.email).send_document_analysis(
                    analyzed_rows,
                    export.latest_path,
                    max_detail_items=settings.telegram.max_detail_items,
                )
            else:
                raise
    if send_telegram and failures:
        _send_failure_alert(settings, failures)

    return DocumentAnalysisRunResult(
        requested_count=len(requested),
        analyzed_count=len(analyzed_ids),
        failed_count=len(failures),
        excel_path=export.latest_path,
        failures=failures,
    )


def _requested_rows(store: StateStore) -> list[ItemWithNote]:
    return [
        row
        for row in store.list_items_with_notes(include_hidden=True)
        if row.note.document_analysis_request.strip().lower() in REQUEST_VALUES
    ]


def _send_failure_alert(settings: Settings, failures: list[str]) -> None:
    try:
        if settings.telegram.enabled:
            TelegramNotifier(settings.telegram).send_failure(
                "문서분석 일부 실패",
                "일부 문서분석 요청을 처리하지 못했습니다.",
                details=failures,
            )
            return
    except Exception:
        pass
    if settings.email.enabled:
        try:
            EmailNotifier(settings.email).send_failure(
                "문서분석 일부 실패",
                "일부 문서분석 요청을 처리하지 못했습니다.",
                details=failures,
            )
        except Exception:
            pass


def _risk_from_detail(detail: dict[str, Any]) -> DocumentRisk:
    source = _analysis_source(detail)
    risk = analyze_document_risk(source)
    excerpts = _important_excerpts(detail)
    if excerpts:
        detail_text = f"{risk.detail} / 주요문구: {' | '.join(excerpts)}"
    else:
        detail_text = f"{risk.detail} / 법원 상세정보 기준"
    return DocumentRisk(level=risk.level, keywords=risk.keywords, detail=detail_text[:900])


def _analysis_source(detail: dict[str, Any]) -> dict[str, Any]:
    return {
        "csBaseInfo": detail.get("csBaseInfo"),
        "dstrtDemnInfo": detail.get("dstrtDemnInfo"),
        "dspslGdsDxdyInfo": detail.get("dspslGdsDxdyInfo"),
        "gdsDspslObjctLst": detail.get("gdsDspslObjctLst"),
        "rgltLandLstAll": detail.get("rgltLandLstAll"),
        "bldSdtrDtlLstAll": detail.get("bldSdtrDtlLstAll"),
        "gdsNotSugtBldLsstAll": detail.get("gdsNotSugtBldLsstAll"),
    }


def _important_excerpts(detail: dict[str, Any]) -> list[str]:
    info = detail.get("dspslGdsDxdyInfo")
    if not isinstance(info, dict):
        return []
    labels = [
        ("물건명세서비고", "gdsSpcfcRmk"),
        ("물건비고", "dspslGdsRmk"),
        ("최선순위설정일자", "tprtyRnkHypthcStngDts"),
        ("임차권내용", "ndstrcRghCtt"),
        ("제시외", "sprfcExstcDts"),
        ("유치권", "shdwApalCtt"),
    ]
    excerpts: list[str] = []
    for label, key in labels:
        value = str(info.get(key) or "").strip()
        if value and value not in {"null", "None"}:
            excerpts.append(f"{label}: {value}")
    return excerpts[:4]
