"""Razorpay subscription webhook handlers."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from smartroute.config import settings
from smartroute.config.logger import logger
from smartroute.lib.sync_rate_limit import sync_rate_limit_record
from smartroute.models import Notification, Workspace
from smartroute.redis_client import get_redis

PlanTier = Literal["FREE", "PRO", "ENTERPRISE"]


def verify_signature(payload: bytes, signature: str | None) -> bool:
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def plan_from_plan_id(plan_id: str | None) -> PlanTier | None:
    if not plan_id:
        return None
    if plan_id == settings.RAZORPAY_PLAN_PRO:
        return "PRO"
    if plan_id == settings.RAZORPAY_PLAN_ENTERPRISE:
        return "ENTERPRISE"
    return None


def _notes(entity: dict[str, Any]) -> dict[str, Any]:
    notes = entity.get("notes") or {}
    return notes if isinstance(notes, dict) else {}


def _entity(event: dict[str, Any], key: str) -> dict[str, Any]:
    payload = event.get("payload") or {}
    wrapper = payload.get(key) or {}
    entity = wrapper.get("entity") if isinstance(wrapper, dict) else None
    return entity if isinstance(entity, dict) else {}


async def is_duplicate_event(event_id: str) -> bool:
    redis = get_redis()
    key = f"razorpay:event:{event_id}"
    inserted = await redis.set(key, b"1", ex=7 * 24 * 60 * 60, nx=True)
    return inserted is None


async def apply_workspace_plan(
    db: AsyncSession,
    workspace_id: str,
    plan: PlanTier,
    *,
    customer_id: str | None = None,
    subscription_id: str | None = None,
) -> None:
    result = await db.execute(select(Workspace).where(Workspace.id == workspace_id))
    workspace = result.scalar_one()
    workspace.plan = plan
    if customer_id:
        workspace.razorpay_customer_id = customer_id
    if subscription_id:
        workspace.razorpay_subscription_id = subscription_id
    await db.flush()
    await sync_rate_limit_record(db, workspace_id)


async def _workspace_id_for_customer(db: AsyncSession, customer_id: str | None) -> str | None:
    if not customer_id:
        return None
    result = await db.execute(
        select(Workspace.id).where(Workspace.razorpay_customer_id == customer_id)
    )
    return result.scalar_one_or_none()


def _workspace_uuid(value: object) -> str | None:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


async def handle_razorpay_event(db: AsyncSession, event: dict[str, Any], event_id: str) -> None:
    event_type = str(event.get("event") or "")
    if event_id and await is_duplicate_event(event_id):
        logger.info("razorpay_event_duplicate", event_id=event_id, type=event_type)
        return

    if event_type in ("subscription.activated", "subscription.charged", "subscription.authenticated"):
        entity = _entity(event, "subscription")
        notes = _notes(entity)
        workspace_id = _workspace_uuid(notes.get("workspaceId"))
        plan = notes.get("plan") or plan_from_plan_id(entity.get("plan_id"))
        if workspace_id and plan in ("PRO", "ENTERPRISE"):
            await apply_workspace_plan(
                db,
                str(workspace_id),
                plan,
                customer_id=entity.get("customer_id"),
                subscription_id=entity.get("id"),
            )
            logger.info("razorpay_subscription_active", workspace_id=workspace_id, plan=plan, type=event_type)
        return

    if event_type in ("subscription.cancelled", "subscription.completed", "subscription.halted"):
        entity = _entity(event, "subscription")
        notes = _notes(entity)
        workspace_id = _workspace_uuid(notes.get("workspaceId")) or await _workspace_id_for_customer(
            db, entity.get("customer_id")
        )
        if workspace_id:
            await apply_workspace_plan(db, str(workspace_id), "FREE", subscription_id=entity.get("id"))
            logger.info("razorpay_subscription_ended", workspace_id=workspace_id, type=event_type)
        return

    if event_type in ("payment_link.paid", "payment.captured"):
        link = _entity(event, "payment_link")
        payment = _entity(event, "payment")
        notes = _notes(link) or _notes(payment)
        workspace_id = _workspace_uuid(notes.get("workspaceId"))
        plan = notes.get("plan")
        if workspace_id and plan in ("PRO", "ENTERPRISE"):
            await apply_workspace_plan(
                db,
                workspace_id,
                plan,
                customer_id=payment.get("customer_id") or link.get("customer_id"),
            )
            logger.info("razorpay_payment_captured", workspace_id=workspace_id, plan=plan, type=event_type)
        return

    if event_type == "payment.failed":
        payment = _entity(event, "payment")
        notes = _notes(payment)
        workspace_id = _workspace_uuid(notes.get("workspaceId"))
        if not workspace_id:
            workspace_id = await _workspace_id_for_customer(db, payment.get("customer_id"))
        if workspace_id:
            db.add(
                Notification(
                    workspace_id=str(workspace_id),
                    type="BUDGET_CRITICAL",
                    title="Payment failed",
                    body="Your payment failed. You can try again from Billing.",
                    metadata_={"source": "razorpay", "eventId": event_id},
                )
            )
            logger.warning("razorpay_payment_failed", workspace_id=workspace_id)
        return

    logger.debug("razorpay_event_unhandled", type=event_type)
