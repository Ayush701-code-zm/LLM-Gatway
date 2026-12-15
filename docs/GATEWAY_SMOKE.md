# Full Gateway Smoke (`test-gateway.sh`)

This guide covers the **full LLM gateway pipeline** smoke test — login, API key creation, real chat request, semantic cache verification, SSE streaming, and analytics.

For CI-safe smoke without LLM keys, use [`test-gateway-ci.sh`](../scripts/test-gateway-ci.sh) instead.

## What it tests

| Step | Endpoint | Requires LLM keys? |
|------|----------|-------------------|
| 1 | `GET /health` | No |
| 2 | `POST /auth/login` | No (seed user) |
| 3 | `POST /api-keys` | No |
| 4 | `POST /chat` | **Yes** (cloud key **or** local Ollama) |
| 5 | Duplicate `POST /chat` (cache) | OpenAI embeddings **or** Ollama `nomic-embed-text` |
| 6 | `POST /chat/stream` (SSE) | Same as step 4 |
| 7 | `POST /v1/chat/completions` | Same as step 4 (OpenAI-compatible) |
| 7b | `POST /v1/chat/completions` tools + `image_url` | OpenAI (or other `supports_functions` + `supports_vision` model); otherwise skips with capability miss |
| 7c | Virtual key with impossible model allowlist | Expects policy block (`KEY_POLICY_VIOLATED`) |
| 8 | `GET /analytics/overview` | No |

See also [`VIRTUAL_KEYS.md`](./VIRTUAL_KEYS.md).

See also [`OPENAI_COMPAT.md`](./OPENAI_COMPAT.md) for SDK `baseURL` swap, tools, and vision.

## Prerequisites

1. Infra + API: `make infra && make api-install && make migrate && make seed && make dev`
2. At least one LLM backend:

**Option A — Local Ollama (no cloud keys):**

```bash
# Chat + local semantic-cache embeddings
ollama pull llama3.2:3b
ollama pull nomic-embed-text
# OLLAMA_BASE_URL=http://localhost:11434  (default)
```

Placeholder cloud keys in `.env` (`sk-...`, `AIza...`) are ignored so routing prefers Ollama. With no OpenAI key, semantic cache uses Ollama `nomic-embed-text` (padded to 1536-d).

**Option B — Cloud provider:**

```bash
OPENAI_API_KEY=sk-proj-...          # real key, not sk-...
ANTHROPIC_API_KEY=sk-ant-api03-...
GOOGLE_GENERATIVE_AI_API_KEY=AIza...
```

For semantic cache step (5): OpenAI embeddings when `OPENAI_API_KEY` is set; otherwise Ollama `nomic-embed-text`.

## Local run

```bash
make test-gateway
# Or: API_URL=http://localhost:3001 ./scripts/test-gateway.sh
```

Expected output ends with `All tests passed! ✅` and prints request ID, provider, cost, and cache hit status.

## CI (optional, manual)

The workflow [`.github/workflows/gateway-smoke.yml`](../.github/workflows/gateway-smoke.yml) runs on **workflow_dispatch** when repo secrets are configured:

| Secret | Purpose |
|--------|---------|
| `OPENAI_API_KEY` | Chat + embeddings (recommended) |
| `ANTHROPIC_API_KEY` | Alternative chat provider |
| `GOOGLE_GENERATIVE_AI_API_KEY` | Alternative chat provider |

Trigger: **Actions → Gateway Smoke (LLM) → Run workflow**

The job starts Postgres + Redis, migrates, seeds, starts the API, and runs `test-gateway.sh`.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Login failed | Run `make seed`; use `admin@smartroute.dev` / `admin123` |
| Chat returns 502/503 | No valid LLM key or provider outage |
| Cache always misses | Pull `nomic-embed-text` (Ollama) or set `OPENAI_API_KEY` |
| `curl: (7) Failed to connect` | API not running on `API_URL` |

## Related

- [`scripts/gateway-smoke-ci.sh`](../scripts/gateway-smoke-ci.sh) — no LLM keys
- [`scripts/test-gateway-ci.sh`](../scripts/test-gateway-ci.sh) — API key + chat auth only
- [`docs/DEPLOYMENT.md`](./DEPLOYMENT.md) — production deploy
- [`docs/PRODUCTION_CUTOVER.md`](./PRODUCTION_CUTOVER.md) — go-live checklist
