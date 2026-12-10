# Bring Your Own Keys (BYOK)

Workspaces can store their own LLM provider API keys. When a BYOK key is present for a provider, SmartRoute uses it for that workspace instead of the platform `.env` key.

## Supported providers

`OPENAI`, `ANTHROPIC`, `GOOGLE`, `COHERE`, `MISTRAL`

Ollama does not use API keys (local `OLLAMA_BASE_URL`).

## API

| Method | Path | Role |
|--------|------|------|
| `GET` | `/api/v1/workspaces/current/provider-credentials` | Member |
| `PUT` | `/api/v1/workspaces/current/provider-credentials` | Admin/Owner |
| `DELETE` | `/api/v1/workspaces/current/provider-credentials/{provider}` | Admin/Owner |

### Save / rotate

```bash
curl -X PUT http://localhost:3001/api/v1/workspaces/current/provider-credentials \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"provider":"OPENAI","apiKey":"sk-proj-...","label":"Prod"}'
```

Keys are encrypted at rest with `API_KEY_ENCRYPTION_SECRET` (AES-256-GCM). List responses only show a masked `keyPrefix`.

## UI

**Providers** → *Bring your own keys (BYOK)* section.

## Routing behavior

1. Platform-configured providers (env) ∪ workspace BYOK providers
2. Intersect with workspace `allowedProviders` (if set)
3. On execute, decrypt BYOK key when present; otherwise use platform provider singleton
