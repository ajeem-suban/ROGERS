import React from 'react';
import { Siren, Wrench, ShieldCheck, ArrowRight, AlertTriangle } from 'lucide-react';
import { RedSirenIssue, WorkspaceId } from '../types';

interface RedSirenBannerProps {
  issues: RedSirenIssue[];
  onNavigateWorkspace: (ws: WorkspaceId) => void;
  onSelectIssue?: (issue: RedSirenIssue) => void;
}

export const RedSirenBanner: React.FC<RedSirenBannerProps> = ({
  issues,
  onNavigateWorkspace,
  onSelectIssue,
}) => {
  const activeIssues = issues.filter((i) => i.status !== 'RESOLVED');
  if (activeIssues.length === 0) return null;

  const isRepairing = activeIssues.some((i) => i.status === 'UNDER_REPAIR');
  const isValidating = activeIssues.some((i) => i.status === 'VALIDATING');
  const primary = activeIssues[0];

  const severityBadgeColor: Record<string, string> = {
    CRITICAL: 'bg-red-700 text-white',
    HIGH: 'bg-red-600 text-white',
    MEDIUM: 'bg-amber-600 text-white',
    LOW: 'bg-slate-700 text-white',
  };

  return (
    <div
      role="alert"
      aria-live="polite"
      className={`border-b border-red-300 dark:border-red-800/80 bg-red-50/95 dark:bg-red-950/85 backdrop-blur-md px-4 sm:px-6 py-3 ${
        isRepairing ? 'animate-siren-repair' : ''
      }`}
    >
      <div className="max-w-7xl mx-auto flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-start sm:items-center gap-3 min-w-0">
          <div
            className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 border ${
              isRepairing
                ? 'bg-red-600 text-white border-red-700 animate-siren-repair'
                : 'bg-red-100 dark:bg-red-900/70 text-red-700 dark:text-red-200 border-red-300 dark:border-red-700'
            }`}
          >
            <Siren className="w-5 h-5" />
          </div>

          <div className="min-w-0 space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-bold text-red-900 dark:text-red-100 tracking-wide">
                RED SIREN ACTIVE ({activeIssues.length} {activeIssues.length === 1 ? 'ISSUE' : 'ISSUES'})
              </span>
              <span
                className={`text-xs font-mono font-bold px-2 py-0.5 rounded ${
                  severityBadgeColor[primary.severity] || 'bg-red-600 text-white'
                }`}
              >
                {primary.severity}
              </span>
              {isRepairing && (
                <span className="inline-flex items-center gap-1 text-xs font-mono font-semibold px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/70 text-emerald-800 dark:text-emerald-200 border border-emerald-300 dark:border-emerald-700">
                  <Wrench className="w-3 h-3" />
                  UNDER REPAIR
                </span>
              )}
              {isValidating && (
                <span className="inline-flex items-center gap-1 text-xs font-mono font-semibold px-2.5 py-0.5 rounded-full bg-blue-100 dark:bg-blue-900/70 text-blue-800 dark:text-blue-200 border border-blue-300 dark:border-blue-700">
                  <ShieldCheck className="w-3 h-3" />
                  VALIDATING FIX
                </span>
              )}
            </div>
            <p className="text-[14px] text-red-900/90 dark:text-red-200/90 truncate">
              <span className="font-semibold">{primary.title}</span> — {primary.affected_component} • Assigned: {primary.assigned_developer}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => {
              onSelectIssue?.(primary);
              onNavigateWorkspace('testing');
            }}
            className="px-3.5 py-2 rounded-xl border border-red-300 dark:border-red-700 bg-white dark:bg-slate-900 hover:bg-red-100/70 dark:hover:bg-red-900/50 text-red-800 dark:text-red-200 text-sm font-semibold transition-colors flex items-center gap-1.5"
          >
            <AlertTriangle className="w-4 h-4" />
            <span>Inspect</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onSelectIssue?.(primary);
              onNavigateWorkspace('hulk');
            }}
            className="px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-semibold shadow-sm transition-colors flex items-center gap-1.5"
          >
            <span>Open Hulk Smash Mode</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
