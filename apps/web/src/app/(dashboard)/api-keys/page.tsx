'use client';

import { useState, useCallback } from 'react';
import {
  Plus,
  Copy,
  RotateCcw,
  Trash2,
  Key,
  AlertTriangle,
  Check,
  X,
  Loader2,
  Pencil,
  Shield,
} from 'lucide-react';
import { useApi, useMutation } from '@/hooks/useApi';
import {
  apiKeysApi,
  type ApiKeyPolicyInput,
  type ApiKeyRecord,
  type CreatedApiKey,
} from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { EmptyState } from '@/components/ui/empty-state';
import { relativeTime } from '@/lib/utils';

const PROVIDERS = ['OPENAI', 'ANTHROPIC', 'GOOGLE', 'OLLAMA', 'COHERE', 'MISTRAL'] as const;

type PolicyFormState = {
  name: string;
  rateLimitRpm: string;
  rateLimitTpm: string;
  budgetLimitUsd: string;
  allowedModels: string;
  allowedProviders: string[];
};

function emptyForm(name = ''): PolicyFormState {
  return {
    name,
    rateLimitRpm: '',
    rateLimitTpm: '',
    budgetLimitUsd: '',
    allowedModels: '',
    allowedProviders: [],
  };
}

function formFromKey(key: ApiKeyRecord): PolicyFormState {
  return {
    name: key.name,
    rateLimitRpm: key.rateLimitRpm != null ? String(key.rateLimitRpm) : '',
    rateLimitTpm: key.rateLimitTpm != null ? String(key.rateLimitTpm) : '',
    budgetLimitUsd: key.budgetLimitUsd != null ? String(key.budgetLimitUsd) : '',
    allowedModels: (key.allowedModels ?? []).join(', '),
    allowedProviders: [...(key.allowedProviders ?? [])],
  };
}

function formToPayload(form: PolicyFormState, *, isPatch: boolean): ApiKeyPolicyInput & { name: string } {
  const models = form.allowedModels
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const payload: ApiKeyPolicyInput & { name: string } = {
    name: form.name.trim(),
    allowedModels: models,
    allowedProviders: form.allowedProviders,
  };
  if (form.rateLimitRpm.trim()) payload.rateLimitRpm = Number(form.rateLimitRpm);
  else if (isPatch) payload.clearRateLimitRpm = true;
  if (form.rateLimitTpm.trim()) payload.rateLimitTpm = Number(form.rateLimitTpm);
  else if (isPatch) payload.clearRateLimitTpm = true;
  if (form.budgetLimitUsd.trim()) payload.budgetLimitUsd = Number(form.budgetLimitUsd);
  else if (isPatch) payload.clearBudgetLimit = true;
  return payload;
}

function hasPolicy(key: ApiKeyRecord): boolean {
  return Boolean(
    key.rateLimitRpm ||
      key.rateLimitTpm ||
      key.budgetLimitUsd ||
      (key.allowedModels && key.allowedModels.length) ||
      (key.allowedProviders && key.allowedProviders.length),
  );
}

