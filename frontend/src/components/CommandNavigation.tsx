import React from 'react';
import {
  LayoutDashboard,
  Compass,
  Code2,
  ShieldAlert,
  Hammer,
  Activity,
  Users,
  FolderArchive,
  Settings,
  Siren,
} from 'lucide-react';
import { RedSirenIssue, WorkspaceId } from '../types';

interface CommandNavigationProps {
  activeWorkspace: WorkspaceId;
  onSelectWorkspace: (ws: WorkspaceId) => void;
  issues: RedSirenIssue[];
  hasActiveProject: boolean;
}

interface NavItem {
  id: WorkspaceId;
  label: string;
  icon: React.FC<{ className?: string }>;
  badge?: string;
  accent: string;
  activeClass: string;
}

export const CommandNavigation: React.FC<CommandNavigationProps> = ({
  activeWorkspace,
  onSelectWorkspace,
  issues,
}) => {
  const activeIssuesCount = issues.filter((i) => i.status !== 'RESOLVED').length;

  const navItems: NavItem[] = [
    {
      id: 'command',
      label: 'Command Center',
      icon: LayoutDashboard,
      accent: 'text-blue-700 dark:text-blue-400',
      activeClass: 'bg-blue-700 text-white shadow-sm',
    },
    {
      id: 'design',
      label: 'Design & Architecture',
      icon: Compass,
      accent: 'text-red-700 dark:text-red-400',
      activeClass: 'bg-slate-800 dark:bg-slate-700 text-white shadow-sm',
    },
    {
      id: 'development',
      label: 'Development',
      icon: Code2,
      accent: 'text-blue-700 dark:text-blue-400',
      activeClass: 'bg-blue-700 text-white shadow-sm',
    },
    {
      id: 'testing',
      label: 'Testing',
      icon: ShieldAlert,
      badge: activeIssuesCount > 0 ? String(activeIssuesCount) : undefined,
      accent: 'text-orange-700 dark:text-orange-400',
      activeClass: 'bg-red-700 text-white shadow-sm',
    },
    {
      id: 'hulk',
      label: 'Hulk Smash Mode',
      icon: Hammer,
      badge: activeIssuesCount > 0 ? 'FIX' : undefined,
      accent: 'text-emerald-700 dark:text-emerald-400',
      activeClass: 'bg-emerald-700 text-white shadow-sm',
    },
    {
      id: 'live_progress',
      label: 'Live Mission Progress',
      icon: Activity,
      accent: 'text-purple-700 dark:text-purple-400',
      activeClass: 'bg-blue-800 text-white shadow-sm',
    },
    {
      id: 'ai_team',
      label: 'AI Team',
      icon: Users,
      accent: 'text-blue-700 dark:text-blue-400',
      activeClass: 'bg-blue-700 text-white shadow-sm',
    },
    {
      id: 'archive',
      label: 'Mission Archive',
      icon: FolderArchive,
      accent: 'text-slate-700 dark:text-slate-300',
      activeClass: 'bg-slate-800 dark:bg-slate-700 text-white shadow-sm',
    },
    {
      id: 'settings',
      label: 'Settings',
      icon: Settings,
      accent: 'text-slate-700 dark:text-slate-300',
      activeClass: 'bg-slate-800 dark:bg-slate-700 text-white shadow-sm',
    },
  ];

  return (
    <>
      {/* Desktop Left Command Rail */}
      <aside
        aria-label="Workspace Navigation"
        className="hidden lg:flex lg:flex-col lg:w-64 shrink-0 border-r border-slate-200/80 dark:border-slate-800 bg-white/75 dark:bg-slate-900/75 backdrop-blur-md p-4 space-y-1.5"
      >
        <div className="px-3 py-2 text-xs font-mono font-semibold text-slate-500 dark:text-slate-400 tracking-wider">
          WORKSPACES
        </div>

        <nav className="space-y-1 flex-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeWorkspace === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectWorkspace(item.id)}
                aria-current={isActive ? 'page' : undefined}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-[15px] font-medium liquid-transition ${
                  isActive
                    ? item.activeClass
                    : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100/90 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <span className="flex items-center gap-3 min-w-0">
                  <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-white' : item.accent}`} />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.badge && (
                  <span
                    className={`text-xs font-mono font-bold px-2 py-0.5 rounded-full ${
                      isActive
                        ? 'bg-white/20 text-white'
                        : item.id === 'hulk'
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-200'
                        : 'bg-red-100 text-red-800 dark:bg-red-950/70 dark:text-red-200'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {activeIssuesCount > 0 && (
          <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 text-xs text-red-800 dark:text-red-200 flex items-center gap-2">
            <Siren className="w-4 h-4 text-red-600 dark:text-red-400 shrink-0 animate-siren-repair" />
            <span className="font-medium">
              {activeIssuesCount} active {activeIssuesCount === 1 ? 'alert' : 'alerts'} awaiting validation
            </span>
          </div>
        )}
      </aside>

      {/* Mobile & Tablet Horizontal Workspace Nav */}
      <nav
        aria-label="Workspace Navigation Mobile"
        className="lg:hidden border-b border-slate-200 dark:border-slate-800 bg-white/85 dark:bg-slate-900/85 backdrop-blur-md px-3 py-2 overflow-x-auto"
      >
        <div className="flex items-center gap-1.5 min-w-max">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeWorkspace === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectWorkspace(item.id)}
                className={`flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium whitespace-nowrap transition-colors ${
                  isActive
                    ? item.activeClass
                    : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                }`}
              >
                <Icon className={`w-4 h-4 ${isActive ? 'text-white' : item.accent}`} />
                <span>{item.label}</span>
                {item.badge && (
                  <span
                    className={`text-xs font-mono font-bold px-1.5 py-0.5 rounded-full ${
                      isActive ? 'bg-white/20 text-white' : 'bg-red-100 text-red-800'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </nav>
    </>
  );
};
