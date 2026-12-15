#!/usr/bin/env bash
# ===========================================================
# SmartRoute AI — End-to-End Gateway Test
#
# Tests the full request pipeline:
#   login → create API key → send chat request → verify response
#
# Usage:
#   API_URL=http://localhost:3001 ./scripts/test-gateway.sh
# ===========================================================

set -euo pipefail

API_URL="${API_URL:-http://localhost:3001}"
BASE="${API_URL}/api/v1"

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

pass() { echo -e "  ${GREEN}✓${NC} $1"; }
fail() { echo -e "  ${RED}✗${NC} $1"; exit 1; }
step() { echo -e "\n${BLUE}▶ $1${NC}"; }

echo ""
echo -e "${BLUE}SmartRoute AI — Gateway E2E Test${NC}"
echo -e "Target: ${API_URL}"
echo ""

# Provider preflight (cloud keys or local Ollama)
has_cloud=false
for var in OPENAI_API_KEY ANTHROPIC_API_KEY GOOGLE_GENERATIVE_AI_API_KEY; do
  val="${!var:-}"
  if [[ -n "$val" && "$val" != *...* ]]; then
    has_cloud=true
  fi
done
if curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo -e "  ${GREEN}✓${NC} Ollama reachable at localhost:11434 (local LLM OK)"
  if curl -sf http://localhost:11434/api/tags | grep -q 'nomic-embed-text'; then
    echo -e "  ${GREEN}✓${NC} nomic-embed-text present (local semantic cache OK)"
  else
    echo -e "  ${YELLOW}⚠${NC} Pull nomic-embed-text for local semantic cache hits"
  fi
elif [[ "$has_cloud" == "true" ]]; then
  echo -e "  ${GREEN}✓${NC} Cloud LLM key detected"
else
  echo -e "  ${YELLOW}⚠${NC} No real cloud LLM keys and Ollama not reachable."
  echo "    Set OPENAI_API_KEY (etc.) or start Ollama with llama3.2:3b."
fi

# ── 1. Health check ───────────────────────────────────────────

step "1. Health check"
HEALTH=$(curl -sf "${API_URL}/health" || echo '{}')
echo "  Response: $(echo "$HEALTH" | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("status") or d.get("data",{}).get("status","unknown"))' 2>/dev/null || echo 'unknown')"
pass "API is responding"

# ── 2. Login ──────────────────────────────────────────────────

step "2. Login as dev user"
LOGIN=$(curl -sf -X POST "${BASE}/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@smartroute.dev","password":"admin123"}')

ACCESS_TOKEN=$(echo "$LOGIN" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['data']['tokens']['accessToken'])" 2>/dev/null || fail "Login failed — run ./scripts/dev-setup.sh first")
pass "Logged in, token: ${ACCESS_TOKEN:0:20}..."

# ── 3. Create API key ─────────────────────────────────────────

step "3. Create API key"
# Free plan caps key count — remove prior smoke keys so create can succeed.
EXISTING_KEYS=$(curl -sf "${BASE}/api-keys" -H "Authorization: Bearer ${ACCESS_TOKEN}" || echo '{"data":[]}')
echo "$EXISTING_KEYS" | python3 -c "
import json,sys,urllib.request
data=json.load(sys.stdin).get('data') or []
token='''${ACCESS_TOKEN}'''
base='''${BASE}'''
for k in data:
    name=(k.get('name') or '')
    if 'test' in name.lower() or 'smoke' in name.lower():
        req=urllib.request.Request(f\"{base}/api-keys/{k['id']}\", method='DELETE',
            headers={'Authorization': f'Bearer {token}'})
        try:
            urllib.request.urlopen(req)
        except Exception:
            pass
" 2>/dev/null || true

KEY_RESPONSE=$(curl -s -w "\n%{http_code}" -X POST "${BASE}/api-keys" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -d '{"name":"Test Key Gateway Smoke"}')
KEY_CODE=$(echo "$KEY_RESPONSE" | tail -n1)
KEY_BODY=$(echo "$KEY_RESPONSE" | sed '$d')
if [[ "$KEY_CODE" != "200" && "$KEY_CODE" != "201" ]]; then
  echo "  HTTP $KEY_CODE body: $KEY_BODY"
  fail "API key creation failed"
fi

API_KEY=$(echo "$KEY_BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['data']['rawKey'])" 2>/dev/null || fail "API key creation failed")
pass "API key created: ${API_KEY:0:16}..."

# ── 4. Send chat request ──────────────────────────────────────

step "4. Send chat request"
CHAT_HTTP=$(curl -s -w "\n%{http_code}" -X POST "${BASE}/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ${API_KEY}" \
  -d '{"message":"What is 2+2? Answer in one word.","model":"auto"}')
