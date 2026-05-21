from __future__ import annotations

import mimetypes
import smtplib
from email.message import EmailMessage
from pathlib import Path

from .config import EmailConfig
from .models import DetectedChange, ItemWithNote, UserNote
from .telegram import format_changes_message, format_document_analysis_message, format_failure_message


class EmailError(RuntimeError):
    pass


class EmailNotifier:
    def __init__(self, config: EmailConfig) -> None:
        self.config = config

    def send_changes(
        self,
        changes: list[DetectedChange],
        excel_path: str = "",
        *,
        item_notes: dict[str, UserNote] | None = None,
        max_detail_items: int = 20,
    ) -> bool:
        notify_changes = [change for change in changes if change.should_notify]
        if not self.config.enabled or not notify_changes:
            return False
        body = format_changes_message(notify_changes, max_detail_items, item_notes=item_notes)
        attachments = [Path(excel_path)] if self.config.attach_excel_on_changes and excel_path else []
        self._send(subject="[경매 알림] 신규/변경 물건", body=body, attachments=attachments)
        return True

    def send_document_analysis(
        self,
        rows: list[ItemWithNote],
        excel_path: str = "",
        *,
        max_detail_items: int = 20,
    ) -> bool:
        if not self.config.enabled or not rows:
            return False
        body = format_document_analysis_message(rows, max_detail_items)
        attachments = [Path(excel_path)] if self.config.attach_excel_on_changes and excel_path else []
        self._send(subject="[경매 알림] 문서분석 완료", body=body, attachments=attachments)
        return True

    def send_failure(self, title: str, error: str, *, details: list[str] | None = None) -> bool:
        if not self.config.enabled:
            return False
        self._send(
            subject="[경매 알림] 실행 오류",
            body=format_failure_message(title, error, details or []),
            attachments=[],
        )
        return True

    def _send(self, *, subject: str, body: str, attachments: list[Path]) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.config.sender
        message["To"] = ", ".join(self.config.recipients)
        message.set_content(body)

        for path in attachments:
            if not path.exists():
                continue
            content_type, _ = mimetypes.guess_type(path.name)
            maintype, subtype = (content_type or "application/octet-stream").split("/", 1)
            message.add_attachment(path.read_bytes(), maintype=maintype, subtype=subtype, filename=path.name)

        try:
            with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port, timeout=30) as smtp:
                if self.config.use_starttls:
                    smtp.starttls()
                if self.config.username:
                    smtp.login(self.config.username, self.config.password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise EmailError(f"Email send failed: {exc}") from exc
