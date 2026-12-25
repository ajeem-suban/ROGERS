import React, { useCallback, useEffect, useState } from 'react';
import {
  Cloud,
  Plus,
  KeyRound,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Trash2,
  Edit3,
  ShieldCheck,
  Clock,
  ExternalLink,
} from 'lucide-react';
import {
  addCredential,
  deleteCredential,
  getSupportedProviders,
  listCredentialModels,
  listCredentials,
  testCredential,
  updateCredential,
} from '../api/rogers';
import {
  CredentialMetadata,
  CredentialTestResponse,
  ProviderCapabilityInfo,
  SupportedProvider,
  UserProfilePublic,
  WorkspaceId,
} from '../types';
import { StatusBadge } from './ui/CommandPrimitives';

interface OnlineProviderPanelProps {
  user?: UserProfilePublic | null;
  onOpenGoogleAuth?: () => void;
  onNavigateWorkspace?: (ws: WorkspaceId) => void;
  onSelectModelForProvider?: (providerId: string, modelId: string) => void;
}

const DEFAULT_PROVIDER_LIST: ProviderCapabilityInfo[] = [
  {
    id: 'gemini',
    display_name: 'Google Gemini',
    requires_account_id: false,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: 'gemini-2.5-flash',
    required_fields: ['api_key'],
    optional_fields: ['project_id'],
  },
  {
    id: 'groq',
    display_name: 'Groq',
    requires_account_id: false,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: 'llama-3.1-8b-instant',
    required_fields: ['api_key'],
    optional_fields: [],
  },
  {
    id: 'openrouter',
    display_name: 'OpenRouter',
    requires_account_id: false,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: 'openai/gpt-4o-mini',
    required_fields: ['api_key'],
    optional_fields: ['site_url', 'app_name'],
  },
  {
    id: 'cloudflare',
    display_name: 'Cloudflare Workers AI',
    requires_account_id: true,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: '@cf/meta/llama-3.1-8b-instruct',
    required_fields: ['api_key', 'account_id'],
    optional_fields: ['region'],
  },
];

