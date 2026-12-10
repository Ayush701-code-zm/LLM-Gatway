'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Loader2, Play, Plus, RefreshCcw } from 'lucide-react';
import { useApi } from '@/hooks/useApi';
import { useAuthStore } from '@/store/auth';
import {
  API_URL,
  SmartRouteApiError,
  apiKeysApi,
  modelsApi,
  openaiCompatApi,
  type OpenAICompatMeta,
} from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

const PLAYGROUND_KEY_STORAGE = 'smartroute.playground.apiKey';

export default function PlaygroundPage() {
  const accessToken = useAuthStore((s) => s.accessToken);
  const keys = useApi(useCallback((t) => apiKeysApi.list(t), []));
  const models = useApi(useCallback((_t: string) => modelsApi.list(true), []));

  const [apiKey, setApiKey] = useState('');
  const [model, setModel] = useState('auto');
  const [systemPrompt, setSystemPrompt] = useState('');
  const [message, setMessage] = useState('Explain semantic caching in one sentence.');
  const [imageUrl, setImageUrl] = useState('');
  const [toolsJson, setToolsJson] = useState('');
  const [temperature, setTemperature] = useState(0.7);
  const [maxTokens, setMaxTokens] = useState(512);
  const [stream, setStream] = useState(true);
  const [creatingKey, setCreatingKey] = useState(false);
  const [running, setRunning] = useState(false);
  const [output, setOutput] = useState('');
  const [error, setError] = useState('');
  const [meta, setMeta] = useState<OpenAICompatMeta | null>(null);

  useEffect(() => {
    try {
      const stored = sessionStorage.getItem(PLAYGROUND_KEY_STORAGE);
      if (stored) setApiKey(stored);
    } catch {
      // ignore
    }
  }, []);

  const chatModels = useMemo(
    () => (models.data ?? []).filter((m) => !m.supportsEmbeddings && m.isEnabled),
    [models.data],
  );

  async function createPlaygroundKey() {
    if (!accessToken || creatingKey) return;
    setCreatingKey(true);
    setError('');
    try {
      const created = await apiKeysApi.create(accessToken, {
        name: 'Playground',
        scopes: ['chat:write', 'analytics:read'],
      });
      setApiKey(created.rawKey);
      try {
        sessionStorage.setItem(PLAYGROUND_KEY_STORAGE, created.rawKey);
      } catch {
        // ignore
      }
      keys.refetch();
    } catch (err) {
      setError(err instanceof SmartRouteApiError ? err.message : 'Failed to create API key');
    } finally {
      setCreatingKey(false);
    }
  }

  function persistKey(value: string) {
    setApiKey(value);
    try {
      if (value) sessionStorage.setItem(PLAYGROUND_KEY_STORAGE, value);
      else sessionStorage.removeItem(PLAYGROUND_KEY_STORAGE);
    } catch {
      // ignore
    }
  }

  async function runCompletion() {
    if (!apiKey.trim() || !message.trim() || running) return;
    setRunning(true);
    setError('');
    setOutput('');
    setMeta(null);

    let tools: Array<Record<string, unknown>> | undefined;
    if (toolsJson.trim()) {
      try {
        const parsed = JSON.parse(toolsJson) as unknown;
        if (!Array.isArray(parsed)) {
          setError('Tools must be a JSON array of OpenAI tool definitions');
          setRunning(false);
          return;
        }
        tools = parsed as Array<Record<string, unknown>>;
      } catch {
        setError('Invalid tools JSON');
        setRunning(false);
        return;
      }
    }

    const userContent = imageUrl.trim()
      ? [
          { type: 'text', text: message.trim() },
          { type: 'image_url', image_url: { url: imageUrl.trim() } },
        ]
      : message.trim();

    const messages = [
      ...(systemPrompt.trim()
        ? [{ role: 'system' as const, content: systemPrompt.trim() }]
        : []),
      { role: 'user' as const, content: userContent },
    ];

    const body = {
      model,
      messages,
      max_tokens: maxTokens,
      temperature,
      ...(tools ? { tools, tool_choice: 'auto' as const } : {}),
    };

    try {
      if (stream) {
        let assembled = '';
        let toolCallsJson = '';
        for await (const chunk of openaiCompatApi.chatCompletionsStream(apiKey.trim(), body)) {
          if (chunk.meta) setMeta(chunk.meta);
          if (chunk.error) {
            setError(chunk.error);
            break;
          }
          if (chunk.content) {
            assembled += chunk.content;
            setOutput(assembled + (toolCallsJson ? `\n\n[tool_calls]\n${toolCallsJson}` : ''));
          }
          if (chunk.toolCalls) {
            toolCallsJson = JSON.stringify(chunk.toolCalls, null, 2);
            setOutput((assembled || '(no text)') + `\n\n[tool_calls]\n${toolCallsJson}`);
          }
        }
      } else {
        const { data, meta: responseMeta } = await openaiCompatApi.chatCompletions(
          apiKey.trim(),
          body,
        );
        setMeta({
          ...responseMeta,
          model: responseMeta.model ?? data.model,
        });
        const choice = data.choices?.[0]?.message;
        const text = choice?.content ?? '';
        const toolCalls = (choice as { tool_calls?: unknown } | undefined)?.tool_calls;
        setOutput(
          toolCalls
            ? `${text || '(no text)'}\n\n[tool_calls]\n${JSON.stringify(toolCalls, null, 2)}`
            : text,
        );
      }
    } catch (err) {
      setError(err instanceof SmartRouteApiError ? err.message : 'Request failed');
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Playground</h1>
          <p className="mt-0.5 text-sm text-slate-400">
            Try SmartRoute via OpenAI-compatible <code className="text-slate-300">/v1/chat/completions</code>
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            keys.refetch();
            models.refetch();
          }}
          className="flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-400 transition-colors hover:border-slate-600 hover:text-white"
        >
          <RefreshCcw className="h-3 w-3" />
          Refresh
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
        <Card className="border-slate-800 bg-slate-900">
          <CardHeader className="pb-3">
            <CardTitle className="text-base text-white">Request</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">API key</label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => persistKey(e.target.value)}
                placeholder="sk-…"
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 font-mono text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={createPlaygroundKey}
                  disabled={creatingKey || !accessToken}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2 py-1 text-xs text-slate-300 hover:border-slate-500 hover:text-white disabled:opacity-50"
                >
                  {creatingKey ? <Loader2 className="h-3 w-3 animate-spin" /> : <Plus className="h-3 w-3" />}
                  Create Playground key
                </button>
                <Link href="/api-keys" className="text-xs text-blue-400 hover:text-blue-300">
                  Manage keys
                </Link>
              </div>
              {keys.data && keys.data.length > 0 && (
                <p className="mt-2 text-[11px] text-slate-500">
                  {keys.data.length} key{keys.data.length === 1 ? '' : 's'} in workspace — paste a raw key
                  (shown once at create/rotate).
                </p>
              )}
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">Model</label>
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              >
                <option value="auto">auto (routing)</option>
                {chatModels.map((m) => (
                  <option key={m.id} value={m.modelId}>
                    {m.provider}/{m.modelId}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-400">Temperature</label>
                <input
                  type="number"
                  min={0}
                  max={2}
                  step={0.1}
                  value={temperature}
                  onChange={(e) => setTemperature(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-400">Max tokens</label>
                <input
                  type="number"
                  min={1}
                  max={8192}
                  value={maxTokens}
                  onChange={(e) => setMaxTokens(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={stream}
                onChange={(e) => setStream(e.target.checked)}
                className="rounded border-slate-600 bg-slate-800"
              />
              Stream response
            </label>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">System prompt</label>
              <textarea
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
                rows={3}
                placeholder="Optional"
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">User message</label>
              <textarea
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={5}
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Image URL (vision)
              </label>
              <input
                type="url"
                value={imageUrl}
                onChange={(e) => setImageUrl(e.target.value)}
                placeholder="https://… (optional)"
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Tools JSON (function calling)
              </label>
              <textarea
                value={toolsJson}
                onChange={(e) => setToolsJson(e.target.value)}
                rows={6}
                placeholder='[{"type":"function","function":{"name":"get_weather","parameters":{"type":"object","properties":{"city":{"type":"string"}}}}}]'
                className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 font-mono text-xs text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
              />
              <p className="mt-1 text-[11px] text-slate-500">
                Routes to models with <code className="text-slate-400">supports_functions</code> /
                vision when set. OpenAI has full support; other providers flatten text.
              </p>
            </div>

            <button
              type="button"
              onClick={runCompletion}
              disabled={running || !apiKey.trim() || !message.trim()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              {running ? 'Running…' : 'Run'}
            </button>

            <p className="text-[11px] leading-relaxed text-slate-500">
              Endpoint: <code className="text-slate-400">{API_URL}/v1/chat/completions</code>
              <br />
              OpenAI SDKs: set <code className="text-slate-400">baseURL</code> to{' '}
              <code className="text-slate-400">{API_URL}/v1</code>
            </p>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card className="border-slate-800 bg-slate-900">
            <CardHeader className="pb-3">
              <CardTitle className="text-base text-white">Routing & cost</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {meta ? (
                <>
                  {meta.provider && <Badge variant="info">{meta.provider}</Badge>}
                  {meta.model && <Badge variant="muted">{meta.model}</Badge>}
                  {meta.routingStrategy && <Badge variant="muted">{meta.routingStrategy}</Badge>}
                  {meta.complexityLevel && <Badge variant="warning">{meta.complexityLevel}</Badge>}
                  {meta.cacheHit != null && (
                    <Badge variant={meta.cacheHit ? 'success' : 'muted'}>
                      cache {meta.cacheHit ? 'hit' : 'miss'}
                    </Badge>
                  )}
                  {meta.costActualUsd && (
                    <Badge variant="muted">cost ${Number(meta.costActualUsd).toFixed(6)}</Badge>
                  )}
                  {meta.costSavingsUsd && (
                    <Badge variant="success">saved ${Number(meta.costSavingsUsd).toFixed(6)}</Badge>
                  )}
                  {meta.requestId && (
                    <span className="w-full truncate font-mono text-[11px] text-slate-500">
                      {meta.requestId}
                    </span>
                  )}
                </>
              ) : (
                <p className="text-sm text-slate-500">Run a request to see provider, cache, and cost headers.</p>
              )}
            </CardContent>
          </Card>

          <Card className="min-h-[320px] border-slate-800 bg-slate-900">
            <CardHeader className="pb-3">
              <CardTitle className="text-base text-white">Response</CardTitle>
            </CardHeader>
            <CardContent>
              {error && (
                <div className="mb-3 rounded-lg border border-red-900/60 bg-red-950/40 px-3 py-2 text-sm text-red-300">
                  {error}
                </div>
              )}
              <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed text-slate-200">
                {output || (running ? '…' : 'Response will appear here.')}
              </pre>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
