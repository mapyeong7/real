import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auction_tracker.cli import main
from auction_tracker.models import AuctionItem, DetectedChange, ItemWithNote, UserNote
from auction_tracker.telegram import (
    TelegramConfig,
    TelegramError,
    TelegramNotifier,
    format_changes_message,
    format_document_analysis_message,
    format_failure_message,
)


class TelegramCliTests(unittest.TestCase):
    def test_telegram_message_limits_items(self):
        changes = [DetectedChange(item=_item(str(i)), kind="new") for i in range(21)]
        message = format_changes_message(changes, 20)
        self.assertIn("\uc678 1\uac74", message)

    def test_telegram_message_prioritizes_attention_rules(self):
        changes = [
            DetectedChange(item=_item("normal", sale_date="2026-06-30", failed_bid_count=0), kind="changed"),
            DetectedChange(item=_item("high-interest", sale_date="2026-06-30", failed_bid_count=0), kind="changed"),
            DetectedChange(item=_item("important-change", sale_date="2026-06-30", failed_bid_count=0), kind="changed", changed_fields=["minimum_price"]),
            DetectedChange(item=_item("new", sale_date="2026-06-30", failed_bid_count=0), kind="new"),
            DetectedChange(item=_item("failed-bid", sale_date="2026-06-30", failed_bid_count=1), kind="changed"),
            DetectedChange(item=_item("d7", sale_date="2026-05-25", failed_bid_count=0), kind="changed"),
        ]
        notes = {"item-high-interest": UserNote(item_id="item-high-interest", interest_level="상")}

        message = format_changes_message(changes, 6, item_notes=notes, today=date(2026, 5, 19))
        item_lines = [line for line in message.splitlines() if line.startswith(tuple(f"{idx}." for idx in range(1, 7)))]

        self.assertIn("D-7", item_lines[0])
        self.assertIn("유찰", item_lines[1])
        self.assertIn("[신규]", item_lines[2])
        self.assertIn("중요변경", item_lines[3])
        self.assertIn("관심도 상", item_lines[4])

    def test_telegram_messages_include_high_risk_summary(self):
        item = _item("1", document_risk_level="\ub192\uc74c")
        changes = [DetectedChange(item=item, kind="new")]
        message = format_changes_message(changes, 20)
        self.assertIn("\ubb38\uc11c\uc704\ud5d8\ub3c4 \ub192\uc74c 1\uac74", message)
        self.assertIn("\uc704\ud5d8\ub3c4 \ub192\uc74c", message)

        doc_message = format_document_analysis_message([ItemWithNote(item=item, note=UserNote(item_id=item.item_id))], 20)
        self.assertIn("\ubb38\uc11c\uc704\ud5d8\ub3c4 \ub192\uc74c 1\uac74", doc_message)

    def test_notifier_sends_message_without_document_when_disabled(self):
        session = FakeSession()
        notifier = TelegramNotifier(
            TelegramConfig(
                enabled=True,
                bot_token="token",
                chat_id="chat",
                max_detail_items=20,
                attach_excel_on_changes=False,
            ),
            session=session,
        )
        self.assertTrue(notifier.send_changes([DetectedChange(item=_item("1"), kind="new")]))
        self.assertEqual(len(session.posts), 1)
        self.assertIn("sendMessage", session.posts[0]["url"])
        self.assertIn("json", session.posts[0])

    def test_notifier_redacts_bot_token_from_request_errors(self):
        notifier = TelegramNotifier(
            TelegramConfig(
                enabled=True,
                bot_token="secret-token",
                chat_id="chat",
                max_detail_items=20,
                attach_excel_on_changes=False,
            ),
            session=FailingSession(),
        )

        with self.assertRaises(TelegramError) as context:
            notifier._post("sendMessage", {"chat_id": "chat", "text": "hello"})

        message = str(context.exception)
        self.assertNotIn("secret-token", message)
        self.assertIn("<redacted>", message)

    def test_failure_message_includes_details(self):
        message = format_failure_message("auction run 실패", "network down", ["대구 달서구: timeout"])
        self.assertIn("[\uacbd\ub9e4 \ud504\ub85c\uadf8\ub7a8 \uc624\ub958]", message)
        self.assertIn("auction run", message)
        self.assertIn("network down", message)
        self.assertIn("\ub300\uad6c \ub2ec\uc11c\uad6c", message)

    def test_cli_areas_lists_configured_areas(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.yaml"
            config_path.write_text(_config_text(temp_dir), encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                code = main(["areas", "--config", str(config_path)])
            self.assertEqual(code, 0)

    def test_cli_regions_search_lists_matching_region(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            regions_path = Path(temp_dir) / "regions.yaml"
            regions_path.write_text(
                """
regions:
  Daegu:
    Suseong:
      sido_code: "27"
      sgg_code: "260"
""",
                encoding="utf-8",
            )
            code = main(["regions", "search", "Suseong", "--regions-file", str(regions_path)])
            self.assertEqual(code, 0)


class FakeSession:
    def __init__(self):
        self.posts = []

    def post(self, url, data=None, json=None, files=None, timeout=None):
        self.posts.append({"url": url, "data": data, "json": json, "files": files, "timeout": timeout})
        return FakeResponse()


class FailingSession:
    def post(self, url, data=None, json=None, files=None, timeout=None):
        raise requests.ConnectionError(f"Failed to connect to {url}")


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"ok": True}


def _item(
    number: str,
    *,
    sale_date: str = "2026-05-20",
    failed_bid_count: int = 0,
    document_risk_level: str = "",
) -> AuctionItem:
    return AuctionItem(
        item_id=f"item-{number}",
        court_name="\ub300\uad6c\uc9c0\ubc29\ubc95\uc6d0",
        case_number="2024\ud0c0\uacbd3534",
        item_number=number,
        search_area="\ub300\uad6c \uc218\uc131\uad6c",
        sido_name="\ub300\uad6c",
        sgg_name="\uc218\uc131\uad6c",
        address="\ub300\uad6c\uad11\uc5ed\uc2dc \uc218\uc131\uad6c",
        use_type="\uc544\ud30c\ud2b8",
        minimum_price=500000000,
        failed_bid_count=failed_bid_count,
        sale_date=sale_date,
        document_risk_level=document_risk_level,
    )


def _config_text(temp_dir: str) -> str:
    root = Path(temp_dir).as_posix()
    return f"""
app:
  state_db: {root}/state.sqlite3
  output_dir: {root}/output
courtauction:
  base_url: https://www.courtauction.go.kr
  index_path: /pgj/index.on
  search_endpoint: /pgj/pgjsearch/searchControllerMain.on
  page_size: 40
  timeout_seconds: 30
search:
  regions_file: {root}/regions.yaml
  areas:
    - name: Daegu Suseong
      sido_code: "27"
      sgg_code: "260"
telegram:
  enabled: false
"""


if __name__ == "__main__":
    unittest.main()
