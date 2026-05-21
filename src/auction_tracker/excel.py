from __future__ import annotations

import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .cases import parse_case_number
from .config import FilterConfig
from .filters import matches_filters
from .models import ExcelExportResult, ItemWithNote, TrackedCase, UserNote
from .presentation import format_sale_date_with_dday
from .state import StateStore


CHANGE_KIND = "\ubcc0\uacbd\uad6c\ubd84"
SEARCH_AREA = "\uac80\uc0c9\uc9c0\uc5ed"
SIDO = "\uc2dc\ub3c4"
SGG = "\uc2dc\uad70\uad6c"
COURT_NAME = "\ubc95\uc6d0\uba85"
CASE_NUMBER = "\uc0ac\uac74\ubc88\ud638"
ITEM_NUMBER = "\ubb3c\uac74\ubc88\ud638"
CASE_NAME = "\uc0ac\uac74\uba85"
ADDRESS = "\uc8fc\uc18c"
USE_TYPE = "\uc6a9\ub3c4"
APPRAISAL_PRICE = "\uac10\uc815\ud3c9\uac00\uc561"
MINIMUM_PRICE = "\ucd5c\uc800\ub9e4\uac01\uac00\uaca9"
MINIMUM_PRICE_RATE = "\ucd5c\uc800\uac00\uc728"
FAILED_BID_COUNT = "\uc720\ucc30\ud69f\uc218"
SALE_DATE = "\uae30\uc77c"
SALE_D_DAY = "\ub9e4\uac01\uae30\uc77cD-Day"
SALE_KIND = "\uae30\uc77c\uc885\ub958"
SALE_PLACE = "\uc7a5\uc18c"
STATUS = "\uc0c1\ud0dc"
RESULT = "\ucd5c\uadfc\uacb0\uacfc"
DOCUMENT_ANALYSIS_REQUEST = "\ubb38\uc11c\ubd84\uc11d\uc694\uccad"
DOCUMENT_RISK_LEVEL = "\ubb38\uc11c\uc704\ud5d8\ub3c4"
RISK_KEYWORDS = "\uc704\ud5d8\ud0a4\uc6cc\ub4dc"
RISK_DETAIL = "\ubb38\uc11c\ubd84\uc11d\uc0c1\uc138"
COURT_LINK = "\ub9c1\ud06c"
NAVER_LAND = "\ub124\uc774\ubc84\ub2e8\uc9c0\ub9c1\ud06c"
MEMO = "\uba54\ubaa8"
INTEREST = "\uad00\uc2ec\ub3c4"
HIDDEN = "\uc228\uae40\uc5ec\ubd80"
FIRST_SEEN = "\ucd5c\ucd08\uc218\uc9d1"
LAST_SEEN = "\ub9c8\uc9c0\ub9c9\uc218\uc9d1"
CHANGE_FIELDS = "\ubcc0\uacbd\ud544\ub4dc"
SUMMARY_SHEET = "\uc694\uc57d"
CHANGED_SHEET = "\uc2e0\uaddc\ubcc0\uacbd"
ALL_SHEET = "\uc804\uccb4"
CASES_SHEET = "\ucd94\uc801\uc0ac\uac74"
ACTIVE = "\ud65c\uc131\uc5ec\ubd80"
ITEM_ID = "item_id"

ITEM_SHEETS = {SUMMARY_SHEET, CHANGED_SHEET, ALL_SHEET}
LINK_SERVER_BASE_URL = "http://127.0.0.1:8765/open"
REQUEST_CHOICES = ("Y", "완료", "보류")
INTEREST_CHOICES = ("상", "중", "하")
HIDDEN_CHOICES = ("Y",)

RISK_FILLS = {
    "높음": PatternFill("solid", fgColor="F4CCCC"),
    "보통": PatternFill("solid", fgColor="FCE5CD"),
    "중간": PatternFill("solid", fgColor="FCE5CD"),
    "낮음": PatternFill("solid", fgColor="D9EAD3"),
}
SOON_FILL = PatternFill("solid", fgColor="FFF2CC")
LOW_RATE_FILL = PatternFill("solid", fgColor="D9EAD3")
FAILED_BID_FILL = PatternFill("solid", fgColor="EADCF8")


