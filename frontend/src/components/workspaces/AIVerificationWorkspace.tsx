import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ShieldCheck,
  RefreshCw,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Clock,
  Cpu,
  Cloud,
  GitMerge,
  KeyRound,
  History,
  Play,
  Layers,
} from 'lucide-react';
import {
  discoverOllamaModels,
  getAiTeam,
  getProviderHealth,
  listCredentialModels,
  listCredentials,
  testAllCredentials,
  testCredential,
  verifyAiTeam,
} from '../../api/rogers';
import {
  AIRole,
  AITeamConfig,
  CredentialMetadata,
  CredentialTestResponse,
  UserProfilePublic,
  VerificationDiagnostic,
  WorkspaceId,
} from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';

interface AIVerificationWorkspaceProps {
  user: UserProfilePublic | null;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
  onOpenGoogleAuth: () => void;
}

const CORE_ROLES: { role: AIRole; label: string }[] = [
  { role: 'architect', label: 'Architect AI' },
  { role: 'developer', label: 'Developer AI' },
  { role: 'reviewer', label: 'Reviewer AI' },
];

function diagnosticLabel(code?: VerificationDiagnostic | null): string {
  switch (code) {
    case 'authentication_successful':
      return 'Authentication successful';
    case 'model_response_successful':
      return 'Model response successful';
    case 'invalid_credentials':
      return 'Invalid credentials';
    case 'quota_exceeded':
      return 'Quota exceeded';
    case 'model_unavailable':
      return 'Model unavailable';
    case 'network_failure':
      return 'Network failure';
    case 'unsupported':
      return 'Unsupported endpoint';
    case 'provider_error':
    default:
      return 'Not verified';
  }
}

function diagnosticTone(
  status?: 'accepted' | 'rejected' | 'unknown' | null
): 'green' | 'red' | 'amber' | 'neutral' {
  if (status === 'accepted') return 'green';
  if (status === 'rejected') return 'red';
  if (status === 'unknown') return 'amber';
  return 'neutral';
}

