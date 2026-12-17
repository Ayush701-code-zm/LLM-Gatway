"""Razorpay REST client (Subscriptions + Customers)."""

from __future__ import annotations

from typing import Any

import httpx

from smartroute.config import settings
from smartroute.errors import AppError

API_BASE = "https://api.razorpay.com"


def razorpay_configured() -> bool:
    return bool(
        settings.RAZORPAY_KEY_ID
        and settings.RAZORPAY_KEY_SECRET
        and settings.RAZORPAY_PLAN_PRO
    )


class RazorpayClient:
    def __init__(self) -> None:
        if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
            raise AppError.bad_request("Razorpay is not configured")
        self._auth = (settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)

    async def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(base_url=API_BASE, auth=self._auth, timeout=30.0) as client:
            response = await client.request(method, path, json=json)
        if response.status_code >= 400:
            detail = response.text[:500]
            raise AppError.bad_request(f"Razorpay error ({response.status_code}): {detail}")
        data = response.json()
        if not isinstance(data, dict):
            raise AppError.bad_request("Unexpected Razorpay response")
        return data

    async def create_customer(self, *, name: str, email: str, workspace_id: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/v1/customers",
            {
                "name": name,
                "email": email,
                "fail_existing": 0,
                "notes": {"workspaceId": workspace_id},
            },
        )

    async def create_payment_link(
        self,
        *,
        amount_paise: int,
        description: str,
        workspace_id: str,
        plan: str,
    ) -> dict[str, Any]:
        """One-time payment link. No subscription and no card mandate."""
        return await self._request(
            "POST",
            "/v1/payment_links",
            {
                "amount": amount_paise,
                "currency": "INR",
                "description": description,
                "reminder_enable": False,
                "notify": {"sms": False, "email": False},
                "notes": {"workspaceId": workspace_id, "plan": plan},
            },
        )

    async def create_subscription(
        self,
        *,
        plan_id: str,
        workspace_id: str,
        plan: str,
    ) -> dict[str, Any]:
        # Do not send customer_id. Razorpay's hosted page returns
        # "Hosted page is not available" when a customer is attached
        # before the payer authorizes the subscription.
        return await self._request(
            "POST",
            "/v1/subscriptions",
            {
                "plan_id": plan_id,
                "total_count": 120,
                "quantity": 1,
                "customer_notify": 0,
                "notes": {"workspaceId": workspace_id, "plan": plan},
            },
        )

    async def fetch_subscription(self, subscription_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v1/subscriptions/{subscription_id}")

    async def cancel_subscription(self, subscription_id: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/v1/subscriptions/{subscription_id}/cancel",
            {"cancel_at_cycle_end": 0},
        )
