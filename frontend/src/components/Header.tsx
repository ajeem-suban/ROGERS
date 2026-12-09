import React from 'react';
import { Folder, Plus, Settings, Sun, Moon, LogIn } from 'lucide-react';
import { UserProfilePublic } from '../types';
import { RogersEmblem } from './RogersEmblem';

interface HeaderProps {
  onNewProject?: () => void;
  onOpenProjectsDrawer?: () => void;
  onOpenAuth?: () => void;
  onOpenSettings?: () => void;
  authenticatedUser?: UserProfilePublic | null;
  activeProjectName?: string;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  onNewProject,
  onOpenProjectsDrawer,
  onOpenAuth,
  onOpenSettings,
  authenticatedUser,
  activeProjectName,
  theme,
  onToggleTheme,
}) => {
  return (
    <header className="border-b border-[var(--rogers-border)] bg-[var(--rogers-surface)]/95 backdrop-blur-md sticky top-0 z-30">
      {/* Top 3-color Tactical Accent Bar */}
      <div className="h-1 w-full flex">
        <div className="flex-1 bg-blue-600" />
        <div className="w-20 bg-red-600" />
        <div className="w-12 bg-white border-b border-slate-200/30" />
      </div>

      <div className="max-w-6xl mx-auto px-2.5 sm:px-6 h-14 sm:h-16 flex items-center justify-between gap-2">
        {/* Brand Identity */}
        <div className="flex items-center space-x-2 min-w-0 shrink-0">
          <RogersEmblem size={32} className="shrink-0 sm:w-9 sm:h-9" />
          <div className="flex items-baseline space-x-2 min-w-0">
            <span className="text-base sm:text-xl font-extrabold tracking-tight flex items-center gap-1.5">
              ROGERS
              <span className="hidden md:inline-block text-[10px] px-2 py-0.5 rounded-full bg-blue-600/15 text-blue-500 border border-blue-500/30 font-mono font-semibold uppercase tracking-wider">
                COMMAND CENTER
              </span>
            </span>
          </div>
        </div>

        {/* Active Mission Badge */}
        {activeProjectName && (
          <div className="hidden lg:flex items-center space-x-2 text-xs font-mono font-medium bg-[var(--rogers-surface-elevated)] px-3 py-1 rounded-full border border-[var(--rogers-border)] truncate max-w-xs">
            <span className="w-2 h-2 rounded-full bg-red-500 shrink-0" />
            <span className="truncate">{activeProjectName}</span>
          </div>
        )}

        {/* Controls */}
        <div className="flex items-center space-x-1.5 sm:space-x-2.5 shrink-0">
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Switch to Day Mode' : 'Switch to Night Mode'}
            title={theme === 'dark' ? 'Day Mode' : 'Night Mode'}
            className="p-2 rounded-lg border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] transition-colors"
          >
            {theme === 'dark' ? (
              <Sun className="w-4 h-4 text-blue-400" />
            ) : (
              <Moon className="w-4 h-4 text-blue-700" />
            )}
          </button>

          {onOpenProjectsDrawer && (
            <button
              type="button"
              onClick={onOpenProjectsDrawer}
              aria-label="Mission Archive"
              className="text-xs font-semibold px-2 sm:px-3 py-1.5 rounded-lg border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] transition-colors flex items-center gap-1.5"
              title="Mission Archive — View all saved projects"
            >
              <Folder className="w-3.5 h-3.5 text-blue-500" />
              <span className="hidden md:inline">Mission Archive</span>
            </button>
          )}

          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              aria-label="Settings Command Centre"
              className="text-xs font-semibold px-2 sm:px-3 py-1.5 rounded-lg border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] transition-colors flex items-center gap-1.5"
              title="Settings Command Centre"
            >
              <Settings className="w-3.5 h-3.5 text-blue-500" />
              <span className="hidden sm:inline">Settings</span>
            </button>
          )}

          {authenticatedUser ? (
            <button
              type="button"
              onClick={onOpenSettings}
              className="text-xs font-semibold px-2.5 py-1 rounded-lg bg-blue-600/15 hover:bg-blue-600/25 text-blue-500 border border-blue-500/30 transition-colors flex items-center gap-1.5"
              title={`Operator: ${authenticatedUser.display_name} (${authenticatedUser.email})`}
            >
              {authenticatedUser.picture_url ? (
                <img
                  src={authenticatedUser.picture_url}
                  alt={authenticatedUser.display_name}
                  className="w-5 h-5 rounded-full object-cover border border-blue-500/50"
                />
              ) : (
                <span className="w-5 h-5 rounded-full bg-blue-600 text-white text-[10px] font-bold flex items-center justify-center">
                  {authenticatedUser.display_name.slice(0, 1).toUpperCase()}
                </span>
              )}
              <span className="hidden sm:inline max-w-[100px] truncate">
                {authenticatedUser.display_name}
              </span>
            </button>
          ) : (
            onOpenAuth && (
              <button
                type="button"
                onClick={onOpenAuth}
                className="text-xs font-semibold px-2.5 sm:px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white transition-colors flex items-center gap-1.5 shadow-sm"
                title="Sign in with Google"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Sign in with Google</span>
                <span className="sm:hidden">Sign In</span>
              </button>
            )
          )}

          {onNewProject && (
            <button
              type="button"
              onClick={onNewProject}
              className="text-xs font-bold px-2.5 sm:px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-500 text-white transition-colors flex items-center gap-1 shadow-sm"
              title="Dispatch a new mission"
            >
              <Plus className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">New</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