ITEM_HEADERS = [
    DOCUMENT_ANALYSIS_REQUEST,
    CHANGE_KIND,
    SEARCH_AREA,
    SIDO,
    SGG,
    COURT_NAME,
    CASE_NUMBER,
    ITEM_NUMBER,
    CASE_NAME,
    ADDRESS,
    USE_TYPE,
    APPRAISAL_PRICE,
    MINIMUM_PRICE,
    MINIMUM_PRICE_RATE,
    FAILED_BID_COUNT,
    SALE_DATE,
    SALE_D_DAY,
    SALE_KIND,
    SALE_PLACE,
    STATUS,
    RESULT,
    DOCUMENT_RISK_LEVEL,
    RISK_KEYWORDS,
    RISK_DETAIL,
    COURT_LINK,
    NAVER_LAND,
    MEMO,
    INTEREST,
    HIDDEN,
    ITEM_ID,
    FIRST_SEEN,
    LAST_SEEN,
    CHANGE_FIELDS,
]

CASE_HEADERS = [COURT_NAME, CASE_NUMBER, ACTIVE]


def export_excel(
    store: StateStore,
    output_dir: Path,
    *,
    latest_run_started_at: str | None = None,
    item_filter: FilterConfig | None = None,
    search_areas: list[str] | None = None,
    include_expired: bool = False,
    include_outside_areas: bool = False,
    today: date | None = None,
) -> ExcelExportResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    month_dir = output_dir / now.strftime("%Y-%m")
    month_dir.mkdir(parents=True, exist_ok=True)
    archive_path = month_dir / f"{now.strftime('%Y-%m-%d')}.xlsx"
    latest_path = output_dir / "latest.xlsx"

    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = SUMMARY_SHEET
    _write_items(
        summary_sheet,
        _filter_rows(
            store.list_summary_items(),
            item_filter,
            search_areas=search_areas,
            include_expired=include_expired,
            include_outside_areas=include_outside_areas,
            today=today,
        ),
    )
    _write_items(
        workbook.create_sheet(CHANGED_SHEET),
        _filter_rows(
            store.list_latest_changed_items(latest_run_started_at),
            item_filter,
            search_areas=search_areas,
            include_expired=include_expired,
            include_outside_areas=include_outside_areas,
            today=today,
        ),
    )
    _write_items(
        workbook.create_sheet(ALL_SHEET),
        _filter_rows(
            store.list_items_with_notes(include_hidden=False),
            item_filter,
            search_areas=search_areas,
            include_expired=include_expired,
            include_outside_areas=include_outside_areas,
            today=today,
        ),
    )
    _write_cases(workbook.create_sheet(CASES_SHEET), store.list_tracked_cases(active_only=False))

    workbook.save(archive_path)
    shutil.copyfile(archive_path, latest_path)
    return ExcelExportResult(latest_path=str(latest_path), archive_path=str(archive_path))


def _filter_rows(
    rows: list[ItemWithNote],
    item_filter: FilterConfig | None,
    *,
    search_areas: list[str] | None,
    include_expired: bool,
    include_outside_areas: bool,
    today: date | None,
) -> list[ItemWithNote]:
    search_area_names = {area.strip() for area in search_areas or [] if area.strip()}
    return [
        row
        for row in rows
        if (item_filter is None or matches_filters(row.item, item_filter))
        and (include_outside_areas or not search_area_names or row.item.search_area in search_area_names)
        and (include_expired or not _is_expired_sale_date(row.item.sale_date, today=today))
    ]


def import_notes_from_excel(path: Path, store: StateStore) -> int:
    workbook = load_workbook(path)
    imported: dict[str, UserNote] = {}
    for sheet_name in (SUMMARY_SHEET, CHANGED_SHEET, ALL_SHEET):
        if sheet_name not in workbook.sheetnames:
            continue
        sheet = workbook[sheet_name]
        header_map = _header_map(sheet)
        if ITEM_ID not in header_map:
            continue
        for row in sheet.iter_rows(min_row=2):
            item_id = _cell(row, header_map, ITEM_ID)
            if not item_id:
                continue
            imported[item_id] = UserNote(
                item_id=item_id,
                naver_land_url=_cell(row, header_map, NAVER_LAND),
                memo=_cell(row, header_map, MEMO),
                interest_level=_cell(row, header_map, INTEREST),
                document_analysis_request=_cell(row, header_map, DOCUMENT_ANALYSIS_REQUEST),
                hidden=_parse_bool(_cell(row, header_map, HIDDEN)),
            )
    for note in imported.values():
        store.upsert_user_note(note)
    return len(imported)


