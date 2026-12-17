# Where things live

SmartRoute as it stands: gateway, dashboard, and the developer surfaces below. Each one has a home in the API, the UI, and a doc.

| Capability | API | Dashboard | Doc |
|---|---|---|---|
| Native chat | `POST /api/v1/chat`, `POST /api/v1/chat/stream` | — | [curl-cheatsheet.md](./curl-cheatsheet.md) |
| OpenAI-compatible chat | `POST /v1/chat/completions` | Playground | [OPENAI_COMPAT.md](./OPENAI_COMPAT.md) |
| Bring your own provider keys | `PUT /api/v1/workspaces/current/provider-credentials` | Providers | [BYOK.md](./BYOK.md) |
| Virtual keys and policy | `POST` / `PATCH /api/v1/api-keys` | API Keys | [VIRTUAL_KEYS.md](./VIRTUAL_KEYS.md) |
| Routing, cache, budgets, reliability | enforced on every chat call | Dashboard, Analytics, Cache, Reliability, Cost Explorer | [README](../README.md) |
| Run and deploy | `make setup`, `make dev`, `make test-gateway` | — | [GATEWAY_SMOKE.md](./GATEWAY_SMOKE.md), [DEPLOYMENT.md](./DEPLOYMENT.md) |

Seed login after `make seed`: `admin@smartroute.dev` / `admin123`.