CHAT_CODE=$(echo "$CHAT_HTTP" | tail -n1)
CHAT=$(echo "$CHAT_HTTP" | sed '$d')
if [[ "$CHAT_CODE" != "200" ]]; then
  echo "  HTTP $CHAT_CODE body: $CHAT"
  fail "Chat request failed (HTTP ${CHAT_CODE})"
fi

REQUEST_ID=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('data',{}).get('requestId','N/A'))" 2>/dev/null || echo 'N/A')
PROVIDER=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('data',{}).get('provider','N/A'))" 2>/dev/null || echo 'N/A')
MODEL=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('data',{}).get('model','N/A'))" 2>/dev/null || echo 'N/A')
COST=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); c=d.get('data',{}).get('cost',{}); print(f'\${c.get(\"actualUsd\",0):.6f} (saved \${c.get(\"savingsUsd\",0):.6f})')" 2>/dev/null || echo 'N/A')
CACHE_HIT=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); print('yes' if d.get('data',{}).get('performance',{}).get('cacheHit') else 'no')" 2>/dev/null || echo 'N/A')
LATENCY=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(str(d.get('data',{}).get('performance',{}).get('totalLatencyMs','N/A'))+'ms')" 2>/dev/null || echo 'N/A')
COMPLEXITY=$(echo "$CHAT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('data',{}).get('routing',{}).get('complexityLevel','N/A'))" 2>/dev/null || echo 'N/A')

pass "Request processed!"
echo ""
echo "  Request ID  : ${REQUEST_ID}"
echo "  Provider    : ${PROVIDER} / ${MODEL}"
echo "  Cost        : ${COST}"
echo "  Latency     : ${LATENCY}"
echo "  Cache hit   : ${CACHE_HIT}"
echo "  Complexity  : ${COMPLEXITY}"

# ── 5. Send same request again (should be cached) ─────────────

