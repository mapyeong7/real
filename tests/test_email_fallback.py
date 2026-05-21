import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auction_tracker.config import EmailConfig, TelegramConfig
from auction_tracker.email_notifier import EmailNotifier
from auction_tracker.models import AuctionItem, DetectedChange
from auction_tracker.runner import _send_change_alert


class EmailFallbackTests(unittest.TestCase):
    def test_email_notifier_sends_message_and_attachment(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            attachment = Path(temp_dir) / "latest.xlsx"
            attachment.write_bytes(b"fake workbook")
            smtp = FakeSMTP()

            with patch("auction_tracker.email_notifier.smtplib.SMTP", return_value=smtp):
                sent = EmailNotifier(_email_config()).send_changes(
                    [DetectedChange(item=_item("1"), kind="new")],
                    excel_path=str(attachment),
                )

            self.assertTrue(sent)
            self.assertTrue(smtp.started_tls)
            self.assertEqual(smtp.login_args, ("user@example.com", "password"))
            self.assertEqual(len(smtp.messages), 1)
            self.assertIn("[경매 알림] 신규/변경 물건", smtp.messages[0]["Subject"])
            self.assertEqual(len(list(smtp.messages[0].iter_attachments())), 1)

    def test_change_alert_falls_back_to_email_when_telegram_fails(self):
        settings = FakeSettings()
        with (
            patch(
                "auction_tracker.runner.TelegramNotifier.send_changes",
                side_effect=RuntimeError("telegram blocked"),
            ),
            patch("auction_tracker.runner.EmailNotifier.send_changes", return_value=True) as send_email,
        ):
            telegram_sent, email_sent, warning = _send_change_alert(
                settings,
                [DetectedChange(item=_item("1"), kind="new")],
                excel_path="latest.xlsx",
                item_notes={},
            )

        self.assertFalse(telegram_sent)
        self.assertTrue(email_sent)
        self.assertIn("telegram blocked", warning)
        send_email.assert_called_once()


class FakeSMTP:
    def __init__(self):
        self.started_tls = False
        self.login_args = None
        self.messages = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def starttls(self):
        self.started_tls = True

    def login(self, username, password):
        self.login_args = (username, password)

    def send_message(self, message):
        self.messages.append(message)


def _email_config() -> EmailConfig:
    return EmailConfig(
        enabled=True,
        smtp_host="smtp.example.com",
        smtp_port=587,
        username="user@example.com",
        password="password",
        sender="from@example.com",
        recipients=["to@example.com"],
        use_starttls=True,
        attach_excel_on_changes=True,
    )


class FakeSettings:
    telegram = TelegramConfig(
        enabled=True,
        bot_token="token",
        chat_id="chat",
        max_detail_items=20,
        attach_excel_on_changes=True,
    )
    email = _email_config()


def _item(number: str) -> AuctionItem:
    return AuctionItem(
        item_id=f"item-{number}",
        court_name="대구지방법원",
        case_number="2024타경3534",
        item_number=number,
        search_area="대구 수성구",
        address="대구광역시 수성구",
        use_type="아파트",
        minimum_price=500000000,
        sale_date="2026-05-20",
    )


if __name__ == "__main__":
    unittest.main()