def import_cases_from_excel(path: Path) -> list[TrackedCase]:
    workbook = load_workbook(path, data_only=True)
    sheet = workbook.active
    headers = _header_map(sheet)
    court_key = _first_existing(headers, (COURT_NAME, "court_name", "courtName"))
    case_key = _first_existing(headers, (CASE_NUMBER, "case_number", "caseNumber"))
    active_key = _first_existing(headers, (ACTIVE, "active"))
    if not court_key or not case_key:
        raise ValueError("cases Excel must include court and case number columns.")
    cases: list[TrackedCase] = []
    for row in sheet.iter_rows(min_row=2):
        court_name = _cell(row, headers, court_key)
        case_number = _cell(row, headers, case_key)
        if not court_name or not case_number:
            continue
        year, number, normalized = parse_case_number(case_number)
        active = True if not active_key else not _is_false(_cell(row, headers, active_key))
        cases.append(
            TrackedCase(
                court_name=court_name,
                case_number=normalized,
                case_number_year=year,
                case_number_number=number,
                active=active,
            )
        )
    return cases


def _write_items(sheet, rows: list[ItemWithNote]) -> None:
    _write_headers(sheet, ITEM_HEADERS)
    for row in rows:
        item = row.item
        note = row.note
        sheet.append(
            [
                note.document_analysis_request,
                _change_label(row.last_change_kind),
                item.search_area,
                item.sido_name,
                item.sgg_name,
                item.court_name,
                item.case_number,
                item.item_number,
                item.case_name,
                item.address,
                item.use_type,
                item.appraisal_price,
                item.minimum_price,
                item.minimum_price_rate,
                item.failed_bid_count,
                item.sale_date,
                format_sale_date_with_dday(item.sale_date),
                item.sale_kind,
                item.sale_place,
                item.status,
                item.result_desc,
                item.document_risk_level,
                ", ".join(item.risk_keywords),
                item.risk_detail,
                _courtauction_item_url(item),
                note.naver_land_url,
                note.memo,
                note.interest_level,
                "Y" if note.hidden else "",
                item.item_id,
                row.first_seen_at,
                row.last_seen_at,
                row.last_change_fields,
            ]
        )
        court_link = sheet.cell(row=sheet.max_row, column=ITEM_HEADERS.index(COURT_LINK) + 1)
        court_link.hyperlink = court_link.value
        court_link.value = COURT_LINK
        court_link.style = "Hyperlink"
        if note.naver_land_url:
            land_cell = sheet.cell(row=sheet.max_row, column=ITEM_HEADERS.index(NAVER_LAND) + 1)
            land_cell.hyperlink = note.naver_land_url
            land_cell.style = "Hyperlink"
    _format_sheet(sheet)


def _write_cases(sheet, cases: list[TrackedCase]) -> None:
    _write_headers(sheet, CASE_HEADERS)
    for case in cases:
        sheet.append([case.court_name, case.case_number, "Y" if case.active else "N"])
    _format_sheet(sheet)


def _write_headers(sheet, headers: list[str]) -> None:
    sheet.append(headers)
    fill = PatternFill("solid", fgColor="1F4E78")
    font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = fill
        cell.font = font


