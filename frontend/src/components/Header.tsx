import React, { useEffect, useMemo, useState } from 'react';
import {
  Folder,
  Plus,
  Settings,
  LogIn,
  Siren,
  Sun,
  Moon,
  Bell,
  Palette,
  CheckCircle2,
  AlertTriangle,
  Clock,
  X,
} from 'lucide-react';
import { IDENTITY_MAP, IdentityId } from '../design/tokens';
import { Project, RedSirenIssue, UserProfilePublic, WorkspaceId } from '../types';
import { RogersEmblem } from './RogersEmblem';
import { OperationLogItem } from './CommandTerminal';

interface HeaderProps {
  onNewProject?: () => void;
  onOpenProjectsDrawer?: () => void;
  onOpenAuth?: () => void;
  onOpenSettings?: () => void;
  onNavigateWorkspace?: (ws: WorkspaceId) => void;
  authenticatedUser?: UserProfilePublic | null;
  activeProjectName?: string;
  activeProject?: Project | null;
  activeIssuesCount?: number;
  issues?: RedSirenIssue[];
  operationLogs?: OperationLogItem[];
  resolvedTheme?: 'light' | 'dark';
  onToggleTheme?: () => void;
  activeIdentity?: IdentityId;
  onOpenIdentitySwitcher?: () => void;
  operatingModeLabel?: string;
}

interface NotificationItem {
  id: string;
  title: string;
  detail: string;
  tone: 'red' | 'amber' | 'green';
  target: WorkspaceId;
}

