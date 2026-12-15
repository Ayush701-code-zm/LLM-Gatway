# Virtual Keys & Per-Key Policy

SmartRoute API keys are **virtual keys**: each key can carry its own rate limits, spend cap, and model/provider allowlists on top of workspace defaults.

## Policy fields

| Field | Behavior |
|-------|----------|
| `allowedModels` | If non-empty, only these `model_id` values may be routed (also constrains `model` in the request) |
| `allowedProviders` | If non-empty, only these providers (`OPENAI`, `ANTHROPIC`, …) may be used |
| `rateLimitRpm` / `rateLimitTpm` | Per-key overrides (still subject to workspace plan limits) |
| `budgetLimitUsd` | Lifetime spend cap for the key (tracked in Redis) |
| `metadata` | Optional string map for tags (`{"env":"prod"}`) |

Empty allowlists mean **unrestricted**.

## API

```http
POST   /api/v1/api-keys
PATCH  /api/v1/api-keys/{id}
GET    /api/v1/api-keys
DELETE /api/v1/api-keys/{id}
POST   /api/v1/api-keys/{id}/rotate
```

Create example:

```bash
curl -X POST "$API_URL/api/v1/api-keys" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Search service",
    "allowedProviders": ["OPENAI", "OLLAMA"],
    "allowedModels": ["gpt-4o-mini", "llama3.2:3b"],
    "rateLimitRpm": 30,
    "budgetLimitUsd": 25
  }'
```

Patch clears numeric limits when you send the clear flags:

```json
{
  "clearBudgetLimit": true,
  "clearRateLimitRpm": true,
  "allowedProviders": []
}
```

## Enforcement

On each chat / `/v1/chat/completions` request:

1. Workspace RPM/RPD/TPM checked as usual
2. Per-key RPM/TPM checked when set
3. Per-key budget checked when set
4. Routing intersects workspace providers with key allowlists
5. Selected model must match the key allowlist (`KEY_POLICY_VIOLATED` / `BUDGET_EXCEEDED` / `RATE_LIMIT_EXCEEDED`)

Rotate preserves policy on the new key. Spend counters are per key id (rotation starts a fresh budget window).

## Dashboard

**API Keys** → create/edit policy (providers chips, models CSV, RPM/TPM, budget). Keys with a policy show a badge and summary under the name.
