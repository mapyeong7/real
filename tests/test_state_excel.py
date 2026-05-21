import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auction_tracker.excel import export_excel, import_cases_from_excel, import_notes_from_excel
from auction_tracker.config import FilterConfig
from auction_tracker.maintenance import build_db_stats, prune_outside_current_filter
from auction_tracker.models import AuctionItem, UserNote
from auction_tracker.state import StateStore


class StateExcelTests(unittest.TestCase):
    def test_state_detects_new_changed_and_exports_imports_notes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            store.add_tracked_case("\uc11c\uc6b8\uc911\uc559\uc9c0\ubc29\ubc95\uc6d0", "2019\ud0c0\uacbd28938")

            first = store.upsert_items([_item(price=500)], datetime(2026, 5, 17, 9, 0))
            self.assertEqual(first[0].kind, "new")
            second = store.upsert_items([_item(price=500)], datetime(2026, 5, 18, 9, 0))
            self.assertEqual(second, [])
            third = store.upsert_items([_item(price=400)], datetime(2026, 5, 19, 9, 0))
            self.assertEqual(third[0].kind, "changed")
            self.assertIn("minimum_price", third[0].changed_fields)

            result = export_excel(store, Path(temp_dir) / "output", today=date(2026, 5, 19))
            workbook = load_workbook(result.latest_path)
            self.assertEqual(workbook.sheetnames, ["\uc694\uc57d", "\uc2e0\uaddc\ubcc0\uacbd", "\uc804\uccb4", "\ucd94\uc801\uc0ac\uac74"])
            sheet = workbook["\uc804\uccb4"]
            headers = [cell.value for cell in sheet[1]]
            self.assertIn("\uac80\uc0c9\uc9c0\uc5ed", headers)
            self.assertIn("\ucd5c\uc800\uac00\uc728", headers)
            self.assertIn("\uc720\ucc30\ud69f\uc218", headers)
            self.assertIn("\ub9c1\ud06c", headers)
            self.assertNotIn("\ub124\uc774\ubc84\uac80\uc0c9", headers)
            self.assertIn("\ubb38\uc11c\ubd84\uc11d\uc694\uccad", headers)
            self.assertEqual(headers[0], "\ubb38\uc11c\ubd84\uc11d\uc694\uccad")
            self.assertIn("\ubb38\uc11c\uc704\ud5d8\ub3c4", headers)
            self.assertEqual(sheet.freeze_panes, "B2")
            self.assertTrue(sheet.column_dimensions["AD"].hidden)
            self.assertGreaterEqual(len(sheet.data_validations.dataValidation), 3)
            link_cell = sheet.cell(row=2, column=headers.index("\ub9c1\ud06c") + 1)
            self.assertEqual(link_cell.value, "\ub9c1\ud06c")
            self.assertIn("http://127.0.0.1:8765/open?item_id=", link_cell.hyperlink.target)
            self.assertIn("courtauction%3AB000310%3A20240130003534%3A1%3A1", link_cell.hyperlink.target)
            self.assertFalse(sheet.cell(row=2, column=headers.index("\ubb38\uc11c\uc704\ud5d8\ub3c4") + 1).value)
            sheet.cell(row=2, column=headers.index("\ub124\uc774\ubc84\ub2e8\uc9c0\ub9c1\ud06c") + 1).value = "https://new.land.naver.com/complexes/1"
            sheet.cell(row=2, column=headers.index("\uba54\ubaa8") + 1).value = "\ud655\uc778"
            sheet.cell(row=2, column=headers.index("\uad00\uc2ec\ub3c4") + 1).value = "\uc0c1"
            sheet.cell(row=2, column=headers.index("\ubb38\uc11c\ubd84\uc11d\uc694\uccad") + 1).value = "Y"
            workbook.save(result.latest_path)

            count = import_notes_from_excel(Path(result.latest_path), store)
            self.assertEqual(count, 1)
            item = store.list_items_with_notes()[0]
            self.assertEqual(item.note.naver_land_url, "https://new.land.naver.com/complexes/1")
            self.assertEqual(item.note.memo, "\ud655\uc778")
            self.assertEqual(item.note.document_analysis_request, "Y")

    def test_excel_export_excludes_expired_items_without_deleting_db(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            store.upsert_items(
                [
                    _item(price=500, item_id="expired", sale_date="2026-05-18"),
                    _item(price=500, item_id="today", sale_date="2026-05-19 10:00"),
                    _item(price=500, item_id="future", sale_date="2026-05-20"),
                    _item(price=500, item_id="unknown", sale_date=""),
                ],
                datetime(2026, 5, 17, 9, 0),
            )

            result = export_excel(store, Path(temp_dir) / "output", today=date(2026, 5, 19))
            workbook = load_workbook(result.latest_path)
            item_ids = _sheet_item_ids(workbook["\uc804\uccb4"])

            self.assertNotIn("expired", item_ids)
            self.assertIn("today", item_ids)
            self.assertIn("future", item_ids)
            self.assertIn("unknown", item_ids)
            self.assertEqual(len(store.list_items_with_notes(include_hidden=True)), 4)

            result = export_excel(
                store,
                Path(temp_dir) / "output",
                include_expired=True,
                today=date(2026, 5, 19),
            )
            workbook = load_workbook(result.latest_path)
            item_ids = _sheet_item_ids(workbook["\uc804\uccb4"])

            self.assertIn("expired", item_ids)

    def test_excel_export_excludes_items_outside_current_search_areas(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            store.upsert_items(
                [
                    _item(price=500, item_id="current", search_area="\ub300\uad6c \uc218\uc131\uad6c"),
                    _item(price=500, item_id="old", search_area="\uc11c\uc6b8 \uac15\ub0a8\uad6c"),
                ],
                datetime(2026, 5, 17, 9, 0),
            )

            result = export_excel(
                store,
                Path(temp_dir) / "output",
                search_areas=["\ub300\uad6c \uc218\uc131\uad6c"],
                today=date(2026, 5, 19),
            )
            workbook = load_workbook(result.latest_path)
            item_ids = _sheet_item_ids(workbook["\uc804\uccb4"])

            self.assertIn("current", item_ids)
            self.assertNotIn("old", item_ids)
            self.assertEqual(len(store.list_items_with_notes(include_hidden=True)), 2)

            result = export_excel(
                store,
                Path(temp_dir) / "output",
                search_areas=["\ub300\uad6c \uc218\uc131\uad6c"],
                include_outside_areas=True,
                today=date(2026, 5, 19),
            )
            workbook = load_workbook(result.latest_path)
            item_ids = _sheet_item_ids(workbook["\uc804\uccb4"])

            self.assertIn("old", item_ids)

    def test_summary_uses_or_conditions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            far = "2099-01-01"
            store.upsert_items(
                [
                    _item(price=500, item_id="plain", sale_date=far),
                    _item(price=500, item_id="request", sale_date=far),
                    _item(price=500, item_id="risk", sale_date=far, document_risk_level="\ub192\uc74c"),
                ],
                datetime(2026, 5, 17, 9, 0),
            )
            store.upsert_user_note(UserNote(item_id="request", document_analysis_request="Y"))

            summary_ids = {row.item.item_id for row in store.list_summary_items()}

            self.assertNotIn("plain", summary_ids)
            self.assertIn("request", summary_ids)
            self.assertIn("risk", summary_ids)

    def test_db_stats_and_prune_current_filter(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            store.upsert_items([_item(price=500), _item(price=300, item_id="villa", use_type="\ub2e4\uc138\ub300\uc8fc\ud0dd")], datetime(2026, 5, 17, 9, 0))
            current_filter = FilterConfig(property_types=["\uc544\ud30c\ud2b8"])

            stats = build_db_stats(store, current_filter)
            self.assertEqual(stats.total_items, 2)
            self.assertEqual(stats.matching_current_filter, 1)
            self.assertEqual(stats.outside_current_filter, 1)

            dry_run = prune_outside_current_filter(store, current_filter)
            self.assertEqual(dry_run.candidates, 1)
            self.assertEqual(dry_run.deleted, 0)
            self.assertEqual(len(store.list_items_with_notes(include_hidden=True)), 2)

            deleted = prune_outside_current_filter(store, current_filter, dry_run=False)
            self.assertEqual(deleted.deleted, 1)
            self.assertEqual(len(store.list_items_with_notes(include_hidden=True)), 1)

    def test_db_backup_and_snapshot_prune(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            old_seen = datetime.now() - timedelta(days=60)
            store.upsert_items([_item(price=500)], old_seen)

            self.assertEqual(store.delete_old_snapshots(30, dry_run=True), 1)
            self.assertEqual(store.delete_old_snapshots(30, dry_run=False), 1)
            self.assertEqual(store.delete_old_snapshots(30, dry_run=True), 0)

            backup_path = store.backup_database(Path(temp_dir) / "backups")
            self.assertTrue(backup_path.exists())

    def test_import_cases_from_excel(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "cases.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(["\ubc95\uc6d0\uba85", "\uc0ac\uac74\ubc88\ud638", "\ud65c\uc131\uc5ec\ubd80"])
            sheet.append(["\uc11c\uc6b8\uc911\uc559\uc9c0\ubc29\ubc95\uc6d0", "2019\ud0c0\uacbd28938", "Y"])
            workbook.save(path)
            cases = import_cases_from_excel(path)
            self.assertEqual(cases[0].case_number_year, "2019")


def _item(
    price: int,
    *,
    item_id: str = "courtauction:B000310:20240130003534:1:1",
    use_type: str = "\uc544\ud30c\ud2b8",
    sale_date: str = "2026-05-20",
    search_area: str = "\ub300\uad6c \uc218\uc131\uad6c",
    document_risk_level: str = "",
) -> AuctionItem:
    return AuctionItem(
        item_id=item_id,
        court_name="\ub300\uad6c\uc9c0\ubc29\ubc95\uc6d0",
        case_number="2024\ud0c0\uacbd3534",
        item_number="1",
        search_area=search_area,
        sido_name="\ub300\uad6c",
        sgg_name="\uc218\uc131\uad6c",
        address="\ub300\uad6c\uad11\uc5ed\uc2dc \uc218\uc131\uad6c \ubc94\uc5b4\ub3d9 1",
        use_type=use_type,
        appraisal_price=700,
        minimum_price=price,
        minimum_price_rate=round(price / 700 * 100, 1),
        failed_bid_count=1,
        sale_date=sale_date,
        status="\ub9e4\uac01\uacf5\uace0",
        document_risk_level=document_risk_level,
        raw={"boCd": "B000310", "srnSaNo": "2024\ud0c0\uacbd3534", "maemulSer": "1"},
    )


def _sheet_item_ids(sheet) -> set[str]:
    headers = [cell.value for cell in sheet[1]]
    item_id_column = headers.index("item_id") + 1
    return {
        str(sheet.cell(row=row_number, column=item_id_column).value)
        for row_number in range(2, sheet.max_row + 1)
        if sheet.cell(row=row_number, column=item_id_column).value
    }


if __name__ == "__main__":
    unittest.main()
