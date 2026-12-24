import React, { useEffect, useState } from 'react';
import {
  Bug,
  Download,
  History,
  Loader2,
  Package,
  Terminal,
  Wrench,
} from 'lucide-react';
import {
  createDeliveryPackage,
  getDownloadPackageUrl,
  getProjectInstallGuide,
  listBugReports,
  listDeliveryVersions,
  submitBugReport,
} from '../api/rogers';
import { Project } from '../types';
import { GlassPanel, StatusBadge } from './ui/CommandPrimitives';

interface PostDeliverySupportPanelProps {
  project: Project;
  onRefreshProject?: () => void;
}

export const PostDeliverySupportPanel: React.FC<PostDeliverySupportPanelProps> = ({
  project,
  onRefreshProject,
}) => {
  const [activeTab, setActiveTab] = useState<'delivery' | 'install' | 'support'>('delivery');
  const [versions, setVersions] = useState<Array<Record<string, any>>>([]);
  const [guide, setGuide] = useState<{ version: string; steps: Array<Record<string, any>> } | null>(null);
  const [bugs, setBugs] = useState<Array<Record<string, any>>>([]);
  const [isPackaging, setIsPackaging] = useState(false);
  const [packageError, setPackageError] = useState<string | null>(null);

  // Bug report form state
  const [bugCategory, setBugCategory] = useState('functional_bug');
  const [bugVersion, setBugVersion] = useState('v1.0.0');
  const [bugDescription, setBugDescription] = useState('');
  const [bugError, setBugError] = useState('');
  const [bugLogs, setBugLogs] = useState('');
  const [isSubmittingBug, setIsSubmittingBug] = useState(false);
  const [supportStatus, setSupportStatus] = useState<string | null>(null);

  const loadDeliveryData = async () => {
    try {
      const [verRes, guideRes, bugRes] = await Promise.all([
        listDeliveryVersions(project.id).catch(() => ({ versions: [] })),
        getProjectInstallGuide(project.id).catch(() => null),
        listBugReports(project.id).catch(() => ({ bug_reports: [] })),
      ]);
      setVersions(verRes.versions || []);
      if (verRes.versions?.length) {
        setBugVersion(verRes.versions[verRes.versions.length - 1].version);
      }
      if (guideRes) setGuide(guideRes);
      setBugs(bugRes.bug_reports || []);
    } catch {
      // ignore transient errors
    }
  };

  useEffect(() => {
    void loadDeliveryData();
  }, [project.id]);

  const handlePackage = async () => {
    setIsPackaging(true);
    setPackageError(null);
    try {
      await createDeliveryPackage(project.id);
      await loadDeliveryData();
      onRefreshProject?.();
    } catch (err) {
      setPackageError(err instanceof Error ? err.message : 'Packaging failed.');
    } finally {
      setIsPackaging(false);
    }
  };

  const handleBugSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bugDescription.trim()) return;
    setIsSubmittingBug(true);
    setSupportStatus(null);
    try {
      const res = await submitBugReport(project.id, {
        version: bugVersion,
        category: bugCategory,
        description: bugDescription.trim(),
        error_message: bugError.trim() || undefined,
        logs: bugLogs.trim() || undefined,
        auto_repair: true,
      });
      setSupportStatus(
        res.new_version
          ? `Resolved & packaged ${res.new_version} (triaged to ${(res.triaged_agents || []).join(', ')})`
          : `Report ${res.report_id}: ${res.status}`
      );
      setBugDescription('');
      setBugError('');
      setBugLogs('');
      await loadDeliveryData();
      onRefreshProject?.();
    } catch (err) {
      setSupportStatus(err instanceof Error ? err.message : 'Failed to submit bug report.');
    } finally {
      setIsSubmittingBug(false);
    }
  };

  return (
    <GlassPanel className="p-5 sm:p-6 space-y-4" data-testid="post-delivery-panel">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="text-xs font-mono font-bold uppercase tracking-wider text-blue-700 dark:text-blue-400">
            PROJECT DELIVERY // LIFECYCLE SUPPORT
          </div>
          <h2 className="text-[20px] font-bold text-slate-900 dark:text-slate-100">
            ZIP Delivery, Setup Guide & Post-Delivery Support
          </h2>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setActiveTab('delivery')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
              activeTab === 'delivery'
                ? 'bg-blue-700 text-white border-blue-700'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600'
            }`}
          >
            ZIP & Versions ({versions.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('install')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
              activeTab === 'install'
                ? 'bg-blue-700 text-white border-blue-700'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600'
            }`}
          >
            Install Guide
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('support')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
              activeTab === 'support'
                ? 'bg-emerald-700 text-white border-emerald-700'
                : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-300 dark:border-slate-600'
            }`}
          >
            Report a Bug ({bugs.length})
          </button>
        </div>
      </div>

      {activeTab === 'delivery' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-slate-50 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-700">
            <div className="space-y-1">
              <div className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <Package className="w-4 h-4 text-blue-700 dark:text-blue-400" />
                <span>{project.name} — Verified Release Archives</span>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                Packages source, tests, README, SETUP_GUIDE.md, and VERIFICATION_REPORT.md with SHA-256 & extraction verification.
              </p>
            </div>
            <button
              type="button"
              disabled={isPackaging}
              onClick={handlePackage}
              className="px-4 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-sm font-semibold flex items-center gap-2"
            >
              {isPackaging ? <Loader2 className="w-4 h-4 animate-spin" /> : <Package className="w-4 h-4" />}
              <span>{isPackaging ? 'Packaging...' : 'Build Verified ZIP'}</span>
            </button>
          </div>

          {packageError && (
            <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/60 border border-red-300 dark:border-red-700 text-red-800 dark:text-red-200 text-xs">
              {packageError}
            </div>
          )}

          {versions.length > 0 ? (
            <div className="space-y-2">
              {versions
                .slice()
                .reverse()
                .map((ver) => (
                  <div
                    key={ver.version}
                    className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-bold text-sm text-slate-900 dark:text-slate-100">
                          {ver.version}
                        </span>
                        <StatusBadge tone="green">
                          <span>{ver.verification_status}</span>
                        </StatusBadge>
                      </div>
                      <div className="text-xs text-slate-600 dark:text-slate-300">{ver.reason}</div>
                      <div className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
                        SHA-256: {String(ver.package_metadata?.sha256_checksum || '').slice(0, 16)}... •{' '}
                        {ver.package_metadata?.files_count || 0} files
                      </div>
                    </div>
                    <a
                      href={`${getDownloadPackageUrl(project.id)}?version=${encodeURIComponent(ver.version)}`}
                      className="px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold inline-flex items-center gap-1.5 shrink-0"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>Download {ver.version} ZIP</span>
                    </a>
                  </div>
                ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No ZIP packages built yet. Verify the project and click "Build Verified ZIP".
            </p>
          )}
        </div>
      )}

      {activeTab === 'install' && (
        <div className="space-y-3" data-testid="install-guide-view">
          {guide?.steps?.map((st) => (
            <div
              key={st.step}
              className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-700 space-y-1.5"
            >
              <div className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <Terminal className="w-4 h-4 text-blue-700 dark:text-blue-400" />
                <span>
                  Step {st.step}: {st.title}
                </span>
              </div>
              {st.instructions && (
                <p className="text-xs text-slate-600 dark:text-slate-300">{st.instructions}</p>
              )}
              {st.os_commands && (
                <div className="text-xs font-mono text-slate-800 dark:text-slate-200 space-y-1">
                  {Object.entries(st.os_commands).map(([osName, cmd]) => (
                    <div key={osName}>
                      <span className="font-bold uppercase">{osName}:</span> {String(cmd)}
                    </div>
                  ))}
                </div>
              )}
              {st.commands && (
                <ul className="text-xs font-mono text-slate-800 dark:text-slate-200 space-y-1 list-disc list-inside">
                  {st.commands.map((c: string, i: number) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              )}
              {st.prerequisites && (
                <ul className="text-xs text-slate-700 dark:text-slate-300 space-y-1">
                  {st.prerequisites.map((p: { tool: string; recommended: string; reason: string }, i: number) => (
                    <li key={i}>
                      <strong>{p.tool}</strong> ({p.recommended}) — {p.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}

      {activeTab === 'support' && (
        <div className="space-y-4">
          <form onSubmit={handleBugSubmit} className="space-y-3 p-4 rounded-xl bg-slate-50 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-700">
            <div className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Bug className="w-4 h-4 text-red-600 dark:text-red-400" />
              <span>Report a Bug / Request Post-Delivery Repair</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <select
                aria-label="Bug category"
                value={bugCategory}
                onChange={(e) => setBugCategory(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-xs"
              >
                <option value="functional_bug">Functional Bug</option>
                <option value="installation">Installation</option>
                <option value="dependency">Dependency</option>
                <option value="configuration">Configuration</option>
                <option value="startup">Startup</option>
                <option value="runtime">Runtime</option>
                <option value="performance">Performance</option>
                <option value="security">Security</option>
                <option value="deployment">Deployment</option>
              </select>
              <input
                type="text"
                aria-label="Affected version"
                value={bugVersion}
                onChange={(e) => setBugVersion(e.target.value)}
                placeholder="Version (e.g. v1.0.0)"
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-xs"
              />
            </div>
            <textarea
              required
              rows={2}
              value={bugDescription}
              onChange={(e) => setBugDescription(e.target.value)}
              placeholder="Describe the issue (secrets are automatically redacted before saving)..."
              className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-xs"
            />
            <textarea
              rows={2}
              value={bugError}
              onChange={(e) => setBugError(e.target.value)}
              placeholder="Paste error message / traceback (optional)..."
              className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-xs font-mono"
            />
            <button
              type="submit"
              disabled={isSubmittingBug}
              className="px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-2"
            >
              {isSubmittingBug ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Wrench className="w-3.5 h-3.5" />}
              <span>{isSubmittingBug ? 'Triaging & Repairing...' : 'Submit & Triage with Steve Rogers'}</span>
            </button>
          </form>

          {supportStatus && (
            <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-950/60 border border-blue-300 dark:border-blue-700 text-blue-900 dark:text-blue-100 text-xs">
              {supportStatus}
            </div>
          )}

          {bugs.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                <History className="w-3.5 h-3.5" />
                <span>Repair & Support History</span>
              </div>
              {bugs.slice().reverse().map((b) => (
                <div
                  key={b.report_id}
                  className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-slate-900 dark:text-slate-100">
                      {b.report_id} ({b.reported_version} • {b.category})
                    </span>
                    <StatusBadge tone={b.status === 'RESOLVED_AND_PACKAGED' ? 'green' : 'amber'}>
                      <span>{b.status}</span>
                    </StatusBadge>
                  </div>
                  <p className="text-slate-700 dark:text-slate-300">{b.description}</p>
                  {b.new_version && (
                    <div className="text-emerald-700 dark:text-emerald-400 font-mono">
                      Patched release: {b.new_version}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </GlassPanel>
  );
};
