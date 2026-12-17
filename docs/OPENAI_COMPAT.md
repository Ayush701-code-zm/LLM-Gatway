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

Native SmartRoute chat remains at `POST /api/v1/chat` and `POST /api/v1/chat/stream`. Native chat also accepts `messages`, `tools`, `toolChoice`, and `images`.

## Drop-in client examples

### Python (`openai` SDK)

```python
from openai import OpenAI

client = OpenAI(
    api_key="sk-YOUR_SMARTROUTE_KEY",
    base_url="http://localhost:3001/v1",
)

resp = client.chat.completions.create(
    model="auto",  # or a seeded model id e.g. gpt-4o-mini
    messages=[{"role": "user", "content": "What is 2+2?"}],
)
print(resp.choices[0].message.content)
```

### Tools (function calling)

```python
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "What's the weather in Paris?"}],
    tools=[{
        "type": "function",
        "function": {
            "name": "get_weather",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }],
    tool_choice="auto",
)
print(resp.choices[0].message.tool_calls)
```

### Vision (`image_url` content parts)

```python
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{
        "role": "user",
        "content": [
            {"type": "text", "text": "Describe this image"},
            {"type": "image_url", "image_url": {"url": "https://example.com/cat.png"}},
        ],
    }],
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
| `X-Tool-Calls` | `true` when the response includes tool calls |

## Routing & cache behavior

- Requests with `tools` only route to models with `supports_functions`.
- Multimodal / `image_url` content only routes to models with `supports_vision`.
- Semantic cache is skipped for tools and vision requests.
- **OpenAI**: full tools + vision passthrough.
- **Other providers**: text-only fallback (images noted as `[image attached]`); tools are not executed upstream.

## Playground

Dashboard → **Playground** (`/playground`) calls this same `/v1/chat/completions` path with a workspace API key. It supports optional image URL and tools JSON.

## Supported on both chat APIs

| Capability | Compat `/v1` | Native `/api/v1/chat` |
|------------|--------------|------------------------|
| Text chat | Yes | Yes |
| Streaming | Yes | Yes |
| Multi-turn `messages` | Yes | Yes |
| Tools / function calling | Yes (OpenAI full) | Yes |
| Vision `image_url` | Yes (OpenAI full) | Yes (`images[]` helper too) |
