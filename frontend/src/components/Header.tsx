import React from 'react';
import { Folder, Plus, Settings, LogIn, Siren, Sun, Moon } from 'lucide-react';
import { UserProfilePublic, WorkspaceId } from '../types';
import { RogersEmblem } from './RogersEmblem';

interface HeaderProps {
  onNewProject?: () => void;
  onOpenProjectsDrawer?: () => void;
  onOpenAuth?: () => void;
  onOpenSettings?: () => void;
  onNavigateWorkspace?: (ws: WorkspaceId) => void;
  authenticatedUser?: UserProfilePublic | null;
  activeProjectName?: string;
  activeIssuesCount?: number;
  resolvedTheme?: 'light' | 'dark';
  onToggleTheme?: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  onNewProject,
  onOpenProjectsDrawer,
  onOpenAuth,
  onOpenSettings,
  onNavigateWorkspace,
  authenticatedUser,
  activeProjectName,
  activeIssuesCount = 0,
  resolvedTheme = 'light',
  onToggleTheme,
}) => {
  return (
    <header className="border-b border-slate-200/90 dark:border-slate-800 bg-white/85 dark:bg-slate-900/85 backdrop-blur-md sticky top-0 z-30 transition-colors">
      {/* Captain America Inspired Blue / Red / White Command Accent Bar */}
      <div className="h-1.5 w-full flex">
        <div className="flex-1 bg-blue-700" />
        <div className="w-24 bg-red-600" />
        <div className="w-16 bg-white dark:bg-slate-200 border-b border-slate-200 dark:border-slate-700" />
      </div>

      <div className="max-w-7xl mx-auto px-3 sm:px-6 h-16 flex items-center justify-between gap-3">
        {/* Brand Identity */}
        <button
          type="button"
          onClick={() => onNavigateWorkspace?.('command')}
          className="flex items-center space-x-2.5 min-w-0 shrink-0 text-left"
        >
          <RogersEmblem size={36} className="shrink-0" />
          <div className="flex items-baseline space-x-2 min-w-0">
            <span className="text-xl font-command font-extrabold tracking-wide text-slate-900 dark:text-slate-100 flex items-center gap-2">
              ROGERS
              <span className="hidden md:inline-block text-xs px-2.5 py-0.5 rounded-full bg-blue-50 dark:bg-blue-950/70 text-blue-800 dark:text-blue-300 border border-blue-200 dark:border-blue-800 font-mono font-semibold tracking-wider">
                COMMAND PLATFORM
              </span>
            </span>
          </div>
        </button>

        {/* Active Mission & Red Siren Status */}
        <div className="hidden lg:flex items-center gap-2.5 min-w-0">
          {activeProjectName && (
            <div className="flex items-center space-x-2 text-sm font-mono font-medium bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 px-3.5 py-1.5 rounded-full border border-slate-200 dark:border-slate-700 truncate max-w-xs">
              <span className="w-2 h-2 rounded-full bg-blue-700 dark:bg-blue-400 shrink-0" />
              <span className="truncate">{activeProjectName}</span>
            </div>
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
        <div className="flex items-center space-x-2 shrink-0">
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
                <Moon className="w-4 h-4 text-blue-700" />
              )}
            </button>
          )}

          {onOpenProjectsDrawer && (
            <button
              type="button"
              onClick={onOpenProjectsDrawer}
              aria-label="Mission Archive"
              className="text-sm font-semibold px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors flex items-center gap-1.5"
              title="Mission Archive — View all saved projects"
            >
              <Folder className="w-4 h-4 text-blue-700 dark:text-blue-400" />
              <span className="hidden md:inline">Archive</span>
            </button>
          )}

          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              aria-label="Settings"
              className="text-sm font-semibold px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 transition-colors flex items-center gap-1.5"
              title="Full-Page Settings"
            >
              <Settings className="w-4 h-4 text-slate-700 dark:text-slate-300" />
              <span className="hidden sm:inline">Settings</span>
            </button>
          )}

          {authenticatedUser ? (
            <button
              type="button"
              onClick={onOpenSettings}
              className="text-sm font-semibold px-3 py-1.5 rounded-xl bg-blue-50 dark:bg-blue-950/60 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-blue-900 dark:text-blue-200 border border-blue-200 dark:border-blue-800 transition-colors flex items-center gap-2"
              title={`Operator: ${authenticatedUser.display_name} (${authenticatedUser.email})`}
            >
              {authenticatedUser.picture_url ? (
                <img
                  src={authenticatedUser.picture_url}
                  alt={authenticatedUser.display_name}
                  className="w-6 h-6 rounded-full object-cover border border-blue-300 dark:border-blue-700"
                />
              ) : (
                <span className="w-6 h-6 rounded-full bg-blue-700 text-white text-xs font-bold flex items-center justify-center">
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
                className="text-sm font-semibold px-3.5 py-2 rounded-xl border border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950/60 hover:bg-blue-100 dark:hover:bg-blue-900/60 text-blue-800 dark:text-blue-200 transition-colors flex items-center gap-1.5"
              >
                <LogIn className="w-4 h-4" />
                <span>Sign In</span>
              </button>
            )
          )}

          {onNewProject && (
            <button
              type="button"
              onClick={onNewProject}
              className="text-sm font-semibold px-3.5 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 text-white transition-colors flex items-center gap-1.5 shadow-sm"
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
