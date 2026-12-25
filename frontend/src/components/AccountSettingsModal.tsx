import React, { useEffect, useState } from 'react';
import {
  X,
  User,
  Shield,
  KeyRound,
  Sliders,
  Sun,
  Moon,
  Download,
  RefreshCw,
  CheckCircle,
  AlertTriangle,
  LogOut,
  Plus,
  ExternalLink,
  Palette,
  Cpu,
} from 'lucide-react';
import { AITeamConfigPanel } from './AITeamConfigPanel';
import {
  addCredential,
  deleteAccount,
  deleteCredential,
  exportPrivacyData,
  getPrivacyDataSummary,
  listCredentials,
  logoutSession,
  revokeAllSessions,
  rotateVaultDek,
  testCredential,
  updateCredential,
  updatePreferences,
  updateProfile,
} from '../api/rogers';
import {
  CredentialMetadata,
  PrivacyDataSummary,
  SupportedProvider,
  UserPreferences,
  UserProfilePublic,
} from '../types';

type TabKey = 'profile' | 'appearance' | 'arsenal' | 'team' | 'security' | 'preferences';

interface AccountSettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  user: UserProfilePublic | null;
  preferences?: UserPreferences | null;
  theme: 'dark' | 'light';
  onChangeTheme: (theme: 'dark' | 'light') => void;
  onOpenGoogleAuth: () => void;
  onUserUpdated: (user: UserProfilePublic) => void;
  onPreferencesUpdated: (prefs: UserPreferences) => void;
  onSignedOut: () => void;
}

const PROVIDERS: { value: SupportedProvider; label: string }[] = [
  { value: 'openai', label: 'OpenAI' },
  { value: 'gemini', label: 'Google Gemini' },
  { value: 'anthropic', label: 'Anthropic' },
  { value: 'huggingface', label: 'Hugging Face' },
  { value: 'groq', label: 'Groq' },
  { value: 'openrouter', label: 'OpenRouter' },
  { value: 'cloudflare', label: 'Cloudflare Workers AI' },
  { value: 'other', label: 'Other Provider' },
];

