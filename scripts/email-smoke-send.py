#!/usr/bin/env python3
"""Send a one-off SMTP message for Mailhog smoke tests."""

from __future__ import annotations

import asyncio
import os
import sys
from email.message import EmailMessage
from pathlib import Path

# Prefer API venv aiosmtplib when invoked via make email-smoke
_API_ROOT = Path(__file__).resolve().parents[1] / "apps" / "api"
_VENV_SITE = next((_API_ROOT / ".venv").glob("lib/python*/site-packages"), None)
if _VENV_SITE and str(_VENV_SITE) not in sys.path:
    sys.path.insert(0, str(_VENV_SITE))

import aiosmtplib  # noqa: E402


async def main() -> None:
    host = os.environ.get("SMTP_HOST", "localhost")
    port = int(os.environ.get("SMTP_PORT", "1025"))
    from_addr = os.environ.get("EMAIL_FROM", "smoke-test@smartroute.dev")
    to_addr = os.environ.get("EMAIL_TO", "recipient@smartroute.dev")
    user = os.environ.get("SMTP_USER") or None
    password = os.environ.get("SMTP_PASS") or None

    message = EmailMessage()
    message["From"] = from_addr
    message["To"] = to_addr
    message["Subject"] = "SmartRoute email smoke test"
    message.set_content("If you see this in Mailhog, SMTP delivery works.")
    message.add_alternative(
        "<p>If you see this in Mailhog, <strong>SMTP delivery works</strong>.</p>",
        subtype="html",
    )

    kwargs: dict = {"hostname": host, "port": port}
    if port == 465:
        kwargs["use_tls"] = True
    elif port not in (25, 1025):
        kwargs["start_tls"] = True
    if user and password:
        kwargs["username"] = user
        kwargs["password"] = password

    await aiosmtplib.send(message, **kwargs)
    print(f"Sent test email to {to_addr} via {host}:{port}")


if __name__ == "__main__":
    asyncio.run(main())
