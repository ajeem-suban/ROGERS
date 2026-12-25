import React from 'react';
import {
  LayoutDashboard,
  Compass,
  Code2,
  ShieldAlert,
  Hammer,
  Activity,
  ShieldCheck,
  Users,
  FolderArchive,
  Settings,
  Siren,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react';
import { RedSirenIssue, WorkspaceId } from '../types';
import { cn } from '../lib/cn';

interface CommandNavigationProps {
  activeWorkspace: WorkspaceId;
  onSelectWorkspace: (ws: WorkspaceId) => void;
  issues: RedSirenIssue[];
  hasActiveProject: boolean;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

interface NavItem {
  id: WorkspaceId;
  label: string;
  group: 'operations' | 'organization';
  icon: React.FC<{ className?: string }>;
  badge?: string;
  accent: string;
}

export const CommandNavigation: React.FC<CommandNavigationProps> = ({
  activeWorkspace,
  onSelectWorkspace,
  issues,
  collapsed = false,
  onToggleCollapse,
}) => {
  const activeIssuesCount = issues.filter((i) => i.status !== 'RESOLVED').length;

  const navItems: NavItem[] = [
    {
      id: 'command',
      label: 'Command Center',
      group: 'operations',
      icon: LayoutDashboard,
      accent: 'identity-accent-text',
    },
    {
      id: 'design',
      label: 'Design & Architecture',
      group: 'operations',
      icon: Compass,
      accent: 'text-slate-600 dark:text-slate-300',
    },
    {
      id: 'development',
      label: 'Development',
      group: 'operations',
      icon: Code2,
      accent: 'text-blue-700 dark:text-blue-400',
    },
    {
      id: 'testing',
      label: 'Testing',
      group: 'operations',
      icon: ShieldAlert,
      badge: activeIssuesCount > 0 ? String(activeIssuesCount) : undefined,
      accent: 'text-orange-700 dark:text-orange-400',
    },
    {
      id: 'hulk',
      label: 'Hulk Smash Mode',
      group: 'operations',
      icon: Hammer,
      badge: activeIssuesCount > 0 ? 'FIX' : undefined,
      accent: 'text-emerald-700 dark:text-emerald-400',
    },
    {
      id: 'live_progress',
      label: 'Live Mission Progress',
      group: 'operations',
      icon: Activity,
      accent: 'text-purple-700 dark:text-purple-400',
    },
    {
      id: 'ai_verification',
      label: 'AI Verification',
      group: 'operations',
      icon: ShieldCheck,
      accent: 'text-blue-700 dark:text-blue-400',
    },
    {
      id: 'ai_team',
      label: 'AI Team',
      group: 'organization',
      icon: Users,
      accent: 'identity-accent-text',
    },
    {
      id: 'archive',
      label: 'Mission Archive',
      group: 'organization',
      icon: FolderArchive,
      accent: 'text-slate-600 dark:text-slate-300',
    },
    {
      id: 'settings',
      label: 'Settings',
      group: 'organization',
      icon: Settings,
      accent: 'text-slate-600 dark:text-slate-300',
    },
  ];

  const opsItems = navItems.filter((n) => n.group === 'operations');
  const orgItems = navItems.filter((n) => n.group === 'organization');

  const renderDesktopItem = (item: NavItem) => {
    const Icon = item.icon;
    const isActive = activeWorkspace === item.id;
    return (
      <button
        key={item.id}
        type="button"
        title={collapsed ? item.label : undefined}
        onClick={() => onSelectWorkspace(item.id)}
        aria-current={isActive ? 'page' : undefined}
        className={cn(
          'w-full flex items-center rounded-xl text-[14px] font-medium liquid-transition relative',
          collapsed ? 'justify-center px-2 py-2.5' : 'justify-between px-3 py-2.5',
          isActive
            ? 'identity-accent-bg shadow-sm'
            : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100/90 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-white'
        )}
      >
        <span className={cn('flex items-center min-w-0', collapsed ? 'justify-center' : 'gap-2.5')}>
          <Icon className={cn('w-4 h-4 shrink-0', isActive ? 'text-white' : item.accent)} />
          {!collapsed && <span className="truncate">{item.label}</span>}
        </span>
        {!collapsed && item.badge && (
          <span
            className={cn(
              'text-[11px] font-mono font-bold px-2 py-0.5 rounded-full',
              isActive
                ? 'bg-white/20 text-white'
                : item.id === 'hulk'
                ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-200'
                : 'bg-red-100 text-red-800 dark:bg-red-950/70 dark:text-red-200'
            )}
          >
            {item.badge}
          </span>
        )}
        {collapsed && item.badge && (
          <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-red-600" aria-hidden="true" />
        )}
      </button>
    );
  };

  return (
    <>
      {/* Desktop Collapsible Left Command Rail */}
      <aside
        aria-label="Workspace Navigation"
        className={cn(
          'hidden lg:flex lg:flex-col shrink-0 border-r border-slate-200/80 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 backdrop-blur-md liquid-transition',
          collapsed ? 'lg:w-[72px] p-2.5' : 'lg:w-64 p-3.5'
        )}
      >
        <div className={cn('flex items-center mb-2', collapsed ? 'justify-center' : 'justify-between px-2')}>
          {!collapsed && (
            <span className="text-[11px] font-mono font-semibold text-slate-500 dark:text-slate-400 tracking-wider uppercase">
              Workspaces
            </span>
          )}
          {onToggleCollapse && (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-expanded={!collapsed}
              aria-label={collapsed ? 'Expand sidebar navigation' : 'Collapse sidebar navigation'}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {collapsed ? (
                <PanelLeftOpen className="w-4 h-4" />
              ) : (
                <PanelLeftClose className="w-4 h-4" />
              )}
            </button>
          )}
        </div>

        <nav className="space-y-4 flex-1">
          <div className="space-y-1">
            {!collapsed && (
              <div className="px-3 pb-1 text-[10px] font-mono font-semibold text-slate-400 dark:text-slate-500 tracking-widest uppercase">
                Operations
              </div>
            )}
            {opsItems.map(renderDesktopItem)}
          </div>

          <div className="pt-2 border-t border-slate-200/80 dark:border-slate-800 space-y-1">
            {!collapsed && (
              <div className="px-3 pb-1 text-[10px] font-mono font-semibold text-slate-400 dark:text-slate-500 tracking-widest uppercase">
                Organization
              </div>
            )}
            {orgItems.map(renderDesktopItem)}
          </div>
        </nav>

        {activeIssuesCount > 0 && (
          <button
            type="button"
            onClick={() => onSelectWorkspace('testing')}
            title={`${activeIssuesCount} active Red Siren alerts`}
            className={cn(
              'mt-3 rounded-xl bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-800 text-xs text-red-800 dark:text-red-200 flex items-center transition-colors hover:bg-red-100 dark:hover:bg-red-900/60',
              collapsed ? 'p-2.5 justify-center' : 'p-3 gap-2'
            )}
          >
            <Siren className="w-4 h-4 text-red-600 dark:text-red-400 shrink-0 animate-siren-repair" />
            {!collapsed && (
              <span className="font-medium text-left">
                {activeIssuesCount} active {activeIssuesCount === 1 ? 'alert' : 'alerts'} awaiting validation
              </span>
            )}
          </button>
        )}
      </aside>

      {/* Mobile & Tablet Horizontal Workspace Nav */}
      <nav
        aria-label="Workspace Navigation Mobile"
        className="lg:hidden border-b border-slate-200 dark:border-slate-800 bg-white/88 dark:bg-slate-900/88 backdrop-blur-md px-3 py-2 overflow-x-auto"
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
                className={cn(
                  'flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium whitespace-nowrap transition-colors',
                  isActive
                    ? 'identity-accent-bg shadow-sm'
                    : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                )}
              >
                <Icon className={cn('w-4 h-4', isActive ? 'text-white' : item.accent)} />
                <span>{item.label}</span>
                {item.badge && (
                  <span
                    className={cn(
                      'text-xs font-mono font-bold px-1.5 py-0.5 rounded-full',
                      isActive
                        ? 'bg-white/20 text-white'
                        : 'bg-red-100 text-red-800 dark:bg-red-950/70 dark:text-red-200'
                    )}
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