function NewKeyBanner({ apiKey, onDismiss }: { apiKey: CreatedApiKey; onDismiss: () => void }) {
  const [copied, setCopied] = useState(false);

  function copy() {
    navigator.clipboard.writeText(apiKey.rawKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="rounded-xl border border-emerald-800/50 bg-emerald-950/30 p-4">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-2 text-emerald-400">
          <Check className="h-4 w-4" />
          <span className="text-sm font-medium">API key created — save it now!</span>
        </div>
        <button type="button" onClick={onDismiss} className="text-slate-500 hover:text-white">
          <X className="h-4 w-4" />
        </button>
      </div>
      <p className="mt-1 text-xs text-slate-400">
        This key will never be shown again. Copy it to a secure location.
      </p>
      <div className="mt-3 flex items-center gap-2">
        <code className="flex-1 break-all rounded-lg bg-slate-900 px-3 py-2 font-mono text-xs text-emerald-300">
          {apiKey.rawKey}
        </code>
        <button
          type="button"
          onClick={copy}
          className="flex-shrink-0 rounded-lg border border-slate-700 p-2 text-slate-400 transition-colors hover:border-slate-500 hover:text-white"
        >
          {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
        </button>
      </div>
    </div>
  );
}

function PolicyFields({
  form,
  setForm,
}: {
  form: PolicyFormState;
  setForm: (next: PolicyFormState) => void;
}) {
  return (
    <div className="space-y-4">
      <div>
        <label className="mb-1.5 block text-sm font-medium text-slate-300">Key name</label>
        <input
          autoFocus
          required
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          placeholder="e.g. Production Backend"
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
        />
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/40 p-3">
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
          <Shield className="h-3.5 w-3.5" />
          Virtual key policy
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="mb-1 block text-xs text-slate-400">RPM limit</label>
            <input
              type="number"
              min={1}
              value={form.rateLimitRpm}
              onChange={(e) => setForm({ ...form, rateLimitRpm: e.target.value })}
              placeholder="Workspace default"
              className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">TPM limit</label>
            <input
              type="number"
              min={1}
              value={form.rateLimitTpm}
              onChange={(e) => setForm({ ...form, rateLimitTpm: e.target.value })}
              placeholder="Workspace default"
              className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>
        <div className="mt-3">
          <label className="mb-1 block text-xs text-slate-400">Budget cap (USD)</label>
          <input
            type="number"
            min={0}
            step={0.01}
            value={form.budgetLimitUsd}
            onChange={(e) => setForm({ ...form, budgetLimitUsd: e.target.value })}
            placeholder="Unlimited"
            className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div className="mt-3">
          <label className="mb-1 block text-xs text-slate-400">Allowed models</label>
          <input
            value={form.allowedModels}
            onChange={(e) => setForm({ ...form, allowedModels: e.target.value })}
            placeholder="gpt-4o-mini, llama3.2:3b (empty = all)"
            className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div className="mt-3">
          <label className="mb-1.5 block text-xs text-slate-400">Allowed providers</label>
          <div className="flex flex-wrap gap-2">
            {PROVIDERS.map((p) => {
              const on = form.allowedProviders.includes(p);
              return (
                <button
                  key={p}
                  type="button"
                  onClick={() =>
                    setForm({
                      ...form,
                      allowedProviders: on
                        ? form.allowedProviders.filter((x) => x !== p)
                        : [...form.allowedProviders, p],
                    })
                  }
                  className={`rounded-md border px-2 py-1 text-[11px] ${
                    on
                      ? 'border-blue-500 bg-blue-950/40 text-blue-300'
                      : 'border-slate-700 text-slate-400 hover:border-slate-500'
                  }`}
                >
                  {p}
                </button>
              );
            })}
          </div>
          <p className="mt-1.5 text-[11px] text-slate-500">Leave none selected to allow all providers.</p>
        </div>
      </div>
    </div>
  );
}

function KeyFormModal({
  title,
  initial,
  submitLabel,
  onClose,
  onSubmit,
}: {
  title: string;
  initial: PolicyFormState;
  submitLabel: string;
  onClose: () => void;
  onSubmit: (form: PolicyFormState) => Promise<void>;
}) {
  const [form, setForm] = useState(initial);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.name.trim()) return;
    setLoading(true);
    try {
      await onSubmit(form);
      onClose();
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
      <div
        className="relative max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl"
        data-testid="api-key-create-modal"
      >
        <h3 className="text-lg font-semibold text-white">{title}</h3>
        <p className="mt-1 text-sm text-slate-400">
          Attach rate, spend, and model/provider allowlists to this key.
        </p>
        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <PolicyFields form={form} setForm={setForm} />
          <div className="flex justify-end gap-3">
            <Button variant="ghost" type="button" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={loading}>
              {submitLabel}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

function ConfirmModal({
  title,
  message,
  confirmLabel,
  danger,
  loading,
  onConfirm,
  onCancel,
}: {
  title: string;
  message: string;
  confirmLabel: string;
  danger?: boolean;
  loading: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onCancel} />
      <div className="relative w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl">
        <div className="flex items-start gap-3">
          <AlertTriangle className={`h-5 w-5 flex-shrink-0 ${danger ? 'text-red-400' : 'text-yellow-400'}`} />
          <div>
            <h3 className="font-semibold text-white">{title}</h3>
            <p className="mt-1 text-sm text-slate-400">{message}</p>
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-3">
          <Button variant="ghost" onClick={onCancel} disabled={loading}>
            Cancel
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm} loading={loading}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}

function KeyRow({
  apiKey,
  onRevoke,
  onRotate,
  onEdit,
}: {
  apiKey: ApiKeyRecord;
  onRevoke: (id: string) => void;
  onRotate: (id: string) => void;
  onEdit: (key: ApiKeyRecord) => void;
}) {
  return (
    <tr className="border-b border-slate-800/50 transition-colors hover:bg-slate-800/20">
      <td className="px-5 py-4">
        <div className="flex items-center gap-2">
          <Key className="h-3.5 w-3.5 text-slate-500" />
          <span className="font-medium text-white">{apiKey.name}</span>
          {hasPolicy(apiKey) && (
            <Badge variant="info">
              <span className="inline-flex items-center gap-1">
                <Shield className="h-3 w-3" />
                policy
              </span>
            </Badge>
          )}
        </div>
        <p className="mt-0.5 font-mono text-xs text-slate-500">{apiKey.maskedKey}</p>
        {hasPolicy(apiKey) && (
          <p className="mt-1 text-[11px] text-slate-500">
            {apiKey.allowedProviders?.length ? `providers: ${apiKey.allowedProviders.join(', ')}` : null}
            {apiKey.allowedModels?.length
              ? `${apiKey.allowedProviders?.length ? ' · ' : ''}models: ${apiKey.allowedModels.join(', ')}`
              : null}
            {apiKey.budgetLimitUsd != null
              ? ` · budget $${apiKey.budgetLimitUsd.toFixed(2)} (spent $${(apiKey.spendUsd ?? 0).toFixed(4)})`
              : null}
            {apiKey.rateLimitRpm ? ` · ${apiKey.rateLimitRpm} rpm` : null}
          </p>
        )}
      </td>
      <td className="px-5 py-4">
        <Badge variant={apiKey.status === 'ACTIVE' ? 'success' : 'danger'}>
          {apiKey.status.toLowerCase()}
        </Badge>
      </td>
      <td className="px-5 py-4 text-xs text-slate-400">
        {apiKey.lastUsedAt ? relativeTime(apiKey.lastUsedAt) : 'Never'}
      </td>
      <td className="px-5 py-4 text-xs text-white">
        {Number(apiKey.requestCount).toLocaleString()}
      </td>
      <td className="px-5 py-4 text-xs text-slate-400">
        {apiKey.expiresAt ? new Date(apiKey.expiresAt).toLocaleDateString() : 'Never'}
      </td>
      <td className="px-5 py-4 text-xs text-slate-500">{relativeTime(apiKey.createdAt)}</td>
      <td className="px-5 py-4">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onEdit(apiKey)}
            title="Edit policy"
            className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-800 hover:text-blue-400"
          >
            <Pencil className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => onRotate(apiKey.id)}
            title="Rotate key"
            className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-800 hover:text-yellow-400"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => onRevoke(apiKey.id)}
            title="Revoke key"
            className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-800 hover:text-red-400"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </td>
    </tr>
  );
}