export const Header: React.FC<HeaderProps> = ({
  onNewProject,
  onOpenProjectsDrawer,
  onOpenAuth,
  onOpenSettings,
  onNavigateWorkspace,
  authenticatedUser,
  activeProjectName,
  activeProject,
  activeIssuesCount = 0,
  issues = [],
  operationLogs = [],
  resolvedTheme = 'light',
  onToggleTheme,
  activeIdentity = 'steve_rogers',
  onOpenIdentitySwitcher,
  operatingModeLabel,
}) => {
  const [notifOpen, setNotifOpen] = useState(false);
  const identitySpec = IDENTITY_MAP[activeIdentity];

  useEffect(() => {
    if (!notifOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setNotifOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [notifOpen]);

  const notifications = useMemo<NotificationItem[]>(() => {
    const items: NotificationItem[] = [];
    const unresolved = issues.filter((i) => i.status !== 'RESOLVED');
    for (const iss of unresolved.slice(0, 4)) {
      items.push({
        id: `issue-${iss.id}`,
        title: `Red Siren (${iss.severity}): ${iss.title}`,
        detail: `${iss.affected_component} • Assigned: ${iss.assigned_developer}`,
        tone: 'red',
        target: iss.status === 'UNDER_REPAIR' ? 'hulk' : 'testing',
      });
    }
    const stages = Object.values(activeProject?.stages || {});
    for (const st of stages) {
      if (st.status === 'waiting_approval') {
        items.push({
          id: `stage-${st.name}`,
          title: `Approval Required: ${st.label}`,
          detail: 'Review stage output before advancing pipeline.',
          tone: 'amber',
          target: 'design',
        });
      }
    }
    for (const log of operationLogs.slice(-3).reverse()) {
      items.push({
        id: `log-${log.id}`,
        title: `${log.command} — ${log.status}`,
        detail: log.output,
        tone: log.status === 'NEGATIVE' ? 'red' : 'green',
        target: 'live_progress',
      });
    }
    return items;
  }, [issues, activeProject?.stages, operationLogs]);

  const urgentCount =
    activeIssuesCount +
    Object.values(activeProject?.stages || {}).filter((s) => s.status === 'waiting_approval').length;

  return (
    <header className="border-b border-slate-200/90 dark:border-slate-800 bg-white/88 dark:bg-slate-900/88 backdrop-blur-md sticky top-0 z-30 transition-colors">
      {/* Global Identity-Aware Accent Bar */}
      <div className="h-1 w-full flex">
        <div className="flex-1 identity-topbar-primary liquid-transition" />
        <div className="w-28 identity-topbar-secondary liquid-transition" />
        <div className="w-14 bg-slate-200 dark:bg-slate-300" />
      </div>

      <div className="w-full px-3 sm:px-5 h-16 flex items-center justify-between gap-2 sm:gap-3">
        {/* Brand Identity */}
        <button
          type="button"
          onClick={() => onNavigateWorkspace?.('command')}
          className="flex items-center space-x-2.5 min-w-0 shrink-0 text-left"
        >
          <RogersEmblem size={34} className="shrink-0" />
          <div className="flex items-baseline space-x-2 min-w-0">
            <span className="text-xl font-command font-extrabold tracking-wide text-slate-900 dark:text-slate-100 flex items-center gap-2">
              ROGERS
              <span className="hidden xl:inline-block text-[10px] px-2 py-0.5 rounded-full identity-accent-soft border font-mono font-semibold tracking-wider uppercase">
                COMMAND PLATFORM
              </span>
            </span>
          </div>
        </button>

        {/* Global Operational Status Bar */}
        <div className="hidden lg:flex items-center gap-2 min-w-0">
          {activeProjectName && (
            <div className="flex items-center space-x-2 text-xs font-mono font-medium bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 px-3 py-1.5 rounded-full border border-slate-200 dark:border-slate-700 truncate max-w-[220px]">
              <span className="w-2 h-2 rounded-full identity-topbar-primary shrink-0" />
              <span className="truncate">{activeProjectName}</span>
            </div>
          )}

          {operatingModeLabel && (
            <span className="hidden xl:inline-flex items-center px-2.5 py-1 rounded-full border border-slate-200 dark:border-slate-700 bg-white/80 dark:bg-slate-800/80 text-[10px] font-mono font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300">
              {operatingModeLabel}
            </span>
          )}

          {onOpenIdentitySwitcher && (
            <button
              type="button"
              onClick={onOpenIdentitySwitcher}
              aria-label={`Active identity: ${identitySpec.characterName} — ${identitySpec.identityLabel}. Click to switch.`}
              className="inline-flex items-center gap-1.5 text-xs font-mono font-semibold px-3 py-1.5 rounded-full border identity-accent-soft hover:opacity-90 transition-opacity"
              title="Switch Global Operational Identity (12 Themes)"
            >
              <span
                className="w-2.5 h-2.5 rounded-full border border-white/60 shrink-0"
                style={{ backgroundColor: identitySpec.primaryHex }}
              />
              <span className="truncate max-w-[160px]">{identitySpec.identityLabel}</span>
              <Palette className="w-3 h-3 opacity-80 shrink-0" />
            </button>
          )}

          {activeIssuesCount > 0 && (
            <button
              type="button"
              onClick={() => onNavigateWorkspace?.('hulk')}
              className="flex items-center gap-1.5 text-xs font-mono font-bold px-3 py-1.5 rounded-full bg-red-50 dark:bg-red-950/70 text-red-800 dark:text-red-200 border border-red-300 dark:border-red-800 animate-siren-repair"
            >
              <Siren className="w-3.5 h-3.5 text-red-600 dark:text-red-400" />
              <span>{activeIssuesCount} RED SIREN</span>
            </button>
          )}
        </div>

        {/* Controls */}
        <div className="flex items-center space-x-1 sm:space-x-2 shrink-0">
          {onOpenIdentitySwitcher && (
            <button
              type="button"
              onClick={onOpenIdentitySwitcher}
              aria-label="Switch Operational Identity"
              className="lg:hidden p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              title={`Identity: ${identitySpec.identityLabel}`}
            >
              <Palette className="w-4 h-4 identity-accent-text" />
            </button>
          )}

          {/* Actionable Notification Center */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setNotifOpen((v) => !v)}
              aria-label="Notifications"
              aria-expanded={notifOpen}
              className="relative p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
              title="Notification Center"
            >
              <Bell className="w-4 h-4" />
              {urgentCount > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-red-600 text-white text-[10px] font-mono font-bold flex items-center justify-center">
                  {urgentCount > 9 ? '9+' : urgentCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div
                role="region"
                aria-label="Notification Center"
                className="fixed sm:absolute right-3 sm:right-0 top-[72px] sm:top-12 w-[calc(100vw-24px)] sm:w-96 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-2xl overflow-hidden z-50"
              >
                <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
                  <div className="text-xs font-mono font-bold uppercase tracking-wider text-slate-700 dark:text-slate-200">
                    Notification Center ({notifications.length})
                  </div>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    aria-label="Close notifications"
                    className="p-1 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
                  {notifications.length === 0 ? (
                    <div className="p-5 text-center text-sm text-slate-500 dark:text-slate-400">
                      No active alerts or pending approvals.
                    </div>
                  ) : (
                    notifications.map((n) => (
                      <button
                        key={n.id}
                        type="button"
                        onClick={() => {
                          onNavigateWorkspace?.(n.target);
                          setNotifOpen(false);
                        }}
                        className="w-full text-left px-4 py-3 hover:bg-slate-50 dark:hover:bg-slate-800/70 transition-colors flex items-start gap-2.5"
                      >
                        {n.tone === 'red' ? (
                          <AlertTriangle className="w-4 h-4 text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
                        ) : n.tone === 'amber' ? (
                          <Clock className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                        ) : (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                            {n.title}
                          </div>
                          <div className="text-[11px] text-slate-600 dark:text-slate-400 line-clamp-2 mt-0.5">
                            {n.detail}
                          </div>
                        </div>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          {onToggleTheme && (
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={resolvedTheme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              title={resolvedTheme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors"
            >
              {resolvedTheme === 'dark' ? (
                <Sun className="w-4 h-4 text-amber-400" />
              ) : (
                <Moon className="w-4 h-4 identity-accent-text" />
              )}
            </button>
          )}

          {onOpenProjectsDrawer && (
            <button
              type="button"
              onClick={onOpenProjectsDrawer}
              aria-label="Mission Archive"
              className="hidden sm:flex text-sm font-semibold px-2.5 sm:px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors items-center gap-1.5"
              title="Mission Archive — View all saved projects"
            >
              <Folder className="w-4 h-4 identity-accent-text" />
              <span className="hidden md:inline">Archive</span>
            </button>
          )}

          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              aria-label="Settings"
              className="text-sm font-semibold px-2.5 sm:px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors flex items-center gap-1.5"
              title="Full-Page Settings"
            >
              <Settings className="w-4 h-4 text-slate-700 dark:text-slate-300" />
              <span className="hidden xl:inline">Settings</span>
            </button>
          )}

          {authenticatedUser ? (
            <button
              type="button"
              onClick={onOpenSettings}
              className="text-sm font-semibold px-2.5 py-1.5 rounded-xl identity-accent-soft border transition-opacity hover:opacity-90 flex items-center gap-2"
              title={`Operator: ${authenticatedUser.display_name} (${authenticatedUser.email})`}
            >
              {authenticatedUser.picture_url ? (
                <img
                  src={authenticatedUser.picture_url}
                  alt={authenticatedUser.display_name}
                  className="w-6 h-6 rounded-full object-cover border border-white/50"
                />
              ) : (
                <span className="w-6 h-6 rounded-full identity-accent-bg text-xs font-bold flex items-center justify-center">
                  {authenticatedUser.display_name.slice(0, 1).toUpperCase()}
                </span>
              )}
              <span className="hidden sm:inline max-w-[110px] truncate">
                {authenticatedUser.display_name}
              </span>
            </button>
          ) : (
            onOpenAuth && (
              <button
                type="button"
                onClick={onOpenAuth}
                className="text-sm font-semibold px-3 py-2 rounded-xl border identity-accent-soft hover:opacity-90 transition-opacity flex items-center gap-1.5"
              >
                <LogIn className="w-4 h-4" />
                <span className="hidden sm:inline">Sign In</span>
              </button>
            )
          )}

          {onNewProject && (
            <button
              type="button"
              onClick={onNewProject}
              aria-label="New Mission"
              className="text-sm font-semibold p-2 sm:px-3 sm:py-2 rounded-xl identity-accent-bg transition-colors flex items-center gap-1.5 shadow-sm"
            >
              <Plus className="w-4 h-4" />
              <span className="hidden sm:inline">New Mission</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