export const OnlineProviderPanel: React.FC<OnlineProviderPanelProps> = ({
  user,
  onOpenGoogleAuth,
  onNavigateWorkspace,
  onSelectModelForProvider,
}) => {
  const [providers, setProviders] = useState<ProviderCapabilityInfo[]>(DEFAULT_PROVIDER_LIST);
  const [credentials, setCredentials] = useState<CredentialMetadata[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showAddForm, setShowAddForm] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Add form state
  const [newProvider, setNewProvider] = useState<SupportedProvider>('gemini');
  const [newLabel, setNewLabel] = useState('');
  const [newApiKey, setNewApiKey] = useState('');
  const [newAccountId, setNewAccountId] = useState('');
  const [newOptionalFields, setNewOptionalFields] = useState<Record<string, string>>({});

  // Edit / replace state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editLabel, setEditLabel] = useState('');
  const [editApiKey, setEditApiKey] = useState('');
  const [editAccountId, setEditAccountId] = useState('');

  // Live model discovery & test state
  const [discoveredModels, setDiscoveredModels] = useState<
    Record<string, { models: string[]; loading?: boolean; error?: string | null }>
  >({});
  const [selectedModels, setSelectedModels] = useState<Record<string, string>>({});
  const [testResults, setTestResults] = useState<Record<string, CredentialTestResponse>>({});

  const loadVault = useCallback(async () => {
    setLoading(true);
    try {
      const capList = await getSupportedProviders().catch(() => DEFAULT_PROVIDER_LIST);
      if (Array.isArray(capList) && capList.length > 0) {
        setProviders(capList);
      }
      if (user) {
        const creds = await listCredentials();
        setCredentials(creds);
      } else {
        setCredentials([]);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to load configured cloud providers.');
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void loadVault();
  }, [loadVault]);

  const activeProviderCap = providers.find((p) => p.id === newProvider) || DEFAULT_PROVIDER_LIST[0];

  const handleSaveNew = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);

    if (!newLabel.trim()) {
      setErrorMsg('Please enter a friendly connection name.');
      return;
    }
    if (!newApiKey.trim()) {
      setErrorMsg('API key is required.');
      return;
    }
    if (activeProviderCap.requires_account_id && !newAccountId.trim()) {
      setErrorMsg(`${activeProviderCap.display_name} requires an Account ID.`);
      return;
    }

    const cleanOptional: Record<string, string> = {};
    Object.entries(newOptionalFields).forEach(([k, v]) => {
      if (v.trim()) cleanOptional[k] = v.trim();
    });

    setBusy(true);
    try {
      const created = await addCredential(
        newProvider,
        newLabel.trim(),
        newApiKey.trim(),
        activeProviderCap.requires_account_id ? newAccountId.trim() : undefined,
        Object.keys(cleanOptional).length > 0 ? cleanOptional : undefined
      );
      setCredentials((prev) => [created, ...prev]);
      setNewLabel('');
      setNewApiKey('');
      setNewAccountId('');
      setNewOptionalFields({});
      setShowAddForm(false);
      setStatusMsg(`Saved encrypted provider '${created.label}' (${created.provider}) to API Key Vault.`);
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to save encrypted provider credential.');
    } finally {
      setBusy(false);
    }
  };

  const handleTest = async (cred: CredentialMetadata, verifyModel: boolean) => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    const chosenModel = verifyModel ? (selectedModels[cred.id] || '').trim() : '';
    try {
      const res = await testCredential(
        cred.id,
        verifyModel
          ? { verify_model: true, ...(chosenModel ? { model: chosenModel } : {}) }
          : undefined
      );
      setTestResults((prev) => ({ ...prev, [cred.id]: res }));
      if (res.verification_status === 'accepted') {
        setStatusMsg(`${cred.label}: ${res.message}`);
      } else if (res.verification_status === 'rejected') {
        setErrorMsg(`${cred.label}: ${res.message}`);
      } else {
        setStatusMsg(`${cred.label}: ${res.message}`);
      }
      if (user) {
        const fresh = await listCredentials().catch(() => null);
        if (fresh) setCredentials(fresh);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || `Failed to verify ${cred.label}.`);
    } finally {
      setBusy(false);
    }
  };

  const handleLoadModels = async (cred: CredentialMetadata) => {
    setDiscoveredModels((prev) => ({
      ...prev,
      [cred.id]: { models: prev[cred.id]?.models || [], loading: true, error: null },
    }));
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await listCredentialModels(cred.id);
      const list = res.models || [];
      setDiscoveredModels((prev) => ({
        ...prev,
        [cred.id]: { models: list, loading: false, error: res.error || null },
      }));
      if (list.length > 0) {
        const nextModel = selectedModels[cred.id] && list.includes(selectedModels[cred.id])
          ? selectedModels[cred.id]
          : list[0];
        setSelectedModels((prev) => ({ ...prev, [cred.id]: nextModel }));
        onSelectModelForProvider?.(cred.provider, nextModel);
      }
      if (res.error) {
        setErrorMsg(`${cred.label}: ${res.error}`);
      } else {
        setStatusMsg(`${cred.label}: loaded ${list.length} available model(s).`);
      }
    } catch (err: any) {
      setDiscoveredModels((prev) => ({
        ...prev,
        [cred.id]: { models: [], loading: false, error: err?.message || 'Model discovery failed.' },
      }));
      setErrorMsg(err?.message || `Failed to load models for ${cred.label}.`);
    }
  };

  const handleUpdate = async (cred: CredentialMetadata) => {
    if (!editLabel.trim() && !editApiKey.trim() && !editAccountId.trim()) {
      setErrorMsg('Provide a new name, API key, or Account ID to update.');
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await updateCredential(cred.id, {
        label: editLabel.trim() || undefined,
        api_key: editApiKey.trim() || undefined,
        account_id: editAccountId.trim() || undefined,
      });
      setCredentials((prev) => prev.map((c) => (c.id === cred.id ? updated : c)));
      setEditingId(null);
      setEditLabel('');
      setEditApiKey('');
      setEditAccountId('');
      setStatusMsg(`Updated encrypted credential '${updated.label}'.`);
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to update credential.');
    } finally {
      setBusy(false);
    }
  };

  const handleRemove = async (cred: CredentialMetadata) => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await deleteCredential(cred.id);
      setCredentials((prev) => prev.filter((c) => c.id !== cred.id));
      setStatusMsg(`Removed credential '${cred.label}' from encrypted API Key Vault.`);
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to remove credential.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-4 rounded-xl border border-blue-500/30 bg-blue-50/40 dark:bg-blue-950/20 space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-slate-100">
            <Cloud className="w-4 h-4 text-blue-600 dark:text-blue-400" />
            <span>Online AI Provider Configuration</span>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300">
            Powered by your existing encrypted AES-256-GCM API Key Vault. Supports Gemini, Groq, OpenRouter, Cloudflare Workers AI, and more — no Ollama dependency or silent local fallback.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {user && (
            <button
              type="button"
              onClick={() => {
                setShowAddForm((v) => !v);
                setErrorMsg(null);
                setStatusMsg(null);
              }}
              className="px-3 py-1.5 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{showAddForm ? 'Close Form' : 'Add AI Provider'}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => void loadVault()}
            disabled={loading || busy}
            className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1"
          >
            <RefreshCw className="w-3 h-3" />
            <span>Refresh</span>
          </button>
          {onNavigateWorkspace && (
            <>
              <button
                type="button"
                onClick={() => onNavigateWorkspace('ai_verification')}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1"
              >
                <ShieldCheck className="w-3 h-3 text-blue-600" />
                <span>AI Verification</span>
              </button>
              <button
                type="button"
                onClick={() => onNavigateWorkspace('settings')}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1"
              >
                <ExternalLink className="w-3 h-3" />
                <span>API Key Vault</span>
              </button>
            </>
          )}
        </div>
      </div>

      {/* Feedback */}
      {statusMsg && (
        <div className="p-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="p-2.5 rounded-lg bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-800 text-red-900 dark:text-red-200 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Auth Gate */}
      {!user ? (
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="space-y-0.5">
            <div className="font-bold text-slate-900 dark:text-slate-100">
              Sign in to configure encrypted cloud provider credentials
            </div>
            <div className="text-slate-600 dark:text-slate-400">
              Cloud API keys are stored per user in the existing encrypted API Key Vault — never in browser storage or source code.
            </div>
          </div>
          {onOpenGoogleAuth && (
            <button
              type="button"
              onClick={onOpenGoogleAuth}
              className="px-3.5 py-2 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold"
            >
              Sign in with Google
            </button>
          )}
        </div>
      ) : (
        <>
          {/* Add AI Provider Form */}
          {showAddForm && (
            <form
              onSubmit={handleSaveNew}
              className="p-4 rounded-xl bg-white dark:bg-slate-900/70 border border-slate-200 dark:border-slate-700 space-y-3"
            >
              <div className="text-xs font-bold uppercase tracking-wider text-blue-700 dark:text-blue-400">
                Add Cloud AI Provider (Encrypted AES-256-GCM)
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Provider *
                  </label>
                  <select
                    aria-label="Cloud AI Provider"
                    value={newProvider}
                    onChange={(e) => {
                      setNewProvider(e.target.value as SupportedProvider);
                      setNewOptionalFields({});
                    }}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
                  >
                    {providers.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.display_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    Connection Name *
                  </label>
                  <input
                    type="text"
                    aria-label="Connection Name"
                    value={newLabel}
                    onChange={(e) => setNewLabel(e.target.value)}
                    placeholder={`e.g. Primary ${activeProviderCap.display_name}`}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    {activeProviderCap.id === 'cloudflare' ? 'API Token *' : 'API Key *'}
                  </label>
                  <input
                    type="password"
                    aria-label="Provider API Key"
                    autoComplete="new-password"
                    value={newApiKey}
                    onChange={(e) => setNewApiKey(e.target.value)}
                    placeholder="Stored encrypted at rest"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono"
                  />
                </div>
              </div>

              {activeProviderCap.requires_account_id && (
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-400 mb-1">
                    {activeProviderCap.display_name} Account ID *
                  </label>
                  <input
                    type="password"
                    aria-label="Cloudflare Account ID"
                    autoComplete="off"
                    value={newAccountId}
                    onChange={(e) => setNewAccountId(e.target.value)}
                    placeholder="Required for Cloudflare Workers AI"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono"
                  />
                </div>
              )}

              {activeProviderCap.optional_fields.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {activeProviderCap.optional_fields.map((fk) => (
                    <input
                      key={fk}
                      type="text"
                      value={newOptionalFields[fk] || ''}
                      onChange={(e) =>
                        setNewOptionalFields((prev) => ({ ...prev, [fk]: e.target.value }))
                      }
                      placeholder={`${fk.replace(/_/g, ' ')} (optional)`}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono"
                    />
                  ))}
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5"
                >
                  <KeyRound className="w-3.5 h-3.5" />
                  <span>Save Credential</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowAddForm(false)}
                  className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-semibold"
                >
                  Cancel
                </button>
              </div>
            </form>
          )}

          {/* Configured Providers List */}
          <div className="space-y-2">
            <div className="text-[11px] font-mono font-semibold uppercase tracking-wider text-slate-500">
              Configured Cloud Providers ({credentials.length})
            </div>

            {credentials.length === 0 ? (
              <div className="p-4 rounded-xl bg-white/80 dark:bg-slate-900/50 border border-dashed border-slate-300 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-400">
                No cloud AI providers configured yet. Click <strong>Add AI Provider</strong> to store encrypted credentials for Gemini, Groq, OpenRouter, or Cloudflare Workers AI.
              </div>
            ) : (
              credentials.map((cred) => {
                const liveRes = testResults[cred.id];
                const status = liveRes?.verification_status || cred.last_verification_status;
                const diag = liveRes?.diagnostic_code || cred.last_diagnostic_code;
                const respMs = liveRes?.response_time_ms ?? cred.last_response_time_ms;
                const msg = liveRes?.message || cred.last_verification_message;
                const disc = discoveredModels[cred.id];
                const supportsDiscovery = cred.provider === 'groq' || cred.provider === 'gemini';

                return (
                  <div
                    key={cred.id}
                    className="p-3.5 rounded-xl bg-white dark:bg-slate-900/70 border border-slate-200 dark:border-slate-700 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2.5">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-bold text-xs">{cred.label}</span>
                          <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-blue-600/10 text-blue-700 dark:text-blue-400 border border-blue-500/20">
                            {cred.provider}
                          </span>
                          <StatusBadge
                            tone={
                              status === 'accepted'
                                ? 'green'
                                : status === 'rejected'
                                ? 'red'
                                : status === 'unknown'
                                ? 'amber'
                                : 'neutral'
                            }
                          >
                            <span>{(diag || status || 'unverified').replace(/_/g, ' ')}</span>
                          </StatusBadge>
                        </div>
                        <div className="text-[11px] font-mono text-slate-500 flex flex-wrap items-center gap-2.5">
                          <span>{cred.masked_key}</span>
                          <span>v{cred.key_version}</span>
                          {typeof respMs === 'number' && (
                            <span className="inline-flex items-center gap-1">
                              <Clock className="w-3 h-3" />
                              {respMs} ms
                            </span>
                          )}
                        </div>
                        {msg && (
                          <div className="text-[11px] font-mono text-slate-600 dark:text-slate-400 break-words">
                            {msg}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {supportsDiscovery && (
                          <>
                            <button
                              type="button"
                              disabled={busy || disc?.loading}
                              onClick={() => void handleLoadModels(cred)}
                              className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold"
                            >
                              {disc?.loading ? 'Loading...' : 'Load Models'}
                            </button>
                            {(disc?.models?.length || 0) > 0 && (
                              <select
                                aria-label={`Select model for ${cred.label}`}
                                value={selectedModels[cred.id] || ''}
                                onChange={(e) => {
                                  const m = e.target.value;
                                  setSelectedModels((prev) => ({ ...prev, [cred.id]: m }));
                                  onSelectModelForProvider?.(cred.provider, m);
                                }}
                                className="px-2 py-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono max-w-[200px]"
                              >
                                {disc!.models.map((m) => (
                                  <option key={m} value={m}>
                                    {m}
                                  </option>
                                ))}
                              </select>
                            )}
                          </>
                        )}
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleTest(cred, false)}
                          className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold"
                        >
                          Test Connection
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleTest(cred, true)}
                          className="px-2.5 py-1 rounded-lg bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-xs font-semibold"
                        >
                          Test Model
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(editingId === cred.id ? null : cred.id);
                            setEditLabel(cred.label);
                            setEditApiKey('');
                            setEditAccountId('');
                          }}
                          className="px-2 py-1 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold inline-flex items-center gap-1"
                        >
                          <Edit3 className="w-3 h-3" />
                          <span>Edit</span>
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleRemove(cred)}
                          className="px-2 py-1 rounded-lg text-red-700 hover:bg-red-50 dark:hover:bg-red-950/40 text-xs font-semibold inline-flex items-center gap-1"
                        >
                          <Trash2 className="w-3 h-3" />
                          <span>Remove</span>
                        </button>
                      </div>
                    </div>

                    {editingId === cred.id && (
                      <div className="pt-2 border-t border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <input
                          type="text"
                          aria-label={`Edit name for ${cred.label}`}
                          value={editLabel}
                          onChange={(e) => setEditLabel(e.target.value)}
                          placeholder="Updated connection name"
                          className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
                        />
                        <input
                          type="password"
                          aria-label={`Edit API key for ${cred.label}`}
                          autoComplete="new-password"
                          value={editApiKey}
                          onChange={(e) => setEditApiKey(e.target.value)}
                          placeholder="Replacement API key (optional)"
                          className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono"
                        />
                        {cred.provider === 'cloudflare' && (
                          <input
                            type="password"
                            autoComplete="off"
                            value={editAccountId}
                            onChange={(e) => setEditAccountId(e.target.value)}
                            placeholder="Replacement Account ID (optional)"
                            className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono sm:col-span-2"
                          />
                        )}
                        <div className="sm:col-span-2 flex gap-2">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleUpdate(cred)}
                            className="px-3 py-1 rounded-lg bg-blue-700 text-white text-xs font-semibold"
                          >
                            Save Changes
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="px-3 py-1 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-semibold"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </>
      )}
    </div>
  );
};