export const AccountSettingsModal: React.FC<AccountSettingsModalProps> = ({
  isOpen,
  onClose,
  user,
  preferences,
  theme,
  onChangeTheme,
  onOpenGoogleAuth,
  onUserUpdated,
  onPreferencesUpdated,
  onSignedOut,
}) => {
  const [activeTab, setActiveTab] = useState<TabKey>(user ? 'profile' : 'appearance');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [displayName, setDisplayName] = useState(user?.display_name || '');
  const [credentials, setCredentials] = useState<CredentialMetadata[]>([]);
  const [newProvider, setNewProvider] = useState<SupportedProvider>('openai');
  const [newLabel, setNewLabel] = useState('');
  const [newApiKey, setNewApiKey] = useState('');
  const [newAccountId, setNewAccountId] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editLabel, setEditLabel] = useState('');
  const [editKey, setEditKey] = useState('');
  const [editAccountId, setEditAccountId] = useState('');
  const [verificationMap, setVerificationMap] = useState<
    Record<string, { status: 'accepted' | 'rejected' | 'unknown'; message: string; seq: number }>
  >({});
  const testSeqRef = React.useRef(0);

  const [summary, setSummary] = useState<PrivacyDataSummary | null>(null);
  const [defaultProvider, setDefaultProvider] = useState(
    preferences?.default_ai_provider || 'builtin-expert'
  );
  const [defaultModel, setDefaultModel] = useState(
    preferences?.default_model || 'default'
  );
  const [deleteConfirm, setDeleteConfirm] = useState('');
  const [deleteProjects, setDeleteProjects] = useState(true);

  useEffect(() => {
    setDisplayName(user?.display_name || '');
  }, [user?.display_name]);

  useEffect(() => {
    if (!isOpen) return;
    setStatusMsg(null);
    setErrorMsg(null);
    if (user) {
      loadVaultAndPrivacy();
    } else {
      setActiveTab('appearance');
    }
  }, [isOpen, user]);

  async function loadVaultAndPrivacy() {
    if (!user) return;
    try {
      const [creds, priv] = await Promise.all([
        listCredentials(),
        getPrivacyDataSummary(),
      ]);
      setCredentials(creds);
      setSummary(priv);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to load operator security data.');
    }
  }

  if (!isOpen) return null;

  const tabs: { key: TabKey; label: string; icon: React.ReactNode }[] = [
    { key: 'profile', label: 'Operator Profile', icon: <User className="w-3.5 h-3.5" /> },
    { key: 'appearance', label: 'Appearance', icon: <Palette className="w-3.5 h-3.5" /> },
    { key: 'arsenal', label: 'API Arsenal', icon: <KeyRound className="w-3.5 h-3.5" /> },
    { key: 'team', label: 'AI Team & Modes', icon: <Cpu className="w-3.5 h-3.5" /> },
    { key: 'security', label: 'Security', icon: <Shield className="w-3.5 h-3.5" /> },
    { key: 'preferences', label: 'Preferences', icon: <Sliders className="w-3.5 h-3.5" /> },
  ];

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!user) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await updateProfile(displayName);
      onUserUpdated(updated);
      setStatusMsg('ACKNOWLEDGED: Operator display name updated.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to update profile.');
    } finally {
      setBusy(false);
    }
  }

  async function handleAddCredential(e: React.FormEvent) {
    e.preventDefault();
    if (newProvider === 'cloudflare' && !newAccountId.trim()) {
      setErrorMsg('Cloudflare Workers AI requires an Account ID.');
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await addCredential(
        newProvider,
        newLabel,
        newApiKey,
        newProvider === 'cloudflare' ? newAccountId.trim() : undefined
      );
      setNewLabel('');
      setNewApiKey('');
      setNewAccountId('');
      setCredentials((prev) => [created, ...prev]);
      setStatusMsg(`SAVED: Encrypted credential '${created.label}' stored in isolated AES-256-GCM vault.`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to store credential.');
    } finally {
      setBusy(false);
    }
  }

  async function handleTestCredential(credId: string) {
    const seq = ++testSeqRef.current;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await testCredential(credId);
      setVerificationMap((prev) => {
        if ((prev[credId]?.seq || 0) > seq) return prev;
        return {
          ...prev,
          [credId]: { status: res.verification_status, message: res.message, seq },
        };
      });
      if (res.verification_status === 'accepted') {
        setStatusMsg(`VERIFICATION ACCEPTED: ${res.message}`);
      } else if (res.verification_status === 'rejected') {
        setErrorMsg(`VERIFICATION REJECTED: ${res.message}`);
      } else {
        setStatusMsg(`VERIFICATION INCONCLUSIVE: ${res.message}`);
      }
      await loadVaultAndPrivacy();
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to test credential.');
    } finally {
      setBusy(false);
    }
  }

  async function handleUpdateCredential(credId: string) {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await updateCredential(credId, {
        label: editLabel.trim() || undefined,
        api_key: editKey.trim() || undefined,
        account_id: editAccountId.trim() || undefined,
      });
      setEditingId(null);
      setEditLabel('');
      setEditKey('');
      setEditAccountId('');
      setCredentials((prev) => prev.map((c) => (c.id === credId ? updated : c)));
      setStatusMsg('ACKNOWLEDGED: Credential updated and re-encrypted.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to update credential.');
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteCredential(credId: string, label: string) {
    if (!window.confirm(`Delete encrypted credential '${label}'? This cannot be undone.`)) {
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await deleteCredential(credId);
      setCredentials((prev) => prev.filter((c) => c.id !== credId));
      setStatusMsg(`ACKNOWLEDGED: Credential '${label}' removed from vault.`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to delete credential.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRotateDek() {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await rotateVaultDek();
      await loadVaultAndPrivacy();
      setStatusMsg(`SECURED: Vault DEK rotated to version v${res.key_version}.`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to rotate vault DEK.');
    } finally {
      setBusy(false);
    }
  }

  async function handleSavePreferences(e: React.FormEvent) {
    e.preventDefault();
    if (!user) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const saved = await updatePreferences({
        theme,
        default_ai_provider: defaultProvider,
        default_model: defaultModel,
        acknowledge_privacy_notice: true,
      });
      onPreferencesUpdated(saved);
      setStatusMsg('ACKNOWLEDGED: Operator preferences saved.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to save preferences.');
    } finally {
      setBusy(false);
    }
  }

  async function handleExportData() {
    setBusy(true);
    setErrorMsg(null);
    try {
      const data = await exportPrivacyData();
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: 'application/json',
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `rogers-operator-export-${user?.id.slice(0, 8) || 'local'}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setStatusMsg('AFFIRMATIVE: Account data exported (decrypted API keys excluded).');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to export account data.');
    } finally {
      setBusy(false);
    }
  }

  async function handleSignOut() {
    setBusy(true);
    try {
      await logoutSession();
      onSignedOut();
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to sign out.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRevokeAll() {
    if (!window.confirm('Revoke all active sessions and sign out everywhere?')) return;
    setBusy(true);
    try {
      await revokeAllSessions();
      onSignedOut();
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to revoke sessions.');
    } finally {
      setBusy(false);
    }
  }

  async function handleDeleteAccount(e: React.FormEvent) {
    e.preventDefault();
    if (deleteConfirm !== 'DELETE') {
      setErrorMsg('Type DELETE in all caps to confirm permanent account deletion.');
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteAccount(deleteProjects);
      onSignedOut();
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to delete account.');
    } finally {
      setBusy(false);
    }
  }

  const renderAuthRequiredNotice = (area: string) => (
    <div className="p-5 rounded-xl border border-blue-600/30 bg-blue-600/10 space-y-3 text-xs">
      <div className="font-bold text-blue-500 uppercase tracking-wider">
        Google Authentication Required for {area}
      </div>
      <p className="text-[var(--rogers-text-muted)] leading-relaxed">
        You are currently operating in Local Tactical Mode. Sign in with your Google account
        to manage your Operator Profile, encrypted API Arsenal, and session security controls.
      </p>
      <button
        type="button"
        onClick={() => {
          onClose();
          onOpenGoogleAuth();
        }}
        className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold"
      >
        Open Google Sign-In
      </button>
    </div>
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-3 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-command-title"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl max-h-[90vh] flex flex-col rounded-2xl bg-[var(--rogers-surface)] text-[var(--rogers-text)] border border-[var(--rogers-border)] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Blue/Red/White Bar */}
        <div className="h-1 w-full flex">
          <div className="flex-1 bg-blue-600" />
          <div className="w-16 bg-red-600" />
          <div className="w-10 bg-white" />
        </div>

        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--rogers-border)]">
          <div>
            <h2 id="settings-command-title" className="text-base font-extrabold tracking-tight uppercase">
              Settings Command Centre
            </h2>
            <p className="text-xs text-[var(--rogers-text-muted)] font-mono">
              {user ? `${user.display_name} • ${user.email}` : 'LOCAL TACTICAL MODE'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings command centre"
            className="p-1.5 rounded-lg text-[var(--rogers-text-muted)] hover:bg-[var(--rogers-surface-elevated)] transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap gap-1.5 px-5 py-2.5 border-b border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/50">
          {tabs.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => {
                setActiveTab(t.key);
                setStatusMsg(null);
                setErrorMsg(null);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                activeTab === t.key
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-[var(--rogers-text-muted)] hover:bg-[var(--rogers-surface-elevated)]'
              }`}
            >
              {t.icon}
              <span>{t.label}</span>
            </button>
          ))}
        </div>

        {/* Feedback banners */}
        {(statusMsg || errorMsg) && (
          <div className="px-5 pt-3">
            {statusMsg && (
              <div className="p-2.5 rounded-lg bg-blue-600/10 border border-blue-500/30 text-xs text-blue-500 flex items-center gap-2 font-mono">
                <CheckCircle className="w-4 h-4 shrink-0" />
                <span>{statusMsg}</span>
              </div>
            )}
            {errorMsg && (
              <div className="p-2.5 rounded-lg bg-red-600/10 border border-red-500/30 text-xs text-red-500 flex items-center gap-2 font-mono">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}
          </div>
        )}

        {/* Body */}
        <div className="p-5 overflow-y-auto flex-1 space-y-5 text-sm">
          {/* A. OPERATOR PROFILE */}
          {activeTab === 'profile' && (
            !user ? renderAuthRequiredNotice('Operator Profile') : (
              <div className="space-y-5">
                <div className="flex items-center gap-4 p-4 rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/40">
                  {user.picture_url ? (
                    <img
                      src={user.picture_url}
                      alt={user.display_name}
                      className="w-14 h-14 rounded-full object-cover border-2 border-blue-500"
                    />
                  ) : (
                    <div className="w-14 h-14 rounded-full bg-blue-600 text-white font-bold text-xl flex items-center justify-center">
                      {user.display_name.slice(0, 1).toUpperCase()}
                    </div>
                  )}
                  <div className="min-w-0">
                    <div className="font-bold text-base truncate">{user.display_name}</div>
                    <div className="text-xs text-[var(--rogers-text-muted)] font-mono truncate">{user.email}</div>
                    <div className="text-[11px] font-mono text-blue-500 mt-0.5 uppercase">
                      CLEARANCE: {user.status} • ID: {user.id.slice(0, 8)}
                    </div>
                  </div>
                </div>

                <form onSubmit={handleSaveProfile} className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold mb-1">
                      Operator Display Name (ROGERS Preference)
                    </label>
                    <input
                      type="text"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                      required
                      maxLength={100}
                      className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-sm focus:outline-none focus:border-blue-500"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={busy}
                    className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold uppercase tracking-wider disabled:opacity-50"
                  >
                    Save Display Name
                  </button>
                </form>

                <div className="p-3.5 rounded-xl border border-[var(--rogers-border)] text-xs space-y-2">
                  <div className="font-semibold">Google Account Password &amp; Email Management</div>
                  <p className="text-[var(--rogers-text-muted)]">
                    ROGERS never stores Google passwords. To change your password or Google
                    account security settings, manage your account directly on Google.
                  </p>
                  <a
                    href="https://myaccount.google.com/security"
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 text-blue-500 hover:underline font-semibold"
                  >
                    <span>Manage Google Account Security</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                </div>
              </div>
            )
          )}

          {/* B. APPEARANCE */}
          {activeTab === 'appearance' && (
            <div className="space-y-4">
              <div className="text-xs text-[var(--rogers-text-muted)]">
                Select your strategic command visual mode. Theme preference persists across reloads.
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => onChangeTheme('dark')}
                  className={`p-4 rounded-xl border text-left transition-all flex items-center gap-3 ${
                    theme === 'dark'
                      ? 'border-blue-500 bg-blue-600/15 ring-1 ring-blue-500'
                      : 'border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)]'
                  }`}
                >
                  <Moon className="w-5 h-5 text-blue-500" />
                  <div>
                    <div className="font-bold text-sm">Night Mode (War Room)</div>
                    <div className="text-xs text-[var(--rogers-text-muted)]">
                      Deep command navy with high-contrast blue, red &amp; white telemetry
                    </div>
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => onChangeTheme('light')}
                  className={`p-4 rounded-xl border text-left transition-all flex items-center gap-3 ${
                    theme === 'light'
                      ? 'border-blue-500 bg-blue-600/15 ring-1 ring-blue-500'
                      : 'border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)]'
                  }`}
                >
                  <Sun className="w-5 h-5 text-red-500" />
                  <div>
                    <div className="font-bold text-sm">Day Mode (Tactical Bright)</div>
                    <div className="text-xs text-[var(--rogers-text-muted)]">
                      Crisp shield-white surfaces with command blue &amp; mission red accents
                    </div>
                  </div>
                </button>
              </div>
            </div>
          )}

          {/* C. API ARSENAL */}
          {activeTab === 'arsenal' && (
            !user ? renderAuthRequiredNotice('API Arsenal') : (
              <div className="space-y-5">
                <form
                  onSubmit={handleAddCredential}
                  className="p-4 rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/40 space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-bold text-blue-500 uppercase tracking-wider">
                      Add Encrypted Provider Key (AES-256-GCM)
                    </div>
                    <button
                      type="button"
                      onClick={handleRotateDek}
                      disabled={busy}
                      className="text-xs px-2.5 py-1 rounded border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] flex items-center gap-1"
                    >
                      <RefreshCw className="w-3 h-3" />
                      <span>Rotate DEK</span>
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs text-[var(--rogers-text-muted)] mb-1">Provider</label>
                      <select
                        value={newProvider}
                        onChange={(e) => setNewProvider(e.target.value as SupportedProvider)}
                        className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs"
                      >
                        {PROVIDERS.map((p) => (
                          <option key={p.value} value={p.value}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs text-[var(--rogers-text-muted)] mb-1">Label</label>
                      <input
                        type="text"
                        value={newLabel}
                        onChange={(e) => setNewLabel(e.target.value)}
                        placeholder="e.g., Tactical Gemini Key"
                        required
                        className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs text-[var(--rogers-text-muted)] mb-1">
                      {newProvider === 'cloudflare' ? 'Cloudflare API Token' : 'API Key'} (encrypted at rest; never stored in browser storage)
                    </label>
                    <input
                      type="password"
                      autoComplete="new-password"
                      value={newApiKey}
                      onChange={(e) => setNewApiKey(e.target.value)}
                      placeholder={newProvider === 'cloudflare' ? 'Paste Cloudflare API token' : 'Paste provider API key'}
                      required
                      className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                    />
                  </div>

                  {newProvider === 'cloudflare' && (
                    <div>
                      <label className="block text-xs text-[var(--rogers-text-muted)] mb-1">
                        Cloudflare Account ID (required &amp; encrypted at rest)
                      </label>
                      <input
                        type="password"
                        autoComplete="off"
                        value={newAccountId}
                        onChange={(e) => setNewAccountId(e.target.value)}
                        placeholder="Paste Cloudflare Account ID"
                        required
                        className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                      />
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={busy}
                    className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold uppercase tracking-wider flex items-center gap-1.5 disabled:opacity-50"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Secure &amp; Store Key</span>
                  </button>
                </form>

                <div className="space-y-2">
                  <div className="text-xs font-bold text-[var(--rogers-text-muted)] uppercase tracking-wider">
                    Vault Credentials ({credentials.length})
                  </div>
                  {credentials.length === 0 ? (
                    <div className="p-4 rounded-xl border border-[var(--rogers-border)] text-xs text-[var(--rogers-text-muted)]">
                      No API credentials stored in your vault yet.
                    </div>
                  ) : (
                    credentials.map((cred) => (
                      <div
                        key={cred.id}
                        className="p-3.5 rounded-xl border border-[var(--rogers-border)] space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <div className="text-xs font-bold flex items-center gap-2">
                              <span>{cred.label}</span>
                              <span className="px-2 py-0.5 rounded bg-blue-600/15 text-blue-500 border border-blue-500/30 font-mono uppercase text-[10px]">
                                {cred.provider}
                              </span>
                              <span className="text-[10px] text-[var(--rogers-text-muted)] font-mono">
                                v{cred.key_version}
                              </span>
                            </div>
                            <div className="text-xs font-mono text-[var(--rogers-text-muted)] mt-0.5 flex items-center gap-2 flex-wrap">
                              <span>{cred.masked_key}</span>
                              {cred.has_account_id && (
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-500/15 border border-slate-500/30">
                                  ACCOUNT ID STORED
                                </span>
                              )}
                              {verificationMap[cred.id] && (
                                <span
                                  className={`text-[10px] px-1.5 py-0.5 rounded font-semibold uppercase ${
                                    verificationMap[cred.id].status === 'accepted'
                                      ? 'bg-blue-600/15 text-blue-500 border border-blue-500/30'
                                      : verificationMap[cred.id].status === 'rejected'
                                      ? 'bg-red-600/15 text-red-500 border border-red-500/30'
                                      : 'bg-amber-500/15 text-amber-500 border border-amber-500/30'
                                  }`}
                                >
                                  {verificationMap[cred.id].status === 'accepted'
                                    ? 'ACCEPTED'
                                    : verificationMap[cred.id].status === 'rejected'
                                    ? 'REJECTED'
                                    : 'INCONCLUSIVE'}
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleTestCredential(cred.id)}
                              disabled={busy}
                              className="px-2.5 py-1 rounded border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] text-xs font-semibold"
                            >
                              Verify
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingId(editingId === cred.id ? null : cred.id);
                                setEditLabel(cred.label);
                                setEditKey('');
                                setEditAccountId('');
                              }}
                              className="px-2.5 py-1 rounded border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] text-xs font-semibold"
                            >
                              Update
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteCredential(cred.id, cred.label)}
                              disabled={busy}
                              className="px-2.5 py-1 rounded bg-red-600/15 hover:bg-red-600/25 text-xs text-red-500 border border-red-500/30 font-semibold"
                            >
                              Delete
                            </button>
                          </div>
                        </div>

                        {editingId === cred.id && (
                          <div className="pt-2 border-t border-[var(--rogers-border)] grid grid-cols-1 sm:grid-cols-2 gap-2">
                            <input
                              type="text"
                              value={editLabel}
                              onChange={(e) => setEditLabel(e.target.value)}
                              placeholder="New label"
                              className="px-2.5 py-1.5 rounded bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs"
                            />
                            <input
                              type="password"
                              autoComplete="new-password"
                              value={editKey}
                              onChange={(e) => setEditKey(e.target.value)}
                              placeholder="New API key (optional)"
                              className="px-2.5 py-1.5 rounded bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                            />
                            {cred.provider === 'cloudflare' && (
                              <input
                                type="password"
                                autoComplete="off"
                                value={editAccountId}
                                onChange={(e) => setEditAccountId(e.target.value)}
                                placeholder="New Cloudflare Account ID (optional)"
                                className="px-2.5 py-1.5 rounded bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono sm:col-span-2"
                              />
                            )}
                            <div className="sm:col-span-2 flex gap-2">
                              <button
                                type="button"
                                onClick={() => handleUpdateCredential(cred.id)}
                                disabled={busy}
                                className="px-3 py-1 rounded bg-blue-600 text-white text-xs font-semibold"
                              >
                                Save Changes
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingId(null)}
                                className="px-3 py-1 rounded border border-[var(--rogers-border)] text-xs"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            )
          )}

          {/* D. AI TEAM & OPERATING MODES */}
          {activeTab === 'team' && <AITeamConfigPanel />}

          {/* E. SECURITY */}
          {activeTab === 'security' && (
            !user ? renderAuthRequiredNotice('Security & Session Controls') : (
              <div className="space-y-5">
                <div className="p-4 rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/40 space-y-2 text-xs">
                  <div className="font-bold uppercase tracking-wider text-blue-500">
                    Session &amp; Privacy Status
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 font-mono">
                    <div>Sessions: {summary?.active_sessions_count ?? '—'}</div>
                    <div>Keys: {summary?.encrypted_credentials_count ?? '—'}</div>
                    <div>Projects: {summary?.owned_projects_count ?? '—'}</div>
                    <div>Logs: {summary?.audit_events_count ?? '—'}</div>
                  </div>
                  <p className="text-[var(--rogers-text-muted)]">{summary?.backup_retention_policy}</p>
                </div>

                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    onClick={handleSignOut}
                    disabled={busy}
                    className="px-3.5 py-2 rounded-lg border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] text-xs font-semibold flex items-center gap-1.5"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>Sign Out (Retreat)</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleRevokeAll}
                    disabled={busy}
                    className="px-3.5 py-2 rounded-lg bg-red-600/15 hover:bg-red-600/25 text-red-500 border border-red-500/30 text-xs font-semibold"
                  >
                    Revoke All Sessions
                  </button>
                  <button
                    type="button"
                    onClick={handleExportData}
                    disabled={busy}
                    className="px-3.5 py-2 rounded-lg bg-blue-600/15 hover:bg-blue-600/25 text-blue-500 border border-blue-500/30 text-xs font-semibold flex items-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Export Account Data (JSON)</span>
                  </button>
                </div>

                <form
                  onSubmit={handleDeleteAccount}
                  className="p-4 rounded-xl border border-red-600/40 bg-red-600/10 space-y-3"
                >
                  <div className="text-xs font-bold text-red-500 uppercase tracking-wider">
                    Permanent Account &amp; Vault Deletion
                  </div>
                  <label className="flex items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={deleteProjects}
                      onChange={(e) => setDeleteProjects(e.target.checked)}
                    />
                    <span>Also delete all ROGERS projects and files owned by my account</span>
                  </label>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={deleteConfirm}
                      onChange={(e) => setDeleteConfirm(e.target.value)}
                      placeholder="Type DELETE to confirm"
                      className="px-3 py-1.5 rounded-lg bg-[var(--rogers-bg)] border border-red-500/40 text-xs font-mono"
                    />
                    <button
                      type="submit"
                      disabled={busy || deleteConfirm !== 'DELETE'}
                      className="px-4 py-1.5 rounded-lg bg-red-600 hover:bg-red-500 text-white text-xs font-bold uppercase disabled:opacity-40"
                    >
                      Abort &amp; Delete Account
                    </button>
                  </div>
                </form>
              </div>
            )
          )}

          {/* E. PREFERENCES */}
          {activeTab === 'preferences' && (
            !user ? renderAuthRequiredNotice('Operator Preferences') : (
              <form onSubmit={handleSavePreferences} className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-[var(--rogers-text-muted)] mb-1">
                      Default AI Provider
                    </label>
                    <input
                      type="text"
                      value={defaultProvider}
                      onChange={(e) => setDefaultProvider(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-[var(--rogers-text-muted)] mb-1">
                      Default Model
                    </label>
                    <input
                      type="text"
                      value={defaultModel}
                      onChange={(e) => setDefaultModel(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg bg-[var(--rogers-bg)] border border-[var(--rogers-border)] text-xs font-mono"
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold uppercase tracking-wider disabled:opacity-50"
                >
                  Save Preferences
                </button>
              </form>
            )
          )}
        </div>
      </div>
    </div>
  );
};