def _format_sheet(sheet) -> None:
    sheet.freeze_panes = "B2" if sheet.title in ITEM_SHEETS else "A2"
    sheet.auto_filter.ref = sheet.dimensions
    headers = [cell.value for cell in sheet[1]]
    if sheet.title in ITEM_SHEETS:
        _add_item_validations(sheet, headers)
        _hide_item_id(sheet, headers)
    for column_cells in sheet.columns:
        max_length = max(len(str(cell.value or "")) for cell in column_cells)
        header = headers[column_cells[0].column - 1]
        column_letter = get_column_letter(column_cells[0].column)
        sheet.column_dimensions[column_letter].width = _column_width(header, max_length)
        if header == ITEM_ID:
            sheet.column_dimensions[column_letter].hidden = True
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            header = headers[cell.column - 1]
            if isinstance(cell.value, int):
                cell.number_format = "#,##0"
            if header == MINIMUM_PRICE_RATE and isinstance(cell.value, (int, float)):
                cell.number_format = '0.0"%"'
                if cell.value <= 70:
                    cell.fill = LOW_RATE_FILL
            if header == FAILED_BID_COUNT and isinstance(cell.value, int) and cell.value >= 2:
                cell.fill = FAILED_BID_FILL
            if header == DOCUMENT_RISK_LEVEL:
                risk_fill = RISK_FILLS.get(str(cell.value or "").strip())
                if risk_fill is not None:
                    cell.fill = risk_fill
            if header == SALE_D_DAY and _is_soon_label(str(cell.value or "")):
                cell.fill = SOON_FILL
            if header == DOCUMENT_ANALYSIS_REQUEST and cell.value:
                cell.fill = SOON_FILL


def _add_item_validations(sheet, headers: list[str]) -> None:
    max_row = max(sheet.max_row, 1000)
    for header, choices in (
        (DOCUMENT_ANALYSIS_REQUEST, REQUEST_CHOICES),
        (INTEREST, INTEREST_CHOICES),
        (HIDDEN, HIDDEN_CHOICES),
    ):
        if header not in headers:
            continue
        column_letter = get_column_letter(headers.index(header) + 1)
        validation = DataValidation(
            type="list",
            formula1=f'"{",".join(choices)}"',
            allow_blank=True,
        )
        validation.error = "목록에 있는 값만 입력하세요."
        validation.errorTitle = "잘못된 입력"
        validation.prompt = "목록에서 선택하거나 비워두세요."
        validation.promptTitle = header
        sheet.add_data_validation(validation)
        validation.add(f"{column_letter}2:{column_letter}{max_row}")


def _hide_item_id(sheet, headers: list[str]) -> None:
    if ITEM_ID not in headers:
        return
    column_letter = get_column_letter(headers.index(ITEM_ID) + 1)
    sheet.column_dimensions[column_letter].hidden = True


def _column_width(header: str, max_length: int) -> int:
    overrides = {
        DOCUMENT_ANALYSIS_REQUEST: 16,
        CHANGE_KIND: 10,
        ADDRESS: 56,
        RESULT: 34,
        RISK_DETAIL: 56,
        COURT_LINK: 12,
        NAVER_LAND: 22,
        MEMO: 30,
        ITEM_ID: 12,
    }
    if header in overrides:
        return overrides[header]
    return min(max(max_length + 2, 10), 36)


def _is_soon_label(value: str) -> bool:
    return "오늘" in value or "1일 후" in value or "2일 후" in value or "3일 후" in value


def _is_expired_sale_date(value: str, *, today: date | None = None) -> bool:
    sale_date = _parse_sale_date(value)
    if sale_date is None:
        return False
    return sale_date < (today or date.today())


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


def _header_map(sheet) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(next(sheet.iter_rows(min_row=1, max_row=1)), start=0):
        if cell.value is not None:
            mapping[str(cell.value).strip()] = idx
    return mapping


def _cell(row: tuple[Any, ...], header_map: dict[str, int], key: str) -> str:
    idx = header_map.get(key)
    if idx is None or idx >= len(row):
        return ""
    value = row[idx].value
    return "" if value is None else str(value).strip()


def _first_existing(header_map: dict[str, int], keys: tuple[str, ...]) -> str:
    for key in keys:
        if key in header_map:
            return key
    return ""


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"y", "yes", "true", "1", "\uc228\uae40"}


def _is_false(value: str) -> bool:
    return value.strip().lower() in {"n", "no", "false", "0", "\ube44\ud65c\uc131"}


def _change_label(kind: str) -> str:
    return {"new": "\uc2e0\uaddc", "changed": "\ubcc0\uacbd"}.get(kind, "")


def _courtauction_item_url(item) -> str:
    return f"{LINK_SERVER_BASE_URL}?item_id={quote(item.item_id, safe='')}"
