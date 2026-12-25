import React, { useEffect, useState } from 'react';
import {
  Sliders,
  Palette,
  Cpu,
  KeyRound,
  User,
  Shield,
  Bell,
  Accessibility,
  CheckCircle2,
  AlertTriangle,
  Plus,
  RefreshCw,
  LogOut,
  Download,
  Trash2,
} from 'lucide-react';
import {
  addCredential,
  deleteCredential,
  exportPrivacyData,
  getPrivacyDataSummary,
  listCredentials,
  logoutSession,
  revokeAllSessions,
  rotateVaultDek,
  testCredential,
  updatePreferences,
  updateProfile,
} from '../../api/rogers';
import {
  AVENGERS_DIALOGUES,
  IdentityId,
  ROGERS_IDENTITIES,
  RogersAppPreferences,
} from '../../design/tokens';
import {
  CredentialMetadata,
  PrivacyDataSummary,
  SupportedProvider,
  UserPreferences,
  UserProfilePublic,
  WorkspaceId,
} from '../../types';
import { AITeamConfigPanel } from '../AITeamConfigPanel';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';

type SettingsSection =
  | 'general'
  | 'appearance'
  | 'providers'
  | 'vault'
  | 'account'
  | 'security'
  | 'notifications'
  | 'accessibility';

interface SettingsWorkspaceProps {
  user: UserProfilePublic | null;
  backendPreferences: UserPreferences | null;
  appPreferences: RogersAppPreferences;
  theme: 'light' | 'dark' | 'system';
  onChangeTheme: (theme: 'light' | 'dark' | 'system') => void;
  activeIdentity?: IdentityId;
  onChangeIdentity?: (id: IdentityId) => void;
  onUpdateAppPreferences: (partial: Partial<RogersAppPreferences>) => void;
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

export const SettingsWorkspace: React.FC<SettingsWorkspaceProps> = ({
  user,
  backendPreferences,
  appPreferences,
  theme,
  onChangeTheme,
  activeIdentity = 'steve_rogers',
  onChangeIdentity,
  onUpdateAppPreferences,
  onOpenGoogleAuth,
  onUserUpdated,
  onPreferencesUpdated,
  onSignedOut,
}) => {
  const [section, setSection] = useState<SettingsSection>('general');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [displayName, setDisplayName] = useState(user?.display_name || '');
  const [defaultProvider, setDefaultProvider] = useState(
    backendPreferences?.default_ai_provider || 'builtin'
  );
  const [defaultModel, setDefaultModel] = useState(backendPreferences?.default_model || '');

  const [credentials, setCredentials] = useState<CredentialMetadata[]>([]);
  const [newProvider, setNewProvider] = useState<SupportedProvider>('openai');
  const [newLabel, setNewLabel] = useState('');
  const [newApiKey, setNewApiKey] = useState('');
  const [newAccountId, setNewAccountId] = useState('');
  const [privacySummary, setPrivacySummary] = useState<PrivacyDataSummary | null>(null);

  useEffect(() => {
    setDisplayName(user?.display_name || '');
  }, [user]);

  useEffect(() => {
    if (!user) return;
    if (section === 'vault') {
      void listCredentials().then(setCredentials).catch(() => {});
    } else if (section === 'security') {
      void getPrivacyDataSummary().then(setPrivacySummary).catch(() => {});
    }
  }, [user, section]);

  const navItems: { id: SettingsSection; label: string; icon: React.FC<{ className?: string }> }[] = [
    { id: 'general', label: 'General', icon: Sliders },
    { id: 'appearance', label: 'Appearance', icon: Palette },
    { id: 'providers', label: 'AI Providers', icon: Cpu },
    { id: 'vault', label: 'API Key Vault', icon: KeyRound },
    { id: 'account', label: 'Account', icon: User },
    { id: 'security', label: 'Security & Privacy', icon: Shield },
    { id: 'notifications', label: 'Notifications', icon: Bell },
    { id: 'accessibility', label: 'Accessibility', icon: Accessibility },
  ];

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await updateProfile(displayName.trim());
      onUserUpdated(updated);
      setStatusMsg('Profile updated.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to update profile.');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveBackendPrefs = async () => {
    if (!user) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const updated = await updatePreferences({
        default_ai_provider: defaultProvider,
        default_model: defaultModel || undefined,
      });
      onPreferencesUpdated(updated);
      setStatusMsg('Default provider preferences saved.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to save preferences.');
    } finally {
      setBusy(false);
    }
  };