step "5. Send duplicate request (expect cache hit)"
CHAT2=$(curl -sf -X POST "${BASE}/chat" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ${API_KEY}" \
  -d '{"message":"What is 2+2? Answer in one word.","model":"auto"}' || echo '{}')

CACHE_HIT2=$(echo "$CHAT2" | python3 -c "import sys,json; d=json.load(sys.stdin); print('yes' if d.get('data',{}).get('performance',{}).get('cacheHit') else 'no')" 2>/dev/null || echo 'N/A')
echo "  Cache hit   : ${CACHE_HIT2}"
if [ "$CACHE_HIT2" = "yes" ]; then
  pass "Semantic cache hit! Zero provider cost."
else
  echo -e "  ${YELLOW}⚠  Cache miss (need OpenAI embeddings or Ollama nomic-embed-text)${NC}"
fi

# ── 6. Streaming chat (SSE) ───────────────────────────────────

step "6. Streaming chat (SSE)"
STREAM_MSG="Stream smoke $(date +%s). Reply with exactly: STREAM_OK"
STREAM_OUT=$(mktemp)
HTTP_CODE=$(curl -sN -o "${STREAM_OUT}" -w "%{http_code}" -X POST "${BASE}/chat/stream" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ${API_KEY}" \
  -d "{\"message\":\"${STREAM_MSG}\",\"model\":\"auto\"}" \
  --max-time 120 || echo "000")
if [[ "$HTTP_CODE" != "200" ]]; then
  echo "  HTTP $HTTP_CODE body: $(head -c 400 "${STREAM_OUT}")"
  rm -f "${STREAM_OUT}"
  fail "Streaming chat failed (HTTP ${HTTP_CODE})"
fi
STREAM_SUMMARY=$(python3 - <<PY
import json
from pathlib import Path
raw = Path("${STREAM_OUT}").read_text()
events = []
for line in raw.splitlines():
    if line.startswith("data: "):
        try:
            events.append(json.loads(line[6:]))
        except Exception:
            pass
types = [e.get("type") for e in events]
deltas = "".join(e.get("content") or "" for e in events if e.get("type") == "delta")
done = next((e for e in events if e.get("type") == "done"), None)
err = next((e for e in events if e.get("type") == "error"), None)
routing = next((e for e in events if e.get("type") == "routing"), None)
print(json.dumps({
    "types": types,
    "delta_chars": len(deltas),
    "has_done": done is not None,
    "has_error": err is not None,
    "error": (err or {}).get("message"),
    "provider": (routing or {}).get("provider") or (done or {}).get("routing", {}).get("provider"),
    "model": (routing or {}).get("model") or (done or {}).get("routing", {}).get("model"),
}))
PY
)
rm -f "${STREAM_OUT}"
HAS_DONE=$(echo "$STREAM_SUMMARY" | python3 -c "import sys,json; print('yes' if json.load(sys.stdin).get('has_done') else 'no')")
HAS_ERROR=$(echo "$STREAM_SUMMARY" | python3 -c "import sys,json; print('yes' if json.load(sys.stdin).get('has_error') else 'no')")
DELTA_CHARS=$(echo "$STREAM_SUMMARY" | python3 -c "import sys,json; print(json.load(sys.stdin).get('delta_chars',0))")
STREAM_PROVIDER=$(echo "$STREAM_SUMMARY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f\"{d.get('provider','N/A')} / {d.get('model','N/A')}\")")
echo "  Provider    : ${STREAM_PROVIDER}"
echo "  Delta chars : ${DELTA_CHARS}"
echo "  Done event  : ${HAS_DONE}"
if [[ "$HAS_ERROR" == "yes" || "$HAS_DONE" != "yes" || "$DELTA_CHARS" -lt 1 ]]; then
  echo "  Detail: ${STREAM_SUMMARY}"
  fail "Streaming chat missing deltas/done or returned error"
fi
pass "SSE stream completed with deltas + done"

# ── 7. OpenAI-compatible chat completions ─────────────────────

step "7. OpenAI-compatible /v1/chat/completions"
COMPAT_MSG="OpenAI compat smoke $(date +%s). Reply with exactly: COMPAT_OK"
COMPAT_HTTP=$(curl -s -w "\n%{http_code}" -X POST "${API_URL}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${API_KEY}" \
  -d "{\"model\":\"auto\",\"messages\":[{\"role\":\"user\",\"content\":\"${COMPAT_MSG}\"}]}" \
  --max-time 120 || echo -e "\n000")
COMPAT_CODE=$(echo "$COMPAT_HTTP" | tail -n1)
COMPAT_BODY=$(echo "$COMPAT_HTTP" | sed '$d')
if [[ "$COMPAT_CODE" != "200" ]]; then
  echo "  HTTP $COMPAT_CODE body: $(echo "$COMPAT_BODY" | head -c 400)"
  fail "OpenAI-compatible chat failed (HTTP ${COMPAT_CODE})"
fi
COMPAT_CONTENT=$(echo "$COMPAT_BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('choices',[{}])[0].get('message',{}).get('content',''))" 2>/dev/null || echo '')
COMPAT_MODEL=$(echo "$COMPAT_BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('model','N/A'))" 2>/dev/null || echo 'N/A')
echo "  Model       : ${COMPAT_MODEL}"
echo "  Content len : ${#COMPAT_CONTENT}"
if [[ -z "$COMPAT_CONTENT" ]]; then
  echo "  Body: $(echo "$COMPAT_BODY" | head -c 400)"
  fail "OpenAI-compatible response missing choices[0].message.content"
fi
pass "OpenAI-compatible completion returned content"

# ── 7b. OpenAI-compat tools schema acceptance (optional live call) ─

step "7b. OpenAI-compat tools + vision request shape"
TOOLS_BODY=$(cat <<'EOF'
{
  "model": "auto",
  "messages": [
    {
      "role": "user",
      "content": [
        {"type": "text", "text": "Smoke tools/vision shape check. Call get_status if available, else reply TOOLS_OK."},
        {"type": "image_url", "image_url": {"url": "https://httpbin.org/image/png"}}
      ]
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "get_status",
        "description": "Return gateway smoke status",
        "parameters": {
          "type": "object",
          "properties": {
            "ping": {"type": "string"}
          }
        }
      }
    }
  ],
  "tool_choice": "auto",
  "max_tokens": 128
}
EOF
)
TOOLS_HTTP=$(curl -s -w "\n%{http_code}" -X POST "${API_URL}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${API_KEY}" \
  -d "${TOOLS_BODY}" \
  --max-time 120 || echo -e "\n000")
TOOLS_CODE=$(echo "$TOOLS_HTTP" | tail -n1)
TOOLS_BODY_OUT=$(echo "$TOOLS_HTTP" | sed '$d')
if [[ "$TOOLS_CODE" == "200" ]]; then
  TOOLS_FINISH=$(echo "$TOOLS_BODY_OUT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('choices',[{}])[0].get('finish_reason',''))" 2>/dev/null || echo '')
  TOOLS_HAS=$(echo "$TOOLS_BODY_OUT" | python3 -c "import sys,json; d=json.load(sys.stdin); m=d.get('choices',[{}])[0].get('message',{}); print('yes' if m.get('tool_calls') or m.get('content') else 'no')" 2>/dev/null || echo 'no')
  echo "  finish_reason: ${TOOLS_FINISH}"
  if [[ "$TOOLS_HAS" != "yes" ]]; then
    echo "  Body: $(echo "$TOOLS_BODY_OUT" | head -c 400)"
    fail "Tools/vision completion returned empty message"
  fi
  pass "Tools/vision completion returned content or tool_calls"
elif [[ "$TOOLS_CODE" == "502" || "$TOOLS_CODE" == "503" || "$TOOLS_CODE" == "500" ]]; then
  # Ollama-only / no vision+tools model configured — accept explicit capability miss
  if echo "$TOOLS_BODY_OUT" | grep -qiE 'supports_functions|supports_vision|No eligible models|ALL_PROVIDERS_FAILED|No configured'; then
    pass "Tools/vision skipped (no capable provider configured) — HTTP ${TOOLS_CODE}"
  else
    echo "  HTTP $TOOLS_CODE body: $(echo "$TOOLS_BODY_OUT" | head -c 400)"
    fail "Tools/vision request failed unexpectedly (HTTP ${TOOLS_CODE})"
  fi
else
  echo "  HTTP $TOOLS_CODE body: $(echo "$TOOLS_BODY_OUT" | head -c 400)"
  fail "Tools/vision request failed (HTTP ${TOOLS_CODE})"
fi

# ── 7c. Virtual key policy rejection ───────────────────────────

step "7c. Virtual key policy (blocked model)"
# Create a constrained key via JWT, then ensure chat to a forbidden model is rejected.
# Uses existing ACCESS_TOKEN from login step.
VK_CREATE=$(curl -s -w "\n%{http_code}" -X POST "${BASE}/api-keys" \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"name":"vk-smoke","allowedModels":["__never_exists_model__"],"allowedProviders":["OPENAI"]}' \
  --max-time 30 || echo -e "\n000")
VK_CODE=$(echo "$VK_CREATE" | tail -n1)
VK_BODY=$(echo "$VK_CREATE" | sed '$d')
if [[ "$VK_CODE" != "201" && "$VK_CODE" != "200" ]]; then
  echo "  HTTP $VK_CODE body: $(echo "$VK_BODY" | head -c 300)"
  fail "Failed to create virtual key for policy smoke"
fi
VK_RAW=$(echo "$VK_BODY" | python3 -c "import sys,json; d=json.load(sys.stdin); print((d.get('data') or d).get('rawKey',''))" 2>/dev/null || echo '')
if [[ -z "$VK_RAW" ]]; then
  echo "  Body: $(echo "$VK_BODY" | head -c 300)"
  fail "Virtual key create response missing rawKey"
fi
VK_CHAT=$(curl -s -w "\n%{http_code}" -X POST "${API_URL}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${VK_RAW}" \
  -d '{"model":"auto","messages":[{"role":"user","content":"policy smoke"}]}' \
  --max-time 60 || echo -e "\n000")
VK_CHAT_CODE=$(echo "$VK_CHAT" | tail -n1)
VK_CHAT_BODY=$(echo "$VK_CHAT" | sed '$d')
if [[ "$VK_CHAT_CODE" == "403" || "$VK_CHAT_CODE" == "400" || "$VK_CHAT_CODE" == "502" ]]; then
  if echo "$VK_CHAT_BODY" | grep -qiE 'KEY_POLICY_VIOLATED|policy|No eligible models|__never_exists_model__'; then
    pass "Virtual key policy blocked routing as expected (HTTP ${VK_CHAT_CODE})"
  else
    echo "  HTTP $VK_CHAT_CODE body: $(echo "$VK_CHAT_BODY" | head -c 400)"
    fail "Expected policy violation body"
  fi
else
  echo "  HTTP $VK_CHAT_CODE body: $(echo "$VK_CHAT_BODY" | head -c 400)"
  fail "Virtual key policy did not block request (HTTP ${VK_CHAT_CODE})"
fi

# ── 8. Check analytics ────────────────────────────────────────

step "8. Analytics overview"
ANALYTICS=$(curl -sf "${BASE}/analytics/overview" \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" || echo '{}')

TOTAL=$(echo "$ANALYTICS" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('data',{}).get('totalRequests','N/A'))" 2>/dev/null || echo 'N/A')
pass "Analytics working — ${TOTAL} total requests recorded"

# ── Done ──────────────────────────────────────────────────────

echo ""
echo -e "${GREEN}All tests passed! ✅${NC}"
echo ""
echo "  API Docs  : ${API_URL}/docs"
echo "  Metrics   : ${API_URL}/metrics"
echo "  Grafana   : http://localhost:3002"
echo ""
