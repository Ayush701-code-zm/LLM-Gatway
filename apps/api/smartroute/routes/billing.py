"""Billing routes — /api/v1/billing (Razorpay one-time payment links)."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from smartroute.config import settings
from smartroute.config.logger import logger
from smartroute.db import get_db
from smartroute.errors import AppError
from smartroute.lib.razorpay_client import RazorpayClient, razorpay_configured
from smartroute.lib.razorpay_webhook import handle_razorpay_event, verify_signature
from smartroute.lib.responses import success_response
from smartroute.middleware.auth import (
    AuthPayload,
    can_owner,
    get_auth_workspace_id,
    load_workspace_role,
    require_auth,
)
from smartroute.models import Workspace

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    plan: Literal["PRO", "ENTERPRISE"]


def _ok(data: object, status_code: int = status.HTTP_200_OK) -> Response:
    return success_response(data, status_code=status_code)


_PLAN_PAISE = {"PRO": 4900, "ENTERPRISE": 49900}


@router.get("/plans")
async def list_plans():
    return _ok(
        [
            {"id": "FREE", "name": "Free", "priceInr": 0, "limits": {"rpm": 10, "apiKeys": 2, "members": 1}},
            {"id": "PRO", "name": "Pro", "priceInr": 49, "limits": {"rpm": 60, "apiKeys": 20, "members": 10}},
            {"id": "ENTERPRISE", "name": "Enterprise", "priceInr": 499, "limits": {"rpm": 1000, "apiKeys": -1, "members": -1}},
        ]
    )


@router.get("/status", dependencies=[Depends(require_auth), Depends(load_workspace_role)])
async def billing_status(
    user: Annotated[AuthPayload, Depends(require_auth)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Workspace.plan, Workspace.razorpay_customer_id).where(Workspace.id == user.workspace_id)
    )
    row = result.one()
    return _ok(
        {
            "currentPlan": row.plan,
            "razorpayConfigured": razorpay_configured(),
            "hasBillingAccount": bool(row.razorpay_customer_id),
        }
    )


@router.post("/checkout", dependencies=[Depends(require_auth), Depends(load_workspace_role), Depends(can_owner)])
async def create_checkout(
    body: CheckoutRequest,
    user: Annotated[AuthPayload, Depends(require_auth)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    workspace_id = get_auth_workspace_id(user)
    amount = _PLAN_PAISE.get(body.plan)
    if not amount:
        raise AppError.bad_request(f"No price configured for {body.plan}")

    workspace = await db.get(Workspace, workspace_id)
    if not workspace:
        raise AppError.not_found("Workspace not found")

    link = await RazorpayClient().create_payment_link(
        amount_paise=amount,
        description=f"SmartRoute {body.plan.title()} — one-time",
        workspace_id=workspace_id,
        plan=body.plan,
    )
    short_url = link.get("short_url")
    if not short_url:
        raise AppError.bad_request("Razorpay did not return a checkout link")
    return _ok({"url": short_url, "sessionId": link["id"]})


@router.post("/portal", dependencies=[Depends(require_auth), Depends(load_workspace_role), Depends(can_owner)])
async def create_portal(
    user: Annotated[AuthPayload, Depends(require_auth)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    workspace_id = get_auth_workspace_id(user)
    workspace = await db.get(Workspace, workspace_id)
    if not workspace or not workspace.razorpay_subscription_id:
        raise AppError.bad_request("No billing account found. Complete checkout first.")

    subscription = await RazorpayClient().fetch_subscription(workspace.razorpay_subscription_id)
    short_url = subscription.get("short_url")
    if not short_url:
        raise AppError.bad_request("No Razorpay payment link for this subscription")
    return _ok({"url": short_url})


@router.post("/webhook")
async def razorpay_webhook(request: Request, db: Annotated[AsyncSession, Depends(get_db)]):
    if not settings.RAZORPAY_WEBHOOK_SECRET:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": {"message": "Razorpay webhook not configured"}},
        )

    payload = await request.body()
    signature = request.headers.get("x-razorpay-signature")
    if not verify_signature(payload, signature):
        return JSONResponse(status_code=400, content={"success": False, "error": {"message": "Invalid signature"}})

    try:
        event = json.loads(payload)
    except json.JSONDecodeError:
        return JSONResponse(status_code=400, content={"success": False, "error": {"message": "Invalid JSON"}})

    event_id = request.headers.get("x-razorpay-event-id") or ""
    if not event_id:
        entity_id = ""
        try:
            entity_id = next(iter((event.get("payload") or {}).values())).get("entity", {}).get("id", "")
        except (StopIteration, AttributeError):
            entity_id = ""
        event_id = f"{event.get('event')}:{entity_id}:{event.get('created_at')}"

    try:
        await handle_razorpay_event(db, event, event_id)
        return JSONResponse(status_code=200, content={"received": True})
    except Exception as exc:
        logger.error("razorpay_webhook_error", err=str(exc))
        return JSONResponse(status_code=400, content={"success": False, "error": {"message": str(exc)}})