  const handleAddCredential = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newLabel.trim() || !newApiKey.trim()) {
      setErrorMsg('Provider label and API key are required.');
      return;
    }
    if (newProvider === 'cloudflare' && !newAccountId.trim()) {
      setErrorMsg('Cloudflare Account ID is required.');
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const created = await addCredential(
        newProvider,
        newLabel.trim(),
        newApiKey.trim(),
        newProvider === 'cloudflare' ? newAccountId.trim() : undefined
      );
      setCredentials((prev) => [created, ...prev]);
      setNewLabel('');
      setNewApiKey('');
      setNewAccountId('');
      setStatusMsg(`Encrypted credential '${created.label}' stored in vault.`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to add credential.');
    } finally {
      setBusy(false);
    }
  };

  const handleTestCredential = async (id: string) => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await testCredential(id);
      setStatusMsg(`${res.provider.toUpperCase()}: ${res.message}`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Credential test failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteCredential = async (id: string) => {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteCredential(id);
      setCredentials((prev) => prev.filter((c) => c.id !== id));
      setStatusMsg('Credential deleted from vault.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to delete credential.');
    } finally {
      setBusy(false);
    }
  };

  const handleRotateDek = async () => {
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await rotateVaultDek();
      setStatusMsg(`Vault encryption key rotated to version ${res.key_version}.`);
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to rotate vault key.');
    } finally {
      setBusy(false);
    }
  };

  const handleExportPrivacy = async () => {
    try {
      const data = await exportPrivacyData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'rogers_privacy_export.json';
      a.click();
      URL.revokeObjectURL(url);
      setStatusMsg('Privacy data exported.');
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to export privacy data.');
    }
  };

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="SETTINGS COMMAND CENTRE // FULL-PAGE CONFIGURATION"
        title="Settings"
        description="Manage workspace preferences, typography, AI providers, encrypted API Key Vault, account, and accessibility."
        accentColor="slate"
        badge={
          <StatusBadge tone={user ? 'blue' : 'neutral'}>
            <span>{user ? `Signed in: ${user.display_name}` : 'Local Tactical Mode'}</span>
          </StatusBadge>
        }
      />

      {statusMsg && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-[15px] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      {errorMsg && (
        <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-900 text-[15px] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-red-700 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Settings Navigation */}
        <GlassPanel className="p-3 space-y-1 h-fit">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setSection(item.id);
                  setStatusMsg(null);
                  setErrorMsg(null);
                }}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-[15px] font-medium transition-colors ${
                  active
                    ? 'bg-slate-800 text-white'
                    : 'text-slate-700 hover:bg-slate-100'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </GlassPanel>

        {/* Settings Content */}
        <div className="lg:col-span-3 space-y-5">
          {section === 'general' && (
            <GlassPanel className="p-6 space-y-5">
              <h2 className="text-[22px] font-bold text-slate-900">General Preferences</h2>
              <div className="space-y-4 text-[15px]">
                <div>
                  <label className="block font-semibold text-slate-800 mb-1.5">
                    Default Startup Workspace
                  </label>
                  <select
                    value={appPreferences.defaultWorkspace}
                    onChange={(e) =>
                      onUpdateAppPreferences({ defaultWorkspace: e.target.value as WorkspaceId })
                    }
                    className="w-full max-w-md px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white text-slate-900"
                  >
                    <option value="command">Command Center</option>
                    <option value="design">Design & Architecture</option>
                    <option value="development">Development</option>
                    <option value="testing">Testing & QA</option>
                    <option value="live_progress">Live Mission Progress</option>
                  </select>
                </div>

                <label className="flex items-center justify-between p-4 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
                  <div>
                    <div className="font-semibold text-slate-900">Dashboard Avengers Command Tips</div>
                    <div className="text-[14px] text-slate-600">
                      Show occasional non-intrusive Avengers command messages on the dashboard.
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={appPreferences.easterEggsEnabled}
                    onChange={(e) =>
                      onUpdateAppPreferences({ easterEggsEnabled: e.target.checked })
                    }
                    className="w-5 h-5 accent-blue-700"
                  />
                </label>
              </div>
            </GlassPanel>
          )}

          {section === 'appearance' && (
            <GlassPanel className="p-6 space-y-5">
              <h2 className="text-[1.375rem] font-bold text-slate-900 dark:text-slate-100">
                Appearance, Theme & Typography
              </h2>
              <div className="space-y-4 text-[15px]">
                <div>
                  <label className="block font-semibold text-slate-800 dark:text-slate-200 mb-1.5">
                    Color Theme
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {(['light', 'dark', 'system'] as const).map((t) => (
                      <button
                        key={t}
                        type="button"
                        onClick={async () => {
                          onChangeTheme(t);
                          if (user) {
                            try {
                              const updated = await updatePreferences({ theme: t });
                              onPreferencesUpdated(updated);
                            } catch {
                              // local theme still applied
                            }
                          }
                        }}
                        className={`px-4 py-2 rounded-xl border font-semibold capitalize transition-colors ${
                          theme === t
                            ? 'identity-accent-bg border-transparent'
                            : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700'
                        }`}
                      >
                        {t === 'light' ? 'Light Mode' : t === 'dark' ? 'Dark Mode' : 'System'}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block font-semibold text-slate-800 dark:text-slate-200 mb-1.5">
                    Typography Scale
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {(['standard', 'comfortable', 'large'] as const).map((sz) => (
                      <button
                        key={sz}
                        type="button"
                        onClick={() => onUpdateAppPreferences({ fontSize: sz })}
                        className={`px-4 py-2 rounded-xl border font-semibold capitalize ${
                          appPreferences.fontSize === sz
                            ? 'identity-accent-bg border-transparent'
                            : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700'
                        }`}
                      >
                        {sz}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block font-semibold text-slate-800 dark:text-slate-200 mb-1.5">
                    Interface Density
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {(['comfortable', 'compact'] as const).map((d) => (
                      <button
                        key={d}
                        type="button"
                        onClick={() => onUpdateAppPreferences({ density: d })}
                        className={`px-4 py-2 rounded-xl border font-semibold capitalize ${
                          appPreferences.density === d
                            ? 'identity-accent-bg border-transparent'
                            : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-700'
                        }`}
                      >
                        {d}
                      </button>
                    ))}
                  </div>
                </div>

                {onChangeIdentity && (
                  <div className="pt-3 border-t border-slate-200 dark:border-slate-700 space-y-2.5">
                    <div>
                      <label className="block font-semibold text-slate-800 dark:text-slate-200">
                        Global Operational Identity (12 Themes)
                      </label>
                      <p className="text-xs text-slate-600 dark:text-slate-400">
                        Each Avenger has a primary identity and an alternate operational mode. Selecting one updates the global accent tokens across the entire app without creating another agent.
                      </p>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                      {ROGERS_IDENTITIES.map((spec) => {
                        const active = activeIdentity === spec.id;
                        return (
                          <button
                            key={spec.id}
                            type="button"
                            onClick={() => onChangeIdentity(spec.id)}
                            className={`text-left p-3 rounded-xl border transition-colors ${
                              active
                                ? 'identity-accent-soft border-2 font-semibold'
                                : 'bg-white dark:bg-slate-800/70 border-slate-200 dark:border-slate-700 hover:border-slate-400 dark:hover:border-slate-500'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="flex items-center gap-1.5">
                                <span
                                  className="w-3 h-3 rounded-full shrink-0"
                                  style={{ backgroundColor: spec.primaryHex }}
                                />
                                <span
                                  className="w-2 h-2 rounded-full shrink-0"
                                  style={{ backgroundColor: spec.secondaryHex }}
                                />
                              </span>
                              <span className="text-[10px] font-mono uppercase text-slate-500 dark:text-slate-400">
                                {spec.modeType === 'alternate' ? 'ALT' : 'PRIMARY'}
                              </span>
                            </div>
                            <div className="text-sm font-bold text-slate-900 dark:text-slate-100 mt-1.5">
                              {spec.identityLabel}
                            </div>
                            <div className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
                              {spec.characterName}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </GlassPanel>
          )}

          {section === 'providers' && (
            <div className="space-y-5">
              {user && (
                <GlassPanel className="p-6 space-y-4">
                  <h2 className="text-[20px] font-bold text-slate-900">Default Provider & Model</h2>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm font-semibold text-slate-700 mb-1">
                        Default AI Provider
                      </label>
                      <input
                        type="text"
                        value={defaultProvider}
                        onChange={(e) => setDefaultProvider(e.target.value)}
                        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white"
                      />
                    </div>
                    <div>
                      <label className="block text-sm font-semibold text-slate-700 mb-1">
                        Default Model
                      </label>
                      <input
                        type="text"
                        value={defaultModel}
                        onChange={(e) => setDefaultModel(e.target.value)}
                        placeholder="e.g. gpt-4o, gemini-2.5-flash"
                        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white"
                      />
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleSaveBackendPrefs}
                    className="px-4 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[15px] font-semibold"
                  >
                    Save Provider Defaults
                  </button>
                </GlassPanel>
              )}

              <GlassPanel className="p-6">
                <AITeamConfigPanel />
              </GlassPanel>
            </div>
          )}

          {section === 'vault' && (
            <GlassPanel className="p-6 space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <h2 className="text-[22px] font-bold text-slate-900">Encrypted API Key Vault</h2>
                  <p className="text-[14px] text-slate-600">
                    {AVENGERS_DIALOGUES.securityPrivacy} Stored keys are encrypted at rest and never displayed in full.
                  </p>
                </div>
                {user && (
                  <button
                    type="button"
                    onClick={handleRotateDek}
                    disabled={busy}
                    className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-sm font-semibold flex items-center gap-1.5"
                  >
                    <RefreshCw className="w-4 h-4" />
                    <span>Rotate Vault Key</span>
                  </button>
                )}
              </div>

              {!user ? (
                <div className="p-5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                  <p className="text-[15px] text-slate-700">
                    Sign in with Google to manage your encrypted per-user API credentials.
                  </p>
                  <button
                    type="button"
                    onClick={onOpenGoogleAuth}
                    className="px-4 py-2 rounded-xl bg-blue-700 text-white text-[15px] font-semibold"
                  >
                    Sign in with Google
                  </button>
                </div>
              ) : (
                <>
                  <form onSubmit={handleAddCredential} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <select
                        value={newProvider}
                        onChange={(e) => setNewProvider(e.target.value as SupportedProvider)}
                        className="px-3 py-2.5 rounded-xl border border-slate-300 bg-white text-[14px]"
                      >
                        {PROVIDERS.map((p) => (
                          <option key={p.value} value={p.value}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        value={newLabel}
                        onChange={(e) => setNewLabel(e.target.value)}
                        placeholder="Label (e.g. Production OpenAI)"
                        className="px-3 py-2.5 rounded-xl border border-slate-300 bg-white text-[14px]"
                      />
                      <input
                        type="password"
                        value={newApiKey}
                        onChange={(e) => setNewApiKey(e.target.value)}
                        placeholder="API Key"
                        className="px-3 py-2.5 rounded-xl border border-slate-300 bg-white text-[14px]"
                      />
                    </div>
                    {newProvider === 'cloudflare' && (
                      <input
                        type="text"
                        value={newAccountId}
                        onChange={(e) => setNewAccountId(e.target.value)}
                        placeholder="Cloudflare Account ID"
                        className="w-full px-3 py-2.5 rounded-xl border border-slate-300 bg-white text-[14px]"
                      />
                    )}
                    <button
                      type="submit"
                      disabled={busy}
                      className="px-4 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[14px] font-semibold inline-flex items-center gap-1.5"
                    >
                      <Plus className="w-4 h-4" />
                      <span>Add Encrypted Credential</span>
                    </button>
                  </form>

                  <div className="space-y-2.5">
                    {credentials.map((cred) => (
                      <div
                        key={cred.id}
                        className="p-3.5 rounded-xl bg-white border border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                      >
                        <div>
                          <div className="font-semibold text-slate-900">
                            {cred.label}{' '}
                            <span className="text-xs font-mono text-blue-700 uppercase">
                              ({cred.provider})
                            </span>
                          </div>
                          <div className="text-[13px] font-mono text-slate-500">
                            {cred.masked_key} • v{cred.key_version}
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => handleTestCredential(cred.id)}
                            className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-sm font-medium"
                          >
                            Test
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteCredential(cred.id)}
                            className="px-3 py-1.5 rounded-lg text-red-700 hover:bg-red-50 text-sm font-medium inline-flex items-center gap-1"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            <span>Delete</span>
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </GlassPanel>
          )}

          {section === 'account' && (
            <GlassPanel className="p-6 space-y-5">
              <h2 className="text-[22px] font-bold text-slate-900">Account</h2>
              {!user ? (
                <div className="space-y-3">
                  <p className="text-[15px] text-slate-600">
                    You are currently operating in Local Tactical Mode. Sign in with Google to sync your profile and vault.
                  </p>
                  <button
                    type="button"
                    onClick={onOpenGoogleAuth}
                    className="px-4 py-2.5 rounded-xl bg-blue-700 text-white text-[15px] font-semibold"
                  >
                    Sign in with Google
                  </button>
                </div>
              ) : (
                <div className="space-y-4">
                  <form onSubmit={handleSaveProfile} className="space-y-3 max-w-md">
                    <div>
                      <label className="block text-sm font-semibold text-slate-700 mb-1">
                        Email
                      </label>
                      <input
                        type="text"
                        value={user.email}
                        disabled
                        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-100 text-slate-600"
                      />
                    </div>
                    <div>
                      <label className="block text-sm font-semibold text-slate-700 mb-1">
                        Display Name
                      </label>
                      <input
                        type="text"
                        value={displayName}
                        onChange={(e) => setDisplayName(e.target.value)}
                        className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 bg-white"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={busy}
                      className="px-4 py-2 rounded-xl bg-blue-700 text-white text-[15px] font-semibold"
                    >
                      Save Profile
                    </button>
                  </form>

                  <div className="pt-4 border-t border-slate-200">
                    <button
                      type="button"
                      onClick={async () => {
                        await logoutSession();
                        onSignedOut();
                      }}
                      className="px-4 py-2 rounded-xl border border-red-300 text-red-700 hover:bg-red-50 text-[15px] font-semibold inline-flex items-center gap-2"
                    >
                      <LogOut className="w-4 h-4" />
                      <span>Sign Out</span>
                    </button>
                  </div>
                </div>
              )}
            </GlassPanel>
          )}

          {section === 'security' && (
            <GlassPanel className="p-6 space-y-5">
              <h2 className="text-[22px] font-bold text-slate-900">Security & Privacy</h2>
              <p className="text-[15px] text-slate-600">
                {AVENGERS_DIALOGUES.securityPrivacy} Sessions are protected with HttpOnly cookies and CSRF tokens.
              </p>
              {user && privacySummary && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[14px]">
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="text-xs font-mono text-slate-500">SESSIONS</div>
                    <div className="text-lg font-bold text-slate-900">{privacySummary.active_sessions_count}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="text-xs font-mono text-slate-500">VAULT KEYS</div>
                    <div className="text-lg font-bold text-slate-900">{privacySummary.encrypted_credentials_count}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="text-xs font-mono text-slate-500">PROJECTS</div>
                    <div className="text-lg font-bold text-slate-900">{privacySummary.owned_projects_count}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="text-xs font-mono text-slate-500">AUDIT EVENTS</div>
                    <div className="text-lg font-bold text-slate-900">{privacySummary.audit_events_count}</div>
                  </div>
                </div>
              )}
              {user && (
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={handleExportPrivacy}
                    className="px-4 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-[14px] font-semibold inline-flex items-center gap-2"
                  >
                    <Download className="w-4 h-4" />
                    <span>Export My Data</span>
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await revokeAllSessions();
                      onSignedOut();
                    }}
                    className="px-4 py-2 rounded-xl border border-red-300 text-red-700 hover:bg-red-50 text-[14px] font-semibold"
                  >
                    Revoke All Sessions
                  </button>
                </div>
              )}
            </GlassPanel>
          )}

          {section === 'notifications' && (
            <GlassPanel className="p-6 space-y-4">
              <h2 className="text-[22px] font-bold text-slate-900">Notifications & Alerts</h2>
              <label className="flex items-center justify-between p-4 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
                <div>
                  <div className="font-semibold text-slate-900">Red Siren Audio Chime (Optional)</div>
                  <div className="text-[14px] text-slate-600">
                    Muted by default. When enabled, plays a restrained tone when a Red Siren alert is triggered.
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={appPreferences.sirenSoundEnabled}
                  onChange={(e) =>
                    onUpdateAppPreferences({ sirenSoundEnabled: e.target.checked })
                  }
                  className="w-5 h-5 accent-blue-700"
                />
              </label>
            </GlassPanel>
          )}

          {section === 'accessibility' && (
            <GlassPanel className="p-6 space-y-4">
              <h2 className="text-[22px] font-bold text-slate-900">Accessibility</h2>
              <label className="flex items-center justify-between p-4 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
                <div>
                  <div className="font-semibold text-slate-900">Reduced Motion</div>
                  <div className="text-[14px] text-slate-600">
                    Disable pulse animations and transitions across all workspaces and Red Siren indicators.
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={appPreferences.reducedMotion}
                  onChange={(e) =>
                    onUpdateAppPreferences({ reducedMotion: e.target.checked })
                  }
                  className="w-5 h-5 accent-blue-700"
                />
              </label>
            </GlassPanel>
          )}
        </div>
      </div>
    </div>
  );
};
