import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auction_tracker.link_server import build_open_item_html
from auction_tracker.models import AuctionItem, UserNote
from auction_tracker.state import StateStore


class LinkServerTests(unittest.TestCase):
    def test_store_fetches_item_for_link_server(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            store.upsert_items([_item()], datetime(2026, 5, 18, 9, 0))
            store.upsert_user_note(UserNote(item_id="courtauction:B000310:2024:1:1", memo="check"))

            row = store.get_item_with_note("courtauction:B000310:2024:1:1")

            self.assertIsNotNone(row)
            self.assertEqual(row.item.case_number, "2024\ud0c0\uacbd3534")
            self.assertEqual(row.note.memo, "check")

    def test_open_item_html_contains_websquare_payload(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = StateStore(Path(temp_dir) / "state.sqlite3")
            store.initialize()
            store.upsert_items([_item()], datetime(2026, 5, 18, 9, 0))
            row = store.get_item_with_note("courtauction:B000310:2024:1:1")

            html = build_open_item_html(row, "https://www.courtauction.go.kr")

            self.assertIn("PGJ15BM01.xml", html)
            self.assertIn("postMessage", html)
            self.assertIn("2024\ud0c0\uacbd3534", html)
            self.assertIn("B000310", html)


def _item() -> AuctionItem:
    return AuctionItem(
        item_id="courtauction:B000310:2024:1:1",
        court_name="\ub300\uad6c\uc9c0\ubc29\ubc95\uc6d0",
        case_number="2024\ud0c0\uacbd3534",
        item_number="1",
        address="\ub300\uad6c\uad11\uc5ed\uc2dc \uc218\uc131\uad6c",
        use_type="\uc544\ud30c\ud2b8",
        raw={"boCd": "B000310", "srnSaNo": "2024\ud0c0\uacbd3534", "maemulSer": "1"},
    )


if __name__ == "__main__":
    unittest.main()
