import React, { useEffect, useState } from 'react';
import {
  Cpu,
  Cloud,
  GitMerge,
  RefreshCw,
  CheckCircle,
  AlertTriangle,
  ShieldCheck,
} from 'lucide-react';
import {
  discoverOllamaModels,
  getAiTeam,
  saveAiTeam,
  validateAiTeam,
  verifyAiTeam,
} from '../api/rogers';
import {
  AIRole,
  AITeamConfig,
  OperatingMode,
  RoleAssignment,
  TeamValidationResult,
  UserProfilePublic,
  WorkspaceId,
} from '../types';
import { OnlineProviderPanel } from './OnlineProviderPanel';

const INFERENCE_PROVIDERS: { value: string; label: string; isLocal: boolean }[] = [
  { value: 'ollama', label: 'Ollama (Local)', isLocal: true },
  { value: 'openai', label: 'OpenAI', isLocal: false },
  { value: 'gemini', label: 'Google Gemini', isLocal: false },
  { value: 'anthropic', label: 'Anthropic', isLocal: false },
  { value: 'groq', label: 'Groq', isLocal: false },
  { value: 'openrouter', label: 'OpenRouter', isLocal: false },
  { value: 'cloudflare', label: 'Cloudflare Workers AI', isLocal: false },
  { value: 'huggingface', label: 'Hugging Face', isLocal: false },
];

const DEFAULT_MODELS_BY_PROVIDER: Record<string, string> = {
  ollama: 'qwen3:4b',
  openai: 'gpt-4o-mini',
  gemini: 'gemini-2.5-flash',
  anthropic: 'claude-3-5-haiku-latest',
  groq: 'llama-3.1-8b-instant',
  openrouter: 'openai/gpt-4o-mini',
  cloudflare: '@cf/meta/llama-3.1-8b-instruct',
  huggingface: 'meta-llama/Meta-Llama-3-8B-Instruct',
};

const DEFAULT_ONLINE_ROLES: Record<string, { provider_id: string; model_id: string }> = {
  architect: { provider_id: 'openai', model_id: 'gpt-4o-mini' },
  developer: { provider_id: 'gemini', model_id: 'gemini-2.5-flash' },
  reviewer: { provider_id: 'anthropic', model_id: 'claude-3-5-haiku-latest' },
};

const DEFAULT_LOCAL_ROLES: Record<string, string> = {
  architect: 'qwen3:4b',
  developer: 'qwen2.5-coder:7b',
  reviewer: 'llama3.2:3b',
};

function looksLikeOllamaTag(modelId: string): boolean {
  const lower = (modelId || '').trim().toLowerCase();
  if (!lower || lower.startsWith('@cf/')) return false;
  if (!lower.includes(':')) return false;
  return !['free', 'beta', 'latest', 'exacto', 'nitro', 'floor', 'extended', 'thinking'].some((t) =>
    lower.includes(t)
  );
}

const DEFAULT_TEAM: AITeamConfig = {
  operating_mode: 'local',
  roles: {
    architect: { role: 'architect', provider_id: 'ollama', model_id: 'qwen3:4b', is_local: true, enabled: true },
    developer: { role: 'developer', provider_id: 'ollama', model_id: 'qwen2.5-coder:7b', is_local: true, enabled: true },
    reviewer: { role: 'reviewer', provider_id: 'ollama', model_id: 'llama3.2:3b', is_local: true, enabled: true },
  },
  privacy: {
    allow_cloud_source_code: true,
    allow_cloud_requirements: true,
    allow_cloud_test_output: true,
    redact_secrets_before_cloud: true,
  },
  num_ctx: 4096,
  sequential_local_unload: true,
  max_repair_attempts: 3,
};

const CORE_ROLE_LABELS: { role: AIRole; title: string; subtitle: string }[] = [
  { role: 'architect', title: 'Architect AI', subtitle: 'Research, requirements, system architecture & planning' },
  { role: 'developer', title: 'Developer AI', subtitle: 'Implementation, file changes, integration & fixes' },
  { role: 'reviewer', title: 'Reviewer AI', subtitle: 'Independent code review, security & contract audit' },
];

interface AITeamConfigPanelProps {
  user?: UserProfilePublic | null;
  onOpenGoogleAuth?: () => void;
  onNavigateWorkspace?: (ws: WorkspaceId) => void;
}