export default function ApiKeysPage() {
  const keys = useApi(useCallback((t) => apiKeysApi.list(t), []));

  const [showCreate, setShowCreate] = useState(false);
  const [editKey, setEditKey] = useState<ApiKeyRecord | null>(null);
  const [newKey, setNewKey] = useState<CreatedApiKey | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<string | null>(null);
  const [rotateTarget, setRotateTarget] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const createMutation = useMutation(
    useCallback(
      (t: string, data: ApiKeyPolicyInput & { name: string }) => apiKeysApi.create(t, data),
      [],
    ),
  );
  const patchMutation = useMutation(
    useCallback(
      (t: string, args: { id: string; data: ApiKeyPolicyInput }) =>
        apiKeysApi.patch(t, args.id, args.data),
      [],
    ),
  );
  const revokeMutation = useMutation(
    useCallback((t: string, id: string) => apiKeysApi.revoke(t, id), []),
  );
  const rotateMutation = useMutation(
    useCallback((t: string, id: string) => apiKeysApi.rotate(t, id), []),
  );

  async function handleCreate(form: PolicyFormState) {
    const result = await createMutation.mutate(formToPayload(form, isPatch: false));
    if (result) {
      setNewKey(result as CreatedApiKey);
      keys.refetch();
    }
  }

  async function handlePatch(form: PolicyFormState) {
    if (!editKey) return;
    await patchMutation.mutate({ id: editKey.id, data: formToPayload(form, isPatch: true) });
    keys.refetch();
  }

  async function handleRevoke() {
    if (!revokeTarget) return;
    setActionLoading(true);
    await revokeMutation.mutate(revokeTarget);
    setRevokeTarget(null);
    setActionLoading(false);
    keys.refetch();
  }

  async function handleRotate() {
    if (!rotateTarget) return;
    setActionLoading(true);
    const result = await rotateMutation.mutate(rotateTarget);
    if (result) setNewKey(result as CreatedApiKey);
    setRotateTarget(null);
    setActionLoading(false);
    keys.refetch();
  }

  return (
    <>
      {showCreate && (
        <KeyFormModal
          title="Create virtual API key"
          initial={emptyForm()}
          submitLabel="Create key"
          onClose={() => setShowCreate(false)}
          onSubmit={handleCreate}
        />
      )}
      {editKey && (
        <KeyFormModal
          title="Edit key policy"
          initial={formFromKey(editKey)}
          submitLabel="Save policy"
          onClose={() => setEditKey(null)}
          onSubmit={handlePatch}
        />
      )}
      {revokeTarget && (
        <ConfirmModal
          title="Revoke API key?"
          message="This action is permanent. Any applications using this key will immediately lose access."
          confirmLabel="Revoke key"
          danger
          loading={actionLoading}
          onConfirm={handleRevoke}
          onCancel={() => setRevokeTarget(null)}
        />
      )}
      {rotateTarget && (
        <ConfirmModal
          title="Rotate API key?"
          message="A new key will be created with the same policy and this one will be revoked."
          confirmLabel="Rotate key"
          loading={actionLoading}
          onConfirm={handleRotate}
          onCancel={() => setRotateTarget(null)}
        />
      )}

      <div className="space-y-5">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-white">API Keys</h1>
            <p className="mt-0.5 text-sm text-slate-400">
              Virtual keys with optional rate, spend, and model/provider policies
            </p>
          </div>
          <Button
            onClick={() => setShowCreate(true)}
            leftIcon={<Plus className="h-4 w-4" />}
            data-testid="api-keys-create-button"
          >
            Create key
          </Button>
        </div>

        {newKey && <NewKeyBanner apiKey={newKey} onDismiss={() => setNewKey(null)} />}

        <Card>
          {keys.loading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 className="h-6 w-6 animate-spin text-blue-500" />
            </div>
          ) : !keys.data?.length ? (
            <CardContent>
              <EmptyState
                icon={<Key className="h-6 w-6" />}
                title="No API keys yet"
                description="Create a virtual key to authenticate gateway requests with optional policy"
                action={
                  <Button onClick={() => setShowCreate(true)} leftIcon={<Plus className="h-4 w-4" />}>
                    Create API key
                  </Button>
                }
              />
            </CardContent>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-slate-800">
                    {['Name', 'Status', 'Last Used', 'Requests', 'Expires', 'Created', ''].map((h) => (
                      <th
                        key={h || 'actions'}
                        className="px-5 py-3 text-left text-xs font-medium uppercase tracking-wider text-slate-500"
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {keys.data.map((key) => (
                    <KeyRow
                      key={key.id}
                      apiKey={key}
                      onRevoke={setRevokeTarget}
                      onRotate={setRotateTarget}
                      onEdit={setEditKey}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <p className="text-xs font-semibold text-slate-400">Using your API key</p>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-300">
            {`curl -X POST http://localhost:3001/v1/chat/completions \\
  -H "Authorization: Bearer sk-your-key-here" \\
  -H "Content-Type: application/json" \\
  -d '{"model":"auto","messages":[{"role":"user","content":"Hello"}]}'`}
          </pre>
        </div>
      </div>
    </>
  );
}
