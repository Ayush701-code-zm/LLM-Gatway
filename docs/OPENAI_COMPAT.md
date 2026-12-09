# OpenAI-compatible Chat Completions

SmartRoute exposes an OpenAI-shaped chat endpoint so existing clients can point at the gateway with a base URL swap.

## Endpoint

```
POST /v1/chat/completions
```

Auth (same as native gateway chat):

- `Authorization: Bearer sk-…`
- or `X-API-Key: sk-…`

Requires scope `chat:write`.

Native SmartRoute chat remains at `POST /api/v1/chat` and `POST /api/v1/chat/stream`.

## Drop-in client examples

### Python (`openai` SDK)

```python
from openai import OpenAI

client = OpenAI(
    api_key="sk-YOUR_SMARTROUTE_KEY",
    base_url="http://localhost:3001/v1",
)

resp = client.chat.completions.create(
    model="auto",  # or a seeded model id e.g. llama3.2:3b
    messages=[{"role": "user", "content": "What is 2+2?"}],
)
print(resp.choices[0].message.content)
```

### JavaScript / TypeScript

```ts
import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: 'sk-YOUR_SMARTROUTE_KEY',
  baseURL: 'http://localhost:3001/v1',
});

const resp = await client.chat.completions.create({
  model: 'auto',
  messages: [{ role: 'user', content: 'Hello!' }],
  stream: true,
});

for await (const chunk of resp) {
  process.stdout.write(chunk.choices[0]?.delta?.content ?? '');
}
```

## SmartRoute response headers

OpenAI clients ignore these; dashboards and curl can use them:

| Header | Meaning |
|--------|---------|
| `X-Request-ID` | Gateway request id |
| `X-Trace-ID` | Trace id |
| `X-Provider` | Provider used |
| `X-Model` | Model used |
| `X-Cache-Hit` | `true` / `false` |
| `X-Cost-Actual-USD` | Actual cost |
| `X-Cost-Savings-USD` | Estimated savings |
| `X-Routing-Strategy` | Routing strategy |
| `X-Complexity-Level` | Complexity bucket |

## Playground

Dashboard → **Playground** (`/playground`) calls this same `/v1/chat/completions` path with a workspace API key.

## Limits (v1)

- Text chat only (no tools / vision yet)
- Multi-turn messages are flattened into a transcript for the internal gateway `ChatRequest`