export const AITeamConfigPanel: React.FC<AITeamConfigPanelProps> = ({
  user,
  onOpenGoogleAuth,
  onNavigateWorkspace,
}) => {
  const [team, setTeam] = useState<AITeamConfig>(DEFAULT_TEAM);
  const [ollamaModels, setOllamaModels] = useState<string[]>([]);
  const [ollamaStatus, setOllamaStatus] = useState<{ available: boolean; error?: string } | null>(null);
  const [validation, setValidation] = useState<TeamValidationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const teamRes = await getAiTeam().catch(() => ({ configured: false, team: null }));
        const effectiveTeam = teamRes.team || DEFAULT_TEAM;
        if (teamRes.team) {
          setTeam(teamRes.team);
        }
        // Only contact Ollama when operating mode uses local models (never in Online Mode)
        if (effectiveTeam.operating_mode !== 'online') {
          const ollamaRes = await discoverOllamaModels().catch(() => ({
            available: false,
            base_url: '',
            models: [],
            error: 'Unavailable',
          }));
          setOllamaModels(ollamaRes.models || []);
          setOllamaStatus({ available: ollamaRes.available, error: ollamaRes.error });
        }
      } catch {
        // ignore initial load errors
      }
    })();
  }, []);

  const handleRefreshOllama = async () => {
    if (team.operating_mode === 'online') return;
    setBusy(true);
    try {
      const res = await discoverOllamaModels();
      setOllamaModels(res.models || []);
      setOllamaStatus({ available: res.available, error: res.error });
    } finally {
      setBusy(false);
    }
  };

  const updateRole = (role: AIRole, patch: Partial<RoleAssignment>) => {
    setTeam((prev) => {
      const existing = prev.roles[role] || {
        role,
        provider_id: prev.operating_mode === 'online' ? 'openai' : 'ollama',
        model_id: '',
        enabled: true,
      };
      const nextProvider = (patch.provider_id ?? existing.provider_id).trim().toLowerCase();
      let nextModel = patch.model_id ?? existing.model_id;

      // Prevent provider/model mismatch when switching providers
      if (patch.provider_id && nextProvider !== existing.provider_id) {
        if (nextProvider === 'ollama') {
          nextModel = ollamaModels[0] || DEFAULT_LOCAL_ROLES[role] || DEFAULT_MODELS_BY_PROVIDER.ollama;
        } else if (!nextModel || existing.provider_id === 'ollama' || looksLikeOllamaTag(nextModel)) {
          nextModel = DEFAULT_MODELS_BY_PROVIDER[nextProvider] || '';
        }
      }

      const updated: RoleAssignment = {
        ...existing,
        ...patch,
        provider_id: nextProvider,
        model_id: nextModel,
        verified: false,
        is_local: nextProvider === 'ollama',
      };
      return {
        ...prev,
        roles: {
          ...prev.roles,
          [role]: updated,
        },
      };
    });
  };

  const handleModeChange = (mode: OperatingMode) => {
    setErrorMsg(null);
    setStatusMsg(null);
    setValidation(null);
    setTeam((prev) => {
      const nextRoles: Record<string, RoleAssignment> = { ...prev.roles };
      (['architect', 'developer', 'reviewer'] as AIRole[]).forEach((role) => {
        const curr = nextRoles[role] || {
          role,
          provider_id: 'ollama',
          model_id: DEFAULT_LOCAL_ROLES[role] || 'qwen3:4b',
          is_local: true,
          enabled: true,
        };
        if (mode === 'online') {
          const isLocal = curr.provider_id === 'ollama' || curr.provider_id === 'builtin-expert';
          const fallback = DEFAULT_ONLINE_ROLES[role] || { provider_id: 'openai', model_id: 'gpt-4o-mini' };
          if (isLocal || looksLikeOllamaTag(curr.model_id)) {
            const targetProvider = isLocal ? fallback.provider_id : curr.provider_id;
            nextRoles[role] = {
              ...curr,
              provider_id: targetProvider,
              model_id: DEFAULT_MODELS_BY_PROVIDER[targetProvider] || fallback.model_id,
              is_local: false,
              verified: false,
            };
          }
        } else if (mode === 'local') {
          if (curr.provider_id !== 'ollama') {
            nextRoles[role] = {
              ...curr,
              provider_id: 'ollama',
              model_id: ollamaModels[0] || DEFAULT_LOCAL_ROLES[role] || 'qwen3:4b',
              is_local: true,
              verified: false,
            };
          }
        }
      });
      return { ...prev, operating_mode: mode, roles: nextRoles };
    });

    if (mode !== 'online' && ollamaStatus === null) {
      void discoverOllamaModels()
        .then((res) => {
          setOllamaModels(res.models || []);
          setOllamaStatus({ available: res.available, error: res.error });
        })
        .catch(() => {
          setOllamaStatus({ available: false, error: 'Unavailable' });
        });
    }
  };

  const handleValidate = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await validateAiTeam(team);
      setValidation(res);
      if (res.valid) {
        setStatusMsg(`Team valid for ${res.operating_mode.toUpperCase()} mode (${res.distinct_models_count} distinct models).`);
      } else {
        setErrorMsg(res.errors.join(' '));
      }
    } catch (e: any) {
      setErrorMsg(e?.message || 'Validation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyCapabilities = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await verifyAiTeam(team);
      setTeam(res.team);
      setValidation(res.validation);
      if (res.validation.valid) {
        setStatusMsg('All assigned AI models passed live connection and capability checks.');
      } else {
        setErrorMsg(res.validation.errors.join(' '));
      }
    } catch (e: any) {
      setErrorMsg(e?.message || 'Capability verification failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSave = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await saveAiTeam(team);
      setTeam(res.team);
      setValidation(res.validation);
      setStatusMsg(`AI Team saved (${res.team.operating_mode.toUpperCase()} mode).`);
    } catch (e: any) {
      setErrorMsg(e?.message || 'Failed to save AI team configuration.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {statusMsg && (
        <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs flex items-center gap-2">
          <CheckCircle className="w-4 h-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Operating Mode Selector */}
      <div className="space-y-2">
        <div className="text-xs font-bold uppercase tracking-wider text-blue-500">
          Operating Mode
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          {[
            { id: 'local' as OperatingMode, label: 'Complete Local AI', desc: 'Ollama only, zero cloud calls', Icon: Cpu },
            { id: 'online' as OperatingMode, label: 'Complete Online AI', desc: '3 distinct verified cloud models', Icon: Cloud },
            { id: 'hybrid' as OperatingMode, label: 'Hybrid AI', desc: 'Local + Cloud with privacy rules', Icon: GitMerge },
          ].map(({ id, label, desc, Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => handleModeChange(id)}
              className={`p-3 rounded-xl border text-left transition-colors ${
                team.operating_mode === id
                  ? 'border-blue-500 bg-blue-500/15'
                  : 'border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)]'
              }`}
            >
              <div className="flex items-center gap-1.5 text-xs font-bold">
                <Icon className="w-3.5 h-3.5 text-blue-400" />
                <span>{label}</span>
              </div>
              <div className="text-[11px] text-[var(--rogers-text-muted)] mt-1">{desc}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Ollama Discovery Bar — hidden as a dependency in Online Mode */}
      {team.operating_mode === 'online' ? (
        <OnlineProviderPanel
          user={user}
          onOpenGoogleAuth={onOpenGoogleAuth}
          onNavigateWorkspace={onNavigateWorkspace}
        />
      ) : (
        <div className="space-y-3">
          <div className="p-3 rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/40 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div>
              <span className="font-semibold">Local Ollama: </span>
              {ollamaStatus?.available ? (
                <span className="text-emerald-700 dark:text-emerald-400 font-medium">Connected ({ollamaModels.length} models installed)</span>
              ) : (
                <span className="text-amber-800 dark:text-amber-300 font-medium">{ollamaStatus?.error || 'Not detected'}</span>
              )}
            </div>
            <button
              type="button"
              onClick={handleRefreshOllama}
              disabled={busy}
              className="px-2.5 py-1 rounded border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] text-xs flex items-center gap-1"
            >
              <RefreshCw className="w-3 h-3" />
              <span>Discover Models</span>
            </button>
          </div>
          {team.operating_mode === 'hybrid' && (
            <OnlineProviderPanel
              user={user}
              onOpenGoogleAuth={onOpenGoogleAuth}
              onNavigateWorkspace={onNavigateWorkspace}
            />
          )}
        </div>
      )}

      {/* Mandatory 3-Role Team */}
      <div className="space-y-2.5">
        <div className="text-xs font-bold uppercase tracking-wider text-blue-500">
          Core AI Engineering Team (3 Distinct Models for Online/Hybrid)
        </div>
        {CORE_ROLE_LABELS.map(({ role, title, subtitle }) => {
          const current = team.roles[role] || {
            role,
            provider_id: 'ollama',
            model_id: '',
            verified: false,
          };
          const availableProviders = INFERENCE_PROVIDERS.filter((p) =>
            team.operating_mode === 'local'
              ? p.isLocal
              : team.operating_mode === 'online'
              ? !p.isLocal
              : true
          );

          return (
            <div
              key={role}
              className="p-3 rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/30 space-y-2"
            >
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-xs font-bold">{title}</div>
                  <div className="text-[11px] text-[var(--rogers-text-muted)]">{subtitle}</div>
                </div>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                    current.verified
                      ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                      : 'bg-slate-500/15 text-slate-400 border border-slate-500/30'
                  }`}
                >
                  {current.verified ? 'Verified' : 'Unverified'}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <select
                  aria-label={`${title} Provider`}
                  value={current.provider_id}
                  onChange={(e) => updateRole(role, { provider_id: e.target.value })}
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs"
                >
                  {availableProviders.map((p) => (
                    <option key={p.value} value={p.value}>
                      {p.label}
                    </option>
                  ))}
                </select>

                {current.provider_id === 'ollama' && ollamaModels.length > 0 ? (
                  <select
                    aria-label={`${title} Model`}
                    value={current.model_id}
                    onChange={(e) => updateRole(role, { model_id: e.target.value })}
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                  >
                    {!ollamaModels.includes(current.model_id) && current.model_id && (
                      <option value={current.model_id}>{current.model_id}</option>
                    )}
                    {ollamaModels.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    type="text"
                    aria-label={`${title} Model`}
                    value={current.model_id}
                    onChange={(e) => updateRole(role, { model_id: e.target.value })}
                    placeholder="Model identifier (e.g. gpt-4o-mini, gemini-2.5-flash)"
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                  />
                )}
              </div>
              {current.verification_error && (
                <div className="text-[11px] text-red-400 font-mono">{current.verification_error}</div>
              )}
            </div>
          );
        })}
      </div>

      {/* Hybrid Privacy Controls */}
      {team.operating_mode === 'hybrid' && (
        <div className="p-3 rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/30 space-y-2 text-xs">
          <div className="font-bold uppercase tracking-wider text-blue-500 flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Hybrid Cloud Privacy Policy</span>
          </div>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={team.privacy.allow_cloud_source_code}
              onChange={(e) =>
                setTeam((prev) => ({
                  ...prev,
                  privacy: { ...prev.privacy, allow_cloud_source_code: e.target.checked },
                }))
              }
            />
            <span>Allow sending source code to assigned cloud models</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={team.privacy.redact_secrets_before_cloud}
              onChange={(e) =>
                setTeam((prev) => ({
                  ...prev,
                  privacy: { ...prev.privacy, redact_secrets_before_cloud: e.target.checked },
                }))
              }
            />
            <span>Automatically redact API keys and tokens before cloud transmission</span>
          </label>
        </div>
      )}

      {/* Live model counts calculated from actual configuration */}
      {(() => {
        const enabledRoles = Object.values(team.roles).filter((r) => r && r.enabled !== false);
        const liveLocalCount = enabledRoles.filter((r) => r.provider_id === 'ollama').length;
        const liveCloudCount = enabledRoles.filter(
          (r) => r.provider_id !== 'ollama' && r.provider_id !== 'builtin-expert'
        ).length;
        const liveDistinctCount = new Set(
          enabledRoles.map((r) => (r.model_id || '').trim().toLowerCase()).filter(Boolean)
        ).size;
        return (
          <div className="text-[11px] font-mono text-[var(--rogers-text-muted)] flex flex-wrap items-center gap-3">
            <span>Distinct models: {validation?.distinct_models_count ?? liveDistinctCount}</span>
            <span>Local: {liveLocalCount}</span>
            <span>Cloud: {liveCloudCount}</span>
            {team.operating_mode === 'hybrid' && (
              <span>
                Dependencies: Local {liveLocalCount > 0 ? (ollamaStatus?.available ? 'Ready' : 'Ollama Offline') : 'Missing'} | Cloud {liveCloudCount > 0 ? 'Configured' : 'Missing'}
              </span>
            )}
          </div>
        );
      })()}

      {/* Action Buttons */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={handleValidate}
          disabled={busy}
          className="px-3.5 py-2 rounded-lg border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] text-xs font-semibold disabled:opacity-50"
        >
          Validate Rules
        </button>
        <button
          type="button"
          onClick={handleVerifyCapabilities}
          disabled={busy}
          className="px-3.5 py-2 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white border border-emerald-800 dark:bg-emerald-600 dark:hover:bg-emerald-500 dark:border-emerald-500 text-xs font-semibold disabled:opacity-50"
        >
          Verify Live Capabilities
        </button>
        <button
          type="button"
          onClick={handleSave}
          disabled={busy}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold uppercase tracking-wider disabled:opacity-50"
        >
          Save AI Team
        </button>
      </div>
    </div>
  );
};
