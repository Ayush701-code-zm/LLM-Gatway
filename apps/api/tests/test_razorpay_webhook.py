"""Razorpay webhook signature checks."""

from __future__ import annotations

import hashlib
import hmac

from smartroute.lib.razorpay_webhook import plan_from_plan_id, verify_signature


def test_verify_signature_accepts_hmac(monkeypatch) -> None:
    monkeypatch.setattr("smartroute.lib.razorpay_webhook.settings.RAZORPAY_WEBHOOK_SECRET", "whsec_test")
    body = b'{"event":"subscription.activated"}'
    signature = hmac.new(b"whsec_test", body, hashlib.sha256).hexdigest()
    assert verify_signature(body, signature) is True
    assert verify_signature(body, "nope") is False
    assert verify_signature(body, None) is False


def test_plan_from_plan_id(monkeypatch) -> None:
    monkeypatch.setattr("smartroute.lib.razorpay_webhook.settings.RAZORPAY_PLAN_PRO", "plan_pro")
    monkeypatch.setattr("smartroute.lib.razorpay_webhook.settings.RAZORPAY_PLAN_ENTERPRISE", "plan_ent")
    assert plan_from_plan_id("plan_pro") == "PRO"
    assert plan_from_plan_id("plan_ent") == "ENTERPRISE"
    assert plan_from_plan_id("plan_other") is None
