"""Email service configuration behavior (Mailhog vs production SMTP)."""

from __future__ import annotations

import pytest

from smartroute.services.email_service import EmailService


@pytest.mark.asyncio
async def test_is_configured_mailhog_without_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "smartroute.services.email_service.settings.SMTP_HOST",
        "localhost",
    )
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_PORT", 1025)
    monkeypatch.setattr(
        "smartroute.services.email_service.settings.EMAIL_FROM",
        "noreply@smartroute.dev",
    )
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_USER", None)
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_PASS", None)

    svc = EmailService()
    assert svc.is_configured is True


@pytest.mark.asyncio
async def test_send_skipped_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_HOST", None)
    monkeypatch.setattr("smartroute.services.email_service.settings.EMAIL_FROM", None)

    svc = EmailService()
    assert svc.is_configured is False
    assert await svc.send("a@b.com", "subj", "<p>hi</p>") is False


@pytest.mark.asyncio
async def test_send_mailhog_no_tls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "smartroute.services.email_service.settings.SMTP_HOST",
        "localhost",
    )
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_PORT", 1025)
    monkeypatch.setattr(
        "smartroute.services.email_service.settings.EMAIL_FROM",
        "noreply@smartroute.dev",
    )
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_USER", None)
    monkeypatch.setattr("smartroute.services.email_service.settings.SMTP_PASS", None)

    captured: dict = {}

    async def fake_send(message, **kwargs):  # noqa: ANN001
        captured["kwargs"] = kwargs
        captured["subject"] = message["Subject"]

    monkeypatch.setattr("smartroute.services.email_service.aiosmtplib.send", fake_send)

    svc = EmailService()
    ok = await svc.send("user@example.com", "Hello", "<p>body</p>")
    assert ok is True
    assert captured["subject"] == "Hello"
    assert captured["kwargs"]["hostname"] == "localhost"
    assert captured["kwargs"]["port"] == 1025
    assert "start_tls" not in captured["kwargs"]
    assert "use_tls" not in captured["kwargs"]
    assert "username" not in captured["kwargs"]
