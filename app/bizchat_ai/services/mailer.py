from __future__ import annotations

import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

from bizchat_ai.core.config import Settings

logger = logging.getLogger(__name__)


class SMTPMailer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def build_handoff_message(
        self,
        *,
        customer_email: str,
        session_id: str,
        reason: str,
        payload: dict[str, Any],
    ) -> EmailMessage:
        message = EmailMessage()
        message["From"] = self.settings.smtp_from_email or "noreply@example.com"
        message["To"] = self.settings.support_email or customer_email
        message["Reply-To"] = customer_email
        message["Subject"] = f"[BizChat] Handoff session {session_id} ({reason})"
        lines = [
            f"Session ID: {session_id}",
            f"Customer Email: {customer_email}",
            f"Reason: {reason}",
            f"Generated At: {datetime.now(timezone.utc).isoformat()}",
            "",
            "Payload:",
            str(payload),
        ]
        message.set_content("\n".join(lines))
        return message

    def send_handoff_message(
        self,
        *,
        customer_email: str,
        session_id: str,
        reason: str,
        payload: dict[str, Any],
    ) -> bool:
        if not self.settings.smtp_enabled:
            logger.warning("SMTP is not configured; handoff email not sent")
            return False

        message = self.build_handoff_message(
            customer_email=customer_email,
            session_id=session_id,
            reason=reason,
            payload=payload,
        )
        try:
            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=10) as server:
                server.ehlo()
                if self.settings.smtp_port == 587:
                    server.starttls()
                    server.ehlo()
                if self.settings.smtp_username:
                    server.login(self.settings.smtp_username, self.settings.smtp_password)
                server.send_message(message)
            return True
        except Exception:
            logger.exception("Failed to send handoff email for session %s", session_id)
            return False
