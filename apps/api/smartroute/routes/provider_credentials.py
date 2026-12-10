"""BYOK — workspace LLM provider credentials."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from smartroute.errors import AppError
from smartroute.lib.crypto import encrypt_secret
from smartroute.lib.secrets import is_real_secret
from smartroute.middleware.auth import AuthPayload, can_admin, load_workspace_role, require_auth
from smartroute.providers.factory import BYOK_PROVIDERS, create_provider, mask_key_prefix
from smartroute.providers.registry import provider_registry
from smartroute.routes.deps import get_repository

router = APIRouter(
    prefix="/workspaces/current/provider-credentials",
    tags=["provider-credentials"],
    dependencies=[Depends(require_auth), Depends(load_workspace_role)],
)


class UpsertProviderCredentialBody(BaseModel):
    provider: str
    api_key: str = Field(alias="apiKey", min_length=8)
    label: str | None = None

    model_config = {"populate_by_name": True}


def _serialize(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "provider": str(row.provider),
        "keyPrefix": str(row.key_prefix),
        "label": row.label,
        "createdById": str(row.created_by_id) if row.created_by_id else None,
        "lastValidatedAt": row.last_validated_at.isoformat() if row.last_validated_at else None,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("")
async def list_credentials(
    auth: Annotated[AuthPayload, Depends(require_auth)],
    repo=Depends(get_repository),
):
    rows = await repo.list_provider_credentials(auth.workspace_id)
    platform = {p.name for p in provider_registry.get_configured()}
    return {
        "success": True,
        "data": {
            "credentials": [_serialize(r) for r in rows],
            "byokProviders": sorted(BYOK_PROVIDERS),
            "platformConfigured": sorted(platform),
        },
    }


@router.put("")
async def upsert_credential(
    body: UpsertProviderCredentialBody,
    auth: Annotated[AuthPayload, Depends(require_auth)],
    _admin=Depends(can_admin),
    repo=Depends(get_repository),
):
    provider = body.provider.upper()
    if provider not in BYOK_PROVIDERS:
        raise AppError.bad_request(f"BYOK is not supported for {provider}")
    if not is_real_secret(body.api_key):
        raise AppError.bad_request("API key looks like a placeholder; paste a real key")

    # Fail fast if the key cannot construct a client
    client = create_provider(provider, api_key=body.api_key.strip())
    if not client.is_configured:
        raise AppError.bad_request(f"Could not configure {provider} with the provided key")

    row = await repo.upsert_provider_credential(
        {
            "workspace_id": auth.workspace_id,
            "provider": provider,
            "encrypted_api_key": encrypt_secret(body.api_key.strip()),
            "key_prefix": mask_key_prefix(body.api_key.strip()),
            "label": body.label,
            "created_by_id": auth.sub,
        }
    )
    return {"success": True, "data": _serialize(row)}


@router.delete("/{provider}", status_code=status.HTTP_200_OK)
async def delete_credential(
    provider: str,
    auth: Annotated[AuthPayload, Depends(require_auth)],
    _admin=Depends(can_admin),
    repo=Depends(get_repository),
):
    deleted = await repo.delete_provider_credential(auth.workspace_id, provider)
    if not deleted:
        raise AppError.not_found("Provider credential not found")
    return {"success": True, "data": {"message": f"Removed {provider.upper()} BYOK key"}}