export const AIVerificationWorkspace: React.FC<AIVerificationWorkspaceProps> = ({
  user,
  onNavigateWorkspace,
  onOpenGoogleAuth,
}) => {
  const [credentials, setCredentials] = useState<CredentialMetadata[]>([]);
  const [team, setTeam] = useState<AITeamConfig | null>(null);
  const [ollamaStatus, setOllamaStatus] = useState<{
    checked: boolean;
    available: boolean;
    models: string[];
    error?: string;
  }>({ checked: false, available: false, models: [] });
  const [busyId, setBusyId] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [teamBusy, setTeamBusy] = useState(false);
  const [discoveredModels, setDiscoveredModels] = useState<
    Record<string, { models: string[]; error?: string | null; loading?: boolean }>
  >({});
  const [selectedModels, setSelectedModels] = useState<Record<string, string>>({});
  const [providerQuotas, setProviderQuotas] = useState<Array<Record<string, any>>>([]);
  const [tokenUsage, setTokenUsage] = useState<{
    requests: number;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
  } | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const operatingMode = team?.operating_mode || 'local';

  const loadData = useCallback(async () => {
    setErrorMsg(null);
    try {
      const teamRes = await getAiTeam().catch(() => ({ configured: false, team: null }));
      const activeTeam = teamRes.team;
      setTeam(activeTeam);

      const healthRes = await getProviderHealth().catch(() => null);
      if (healthRes) {
        setProviderQuotas(healthRes.providers || []);
        setTokenUsage(healthRes.token_usage || null);
      }

      if (user) {
        const creds = await listCredentials().catch(() => []);
        setCredentials(creds);
      } else {
        setCredentials([]);
      }

      // Online Mode MUST NOT contact Ollama as a dependency
      const mode = activeTeam?.operating_mode || 'local';
      if (mode !== 'online') {
        const ol = await discoverOllamaModels().catch(() => ({
          available: false,
          base_url: '',
          models: [],
          error: 'Ollama not reachable',
        }));
        setOllamaStatus({
          checked: true,
          available: ol.available,
          models: ol.models || [],
          error: ol.error,
        });
      } else {
        setOllamaStatus({ checked: false, available: false, models: [] });
      }
    } catch (err: any) {
      setErrorMsg(err?.message || 'Failed to load AI verification data.');
    }
  }, [user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Map each credential provider to assigned AI roles & selected models
  const rolesByProvider = useMemo(() => {
    const map: Record<string, { role: string; model_id: string; verified: boolean }[]> = {};
    if (!team?.roles) return map;
    Object.values(team.roles).forEach((r) => {
      if (!r || !r.enabled) return;
      const pid = r.provider_id.toLowerCase();
      map[pid] = map[pid] || [];
      map[pid].push({ role: r.role, model_id: r.model_id, verified: Boolean(r.verified) });
    });
    return map;
  }, [team]);

  // Live counts from actual configuration
  const counts = useMemo(() => {
    const enabledRoles = team?.roles ? Object.values(team.roles).filter((r) => r && r.enabled) : [];
    const localModels = enabledRoles.filter((r) => r.provider_id.toLowerCase() === 'ollama').length;
    const cloudModels = enabledRoles.filter(
      (r) => !['ollama', 'builtin-expert'].includes(r.provider_id.toLowerCase())
    ).length;
    const verifiedCreds = credentials.filter((c) => c.last_verification_status === 'accepted').length;
    return {
      connections: credentials.length,
      verifiedCreds,
      localModels,
      cloudModels,
    };
  }, [credentials, team]);

  // Flattened, sanitized verification history from the existing vault
  const historyRows = useMemo(() => {
    const rows: Array<{
      credId: string;
      label: string;
      provider: string;
      tested_at: string;
      status: 'accepted' | 'rejected' | 'unknown';
      diagnostic_code: VerificationDiagnostic;
      check_type: 'auth' | 'model';
      model_id?: string | null;
      response_time_ms?: number | null;
      message: string;
    }> = [];
    credentials.forEach((cred) => {
      (cred.verification_history || []).forEach((h) => {
        rows.push({
          credId: cred.id,
          label: cred.label,
          provider: cred.provider,
          tested_at: h.tested_at,
          status: h.verification_status,
          diagnostic_code: h.diagnostic_code,
          check_type: h.check_type,
          model_id: h.model_id,
          response_time_ms: h.response_time_ms,
          message: h.message,
        });
      });
    });
    return rows.sort((a, b) => (b.tested_at || '').localeCompare(a.tested_at || '')).slice(0, 30);
  }, [credentials]);

  const handleDiscoverModels = async (cred: CredentialMetadata) => {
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
        setSelectedModels((prev) => ({
          ...prev,
          [cred.id]: prev[cred.id] && list.includes(prev[cred.id]) ? prev[cred.id] : list[0],
        }));
      }
      if (res.error) {
        setErrorMsg(`${cred.label}: ${res.error}`);
      } else {
        setStatusMsg(`${cred.label}: discovered ${list.length} available model(s).`);
      }
    } catch (err: any) {
      setDiscoveredModels((prev) => ({
        ...prev,
        [cred.id]: { models: [], loading: false, error: err?.message || 'Discovery failed.' },
      }));
      setErrorMsg(err?.message || `Failed to discover models for ${cred.label}.`);
    }
  };

  const handleVerifyOne = async (cred: CredentialMetadata, verifyModel: boolean) => {
    const assigned = rolesByProvider[cred.provider.toLowerCase()] || [];
    const targetModel = verifyModel
      ? (selectedModels[cred.id] || '').trim() || assigned[0]?.model_id
      : undefined;
    setBusyId(cred.id);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res: CredentialTestResponse = await testCredential(cred.id, {
        verify_model: verifyModel,
        ...(targetModel ? { model: targetModel } : {}),
      });
      if (res.verification_status === 'accepted') {
        setStatusMsg(`${cred.label}: ${res.message}`);
      } else if (res.verification_status === 'rejected') {
        setErrorMsg(`${cred.label}: ${res.message}`);
      } else {
        setStatusMsg(`${cred.label} (${diagnosticLabel(res.diagnostic_code)}): ${res.message}`);
      }
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || `Verification failed for ${cred.label}.`);
    } finally {
      setBusyId(null);
    }
  };

  const handleBulkVerify = async (verifyModel: boolean) => {
    if (!user) return;
    setBulkBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const results = await testAllCredentials({ verify_model: verifyModel });
      const passed = results.filter((r) => r.verification_status === 'accepted').length;
      const failed = results.filter((r) => r.verification_status === 'rejected').length;
      setStatusMsg(
        `Bulk ${verifyModel ? 'model' : 'auth'} verification complete: ${passed} passed, ${failed} rejected, ${results.length - passed - failed} inconclusive.`
      );
      await loadData();
    } catch (err: any) {
      setErrorMsg(err?.message || 'Bulk verification failed.');
    } finally {
      setBulkBusy(false);
    }
  };

  const handleVerifyTeam = async () => {
    if (!team) {
      setErrorMsg('No AI Team configuration found. Configure roles in Settings → AI Providers.');
      return;
    }
    setTeamBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await verifyAiTeam(team);
      setTeam(res.team);
      if (res.validation.valid) {
        setStatusMsg(
          `Core AI team verified for ${res.validation.operating_mode.toUpperCase()} mode (${res.validation.cloud_models_count} cloud, ${res.validation.local_models_count} local).`
        );
      } else {
        setErrorMsg(res.validation.errors.join(' '));
      }
    } catch (err: any) {
      setErrorMsg(err?.message || 'Team verification failed.');
    } finally {
      setTeamBusy(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="OPERATIONS // AI VERIFICATION CENTER"
        title="AI Verification"
        description="Verify existing API Key Vault credentials, live provider model responses, and Architect / Developer / Reviewer readiness. Uses your existing encrypted vault — no duplicate key storage."
        accentColor="blue"
        badge={
          <StatusBadge tone={operatingMode === 'online' ? 'blue' : operatingMode === 'hybrid' ? 'amber' : 'green'}>
            {operatingMode === 'online' ? (
              <Cloud className="w-3.5 h-3.5" />
            ) : operatingMode === 'hybrid' ? (
              <GitMerge className="w-3.5 h-3.5" />
            ) : (
              <Cpu className="w-3.5 h-3.5" />
            )}
            <span className="uppercase">{operatingMode} Mode</span>
          </StatusBadge>
        }
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void loadData()}
              disabled={bulkBusy || teamBusy}
              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={() => onNavigateWorkspace('settings')}
              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <KeyRound className="w-3.5 h-3.5" />
              <span>Manage Vault Keys</span>
            </button>
          </div>
        }
      />

      {statusMsg && (
        <div className="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-900 dark:text-emerald-200 text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}
      {errorMsg && (
        <div className="p-3.5 rounded-xl bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-800 text-red-900 dark:text-red-200 text-sm flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Live Summary Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <GlassPanel className="p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500">Vault Connections</div>
          <div className="text-2xl font-bold mt-1">{counts.connections}</div>
          <div className="text-xs text-slate-500 mt-0.5">{counts.verifiedCreds} verified</div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500">Cloud Models</div>
          <div className="text-2xl font-bold mt-1">{counts.cloudModels}</div>
          <div className="text-xs text-slate-500 mt-0.5">assigned in AI Team</div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500">Local Models</div>
          <div className="text-2xl font-bold mt-1">{counts.localModels}</div>
          <div className="text-xs text-slate-500 mt-0.5">
            {operatingMode === 'online'
              ? 'Not used in Online Mode'
              : ollamaStatus.available
              ? `Ollama online (${ollamaStatus.models.length} installed)`
              : 'Ollama offline'}
          </div>
        </GlassPanel>
        <GlassPanel className="p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500">Operating Mode</div>
          <div className="text-2xl font-bold mt-1 uppercase">{operatingMode}</div>
          <div className="text-xs text-slate-500 mt-0.5">
            {operatingMode === 'online'
              ? 'Cloud only'
              : operatingMode === 'hybrid'
              ? 'Local + Cloud'
              : 'Ollama only'}
          </div>
        </GlassPanel>
      </div>

      {/* Core Role Readiness */}
      <GlassPanel className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2">
              <Layers className="w-4 h-4 text-blue-600" />
              <span>Core AI Role Readiness</span>
            </h2>
            <p className="text-xs text-slate-500">
              {operatingMode === 'online'
                ? 'Complete Online AI requires verified cloud connections for all 3 core roles. Ollama is not contacted.'
                : operatingMode === 'hybrid'
                ? 'Hybrid AI validates local Ollama and cloud dependencies independently.'
                : 'Complete Local AI requires Ollama to be running with assigned local models.'}
            </p>
          </div>
          <button
            type="button"
            onClick={() => void handleVerifyTeam()}
            disabled={teamBusy || !team}
            className="px-3.5 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>{teamBusy ? 'Verifying Team...' : 'Verify Core AI Team'}</span>
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {CORE_ROLES.map(({ role, label }) => {
            const assignment = team?.roles?.[role];
            const isVerified = Boolean(assignment?.verified);
            return (
              <div
                key={role}
                className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/40 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-sm">{label}</span>
                  <StatusBadge tone={isVerified ? 'green' : assignment ? 'amber' : 'neutral'}>
                    {isVerified ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                    <span>{isVerified ? 'Ready' : assignment ? 'Unverified' : 'Unassigned'}</span>
                  </StatusBadge>
                </div>
                {assignment ? (
                  <>
                    <div className="text-xs font-mono text-slate-600 dark:text-slate-300">
                      {assignment.provider_id} / {assignment.model_id}
                    </div>
                    {assignment.last_verified_at && (
                      <div className="text-[11px] font-mono text-slate-500">
                        Last checked: {new Date(assignment.last_verified_at).toLocaleString()}
                      </div>
                    )}
                    {assignment.verification_error && (
                      <div className="text-[11px] font-mono text-red-600 dark:text-red-400 break-words">
                        {assignment.verification_error}
                      </div>
                    )}
                  </>
                ) : (
                  <div className="text-xs text-slate-500">Configure in Settings → AI Providers.</div>
                )}
              </div>
            );
          })}
        </div>
      </GlassPanel>

      {/* Vault Connections Verification */}
      <GlassPanel className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-blue-600" />
              <span>Configured Vault Connections</span>
            </h2>
            <p className="text-xs text-slate-500">
              Consumes the existing encrypted API Key Vault. API keys are never exposed in responses or logs.
            </p>
          </div>
          {user && credentials.length > 0 && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={bulkBusy}
                onClick={() => void handleBulkVerify(false)}
                className="px-3 py-1.5 rounded-xl border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold inline-flex items-center gap-1.5"
              >
                <Play className="w-3 h-3" />
                <span>{bulkBusy ? 'Running...' : 'Verify All Auth'}</span>
              </button>
              <button
                type="button"
                disabled={bulkBusy}
                onClick={() => void handleBulkVerify(true)}
                className="px-3 py-1.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5"
              >
                <ShieldCheck className="w-3 h-3" />
                <span>{bulkBusy ? 'Running...' : 'Verify All Models'}</span>
              </button>
            </div>
          )}
        </div>

        {!user ? (
          <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3 text-sm">
            <span>Sign in with Google to verify your encrypted API Key Vault connections.</span>
            <button
              type="button"
              onClick={onOpenGoogleAuth}
              className="px-4 py-2 rounded-xl bg-blue-700 text-white text-xs font-semibold"
            >
              Sign in with Google
            </button>
          </div>
        ) : credentials.length === 0 ? (
          <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200 dark:border-slate-700 text-sm flex flex-wrap items-center justify-between gap-3">
            <span>No encrypted credentials found in your vault yet.</span>
            <button
              type="button"
              onClick={() => onNavigateWorkspace('settings')}
              className="px-3.5 py-2 rounded-xl bg-blue-700 text-white text-xs font-semibold"
            >
              Open Settings → API Key Vault
            </button>
          </div>
        ) : (
          <div className="space-y-2.5">
            {credentials.map((cred) => {
              const assigned = rolesByProvider[cred.provider.toLowerCase()] || [];
              const isBusy = busyId === cred.id || bulkBusy;
              return (
                <div
                  key={cred.id}
                  className="p-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900/50 space-y-2"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-sm">{cred.label}</span>
                        <span className="text-[11px] font-mono uppercase px-2 py-0.5 rounded bg-blue-600/10 text-blue-700 dark:text-blue-400 border border-blue-500/20">
                          {cred.provider}
                        </span>
                        <StatusBadge tone={diagnosticTone(cred.last_verification_status)}>
                          <span>{diagnosticLabel(cred.last_diagnostic_code)}</span>
                        </StatusBadge>
                      </div>
                      <div className="text-xs font-mono text-slate-500 flex flex-wrap items-center gap-3">
                        <span>{cred.masked_key}</span>
                        <span>v{cred.key_version}</span>
                        {typeof cred.last_response_time_ms === 'number' && (
                          <span className="inline-flex items-center gap-1">
                            <Clock className="w-3 h-3" />
                            {cred.last_response_time_ms} ms
                          </span>
                        )}
                        {cred.last_verified_model && <span>model: {cred.last_verified_model}</span>}
                      </div>
                      {assigned.length > 0 && (
                        <div className="text-xs text-slate-600 dark:text-slate-300">
                          Assigned roles:{' '}
                          {assigned.map((a) => `${a.role} (${a.model_id})`).join(', ')}
                        </div>
                      )}
                      {cred.last_verification_message && (
                        <div className="text-xs font-mono text-slate-600 dark:text-slate-400">
                          {cred.last_verification_message}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {(cred.provider === 'groq' || cred.provider === 'gemini') && (
                        <>
                          <button
                            type="button"
                            disabled={isBusy || discoveredModels[cred.id]?.loading}
                            onClick={() => void handleDiscoverModels(cred)}
                            className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold"
                          >
                            {discoveredModels[cred.id]?.loading ? 'Loading...' : 'Load Models'}
                          </button>
                          {(discoveredModels[cred.id]?.models?.length || 0) > 0 && (
                            <select
                              aria-label={`Model for ${cred.label}`}
                              value={selectedModels[cred.id] || ''}
                              onChange={(e) =>
                                setSelectedModels((prev) => ({ ...prev, [cred.id]: e.target.value }))
                              }
                              className="px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-mono max-w-[220px]"
                            >
                              {discoveredModels[cred.id].models.map((m) => (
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
                        disabled={isBusy}
                        onClick={() => void handleVerifyOne(cred, false)}
                        className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold"
                      >
                        Verify Auth
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleVerifyOne(cred, true)}
                        className="px-3 py-1.5 rounded-lg bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-xs font-semibold"
                      >
                        Verify Model
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </GlassPanel>

      {/* Provider Quota & Health Telemetry (never fabricates unknown limits) */}
      <GlassPanel className="p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold">Provider Rate-Limit & Quota Telemetry</h2>
            <p className="text-xs text-slate-500">
              Values come only from authoritative response headers or user-configured limits. Missing limits show &ldquo;Not reported by provider&rdquo;.
            </p>
          </div>
          {tokenUsage && (
            <div className="text-xs font-mono text-slate-600 dark:text-slate-300">
              Tracked usage: {tokenUsage.input_tokens} in / {tokenUsage.output_tokens} out ({tokenUsage.requests} req)
            </div>
          )}
        </div>
        {providerQuotas.length === 0 ? (
          <p className="text-xs text-slate-500">
            No rate-limit headers reported yet. Run a provider request to populate verified telemetry.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-700 font-mono uppercase text-slate-500">
                  <th className="py-2 pr-3">Provider / Model</th>
                  <th className="py-2 pr-3">RPM (Rem/Limit)</th>
                  <th className="py-2 pr-3">TPM (Rem/Limit)</th>
                  <th className="py-2 pr-3">Cooldown</th>
                  <th className="py-2">Source / Confidence</th>
                </tr>
              </thead>
              <tbody>
                {providerQuotas.map((q) => (
                  <tr key={`${q.provider_id}-${q.model_id}`} className="border-b border-slate-100 dark:border-slate-800 font-mono">
                    <td className="py-2 pr-3">{q.provider_id} / {q.model_id}</td>
                    <td className="py-2 pr-3">{q.remaining_requests} / {q.requests_per_minute}</td>
                    <td className="py-2 pr-3">{q.remaining_tokens} / {q.tokens_per_minute}</td>
                    <td className="py-2 pr-3">{q.cooldown_active ? `${q.cooldown_seconds_remaining}s` : 'Ready'}</td>
                    <td className="py-2">{q.limit_source} ({q.confidence_level})</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassPanel>

      {/* Verification History */}
      <GlassPanel className="p-5 space-y-3">
        <h2 className="text-base font-bold flex items-center gap-2">
          <History className="w-4 h-4 text-blue-600" />
          <span>Verification History</span>
        </h2>
        {historyRows.length === 0 ? (
          <p className="text-xs text-slate-500">
            No verification runs recorded yet. Run Verify Auth, Verify Model, or Verify All to record sanitized diagnostics.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-700 text-slate-500 uppercase font-mono">
                  <th className="py-2 pr-3">Time</th>
                  <th className="py-2 pr-3">Connection</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Result</th>
                  <th className="py-2 pr-3">Latency</th>
                  <th className="py-2">Diagnostic</th>
                </tr>
              </thead>
              <tbody>
                {historyRows.map((row, idx) => (
                  <tr key={`${row.credId}-${row.tested_at}-${idx}`} className="border-b border-slate-100 dark:border-slate-800">
                    <td className="py-2 pr-3 font-mono whitespace-nowrap">
                      {new Date(row.tested_at).toLocaleString()}
                    </td>
                    <td className="py-2 pr-3 font-semibold whitespace-nowrap">
                      {row.label} <span className="font-mono text-slate-500">({row.provider})</span>
                    </td>
                    <td className="py-2 pr-3 font-mono uppercase">{row.check_type}</td>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      <StatusBadge tone={diagnosticTone(row.status)}>
                        {diagnosticLabel(row.diagnostic_code)}
                      </StatusBadge>
                    </td>
                    <td className="py-2 pr-3 font-mono whitespace-nowrap">
                      {typeof row.response_time_ms === 'number' ? `${row.response_time_ms} ms` : '—'}
                    </td>
                    <td className="py-2 font-mono text-slate-600 dark:text-slate-400">
                      {row.message}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassPanel>
    </div>
  );
};
