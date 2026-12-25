import React, { useMemo } from 'react';
import {
  Compass,
  Code2,
  ShieldAlert,
  Hammer,
  Activity,
  Users,
  CheckCircle2,
  Clock,
  AlertTriangle,
  ArrowRight,
  Sparkles,
  Plus,
  Siren,
} from 'lucide-react';
import {
  DASHBOARD_EASTER_EGGS,
  IdentityId,
  MISSION_LIFECYCLE,
  RogersAppPreferences,
} from '../design/tokens';
import { Project, RedSirenIssue, WorkspaceId } from '../types';
import { GlassPanel, MetricCard, StatusBadge, WorkspaceHeader } from './ui/CommandPrimitives';
import { ProjectForm } from './ProjectForm';
import { AvengersCommandCenter } from './AvengersCommandCenter';
import { PostDeliverySupportPanel } from './PostDeliverySupportPanel';

interface CommandDashboardProps {
  currentProject: Project | null;
  projects: Project[];
  issues: RedSirenIssue[];
  systemHealth: { status: string; active_provider: string } | null;
  preferences: RogersAppPreferences;
  isLoadingStage: boolean;
  activeIdentity?: IdentityId;
  onSelectIdentity?: (id: IdentityId) => void;
  onStartProject: (name: string, idea: string) => Promise<void>;
  onSelectProject: (project: Project) => void;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
  onUpdatePreferences: (partial: Partial<RogersAppPreferences>) => void;
}

export const CommandDashboard: React.FC<CommandDashboardProps> = ({
  currentProject,
  projects,
  issues,
  systemHealth,
  preferences,
  isLoadingStage,
  activeIdentity,
  onSelectIdentity,
  onStartProject,
  onSelectProject,
  onNavigateWorkspace,
  onUpdatePreferences,
}) => {
  const [showNewMissionForm, setShowNewMissionForm] = React.useState(!currentProject);

  // Pick a non-repeating random Avengers Easter egg per mount/project change
  const easterEgg = useMemo(() => {
    const idx = Math.floor(Math.random() * DASHBOARD_EASTER_EGGS.length);
    return DASHBOARD_EASTER_EGGS[idx];
  }, [currentProject?.id]);

  const activeIssues = issues.filter((i) => i.status !== 'RESOLVED');

  const getLifecycleStatus = (backendStageKey?: string, lifecycleKey?: string) => {
    if (!currentProject) return 'pending';
    const stages = currentProject.stages || {};
    if (backendStageKey && stages[backendStageKey]) {
      return stages[backendStageKey].status;
    }
    if (lifecycleKey === 'testing') {
      if (activeIssues.length > 0) return 'failed';
      const tasks = currentProject.blueprint?.development_tasks || [];
      if (tasks.some((t) => t.status === 'verified')) return 'approved';
    }
    if (lifecycleKey === 'diagnosis' || lifecycleKey === 'repair') {
      if (activeIssues.some((i) => i.status === 'UNDER_REPAIR')) return 'running';
      if (issues.some((i) => i.status === 'RESOLVED')) return 'approved';
    }
    if (lifecycleKey === 'final_validation') {
      if (currentProject.status === 'completed' && activeIssues.length === 0) return 'approved';
    }
    return 'pending';
  };

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="ROGERS // STRATEGIC ENGINEERING COMMAND"
        title={currentProject ? `Mission Control: ${currentProject.name}` : 'Command Center'}
        description="Coordinate architecture, development, automated verification, and live mission telemetry from a unified engineering workstation."
        badge={
          <StatusBadge tone={systemHealth?.status === 'healthy' ? 'blue' : 'amber'}>
            <span>
              Provider: {systemHealth?.active_provider || 'builtin-expert'}
            </span>
          </StatusBadge>
        }
        actions={
          <>
            <button
              type="button"
              onClick={() => setShowNewMissionForm((v) => !v)}
              className="px-4 py-2.5 rounded-xl identity-accent-bg text-[15px] font-semibold shadow-sm transition-colors flex items-center gap-2"
            >
              <Plus className="w-4 h-4" />
              <span>{showNewMissionForm && currentProject ? 'Hide Mission Brief' : 'New Mission'}</span>
            </button>
            {currentProject && (
              <button
                type="button"
                onClick={() => onNavigateWorkspace('live_progress')}
                className="px-4 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-[15px] font-semibold transition-colors flex items-center gap-2"
              >
                <Activity className="w-4 h-4 text-blue-700" />
                <span>Live Progress</span>
              </button>
            )}
          </>
        }
      />

      {/* Occasional Randomized Avengers Easter Egg (Unobtrusive & Disableable) */}
      {preferences.easterEggsEnabled && activeIssues.length === 0 && (
        <div className="glass-panel rounded-xl px-4 py-3 flex items-center justify-between gap-3 border-l-4 border-l-blue-700">
          <div className="flex items-center gap-2.5 text-[14px] text-slate-700">
            <Sparkles className="w-4 h-4 text-blue-700 shrink-0" />
            <span className="font-medium">{easterEgg}</span>
          </div>
          <button
            type="button"
            onClick={() => onUpdatePreferences({ easterEggsEnabled: false })}
            className="text-xs text-slate-500 hover:text-slate-800 shrink-0"
          >
            Hide tips
          </button>
        </div>
      )}

      {/* New Mission Form when launching or toggled */}
      {(showNewMissionForm || !currentProject) && (
        <GlassPanel className="p-2 sm:p-4">
          <ProjectForm
            onSubmit={async (name, idea) => {
              await onStartProject(name, idea);
              setShowNewMissionForm(false);
            }}
            isLoading={isLoadingStage}
          />
        </GlassPanel>
      )}

      {/* Operational Status Summary — real backend metrics only */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <MetricCard
          label="Active Mission"
          value={currentProject ? currentProject.name : 'Standby'}
          helper={currentProject ? `Stage: ${currentProject.current_stage || 'research'}` : 'No mission selected'}
          tone="identity"
        />
        <MetricCard
          label="Tasks Verified"
          value={
            currentProject?.blueprint?.development_tasks?.length
              ? `${currentProject.blueprint.development_tasks.filter((t) => t.status === 'verified' || t.status === 'completed').length}/${currentProject.blueprint.development_tasks.length}`
              : '0/0'
          }
          helper={currentProject ? `Status: ${currentProject.status}` : 'Awaiting mission blueprint'}
          tone="green"
        />
        <MetricCard
          label="Approvals Pending"
          value={
            currentProject
              ? Object.values(currentProject.stages || {}).filter((s) => s.status === 'waiting_approval').length
              : 0
          }
          helper="Human-in-the-loop gates"
          tone="amber"
        />
        <MetricCard
          label="Red Siren Alerts"
          value={activeIssues.length}
          helper={activeIssues.length > 0 ? 'Requires validation & repair' : 'Security perimeter clear'}
          tone={activeIssues.length > 0 ? 'red' : 'green'}
        />
      </div>

      {/* ROGERS 2.0 Avengers Command Center */}
      <AvengersCommandCenter
        project={currentProject}
        activeIdentity={activeIdentity}
        onSelectIdentity={onSelectIdentity}
      />

      {/* ROGERS 2.0 Project Delivery, Setup Guide & Post-Delivery Support */}
      {currentProject && <PostDeliverySupportPanel project={currentProject} />}

      {/* Military Command Lifecycle Bar */}
      {currentProject && (
        <GlassPanel className="p-5 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-[20px] font-bold text-slate-900">
                Mission Lifecycle Pipeline
              </h2>
              <p className="text-[14px] text-slate-600">
                Current stage: <span className="font-mono font-semibold text-blue-800">{currentProject.current_stage || 'research'}</span> • Status: <span className="font-semibold">{currentProject.status}</span>
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigateWorkspace('design')}
              className="text-sm font-semibold text-blue-700 hover:text-blue-900 flex items-center gap-1"
            >
              <span>Inspect Stages & Approvals</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-9 gap-2.5">
            {MISSION_LIFECYCLE.map((step) => {
              const st = getLifecycleStatus(step.backendStageKey, step.key);
              const isCurrent = currentProject.current_stage === step.backendStageKey;
              let cardStyle = 'bg-slate-50 border-slate-200 text-slate-600';
              let icon = <Clock className="w-4 h-4 text-slate-400" />;
              if (st === 'approved' || st === 'completed') {
                cardStyle = 'bg-emerald-50/80 border-emerald-200 text-emerald-900';
                icon = <CheckCircle2 className="w-4 h-4 text-emerald-600" />;
              } else if (st === 'failed') {
                cardStyle = 'bg-red-50 border-red-300 text-red-900';
                icon = <AlertTriangle className="w-4 h-4 text-red-600" />;
              } else if (st === 'running' || st === 'waiting_approval' || isCurrent) {
                cardStyle = 'bg-blue-50 border-blue-300 text-blue-900 ring-1 ring-blue-300';
                icon = <Activity className="w-4 h-4 text-blue-700" />;
              }

              return (
                <div
                  key={step.key}
                  className={`rounded-xl border p-3 flex flex-col justify-between gap-2 ${cardStyle}`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-mono font-bold tracking-wider">
                      {step.commandCode}
                    </span>
                    {icon}
                  </div>
                  <div className="text-[13px] font-semibold leading-snug">
                    {step.label}
                  </div>
                </div>
              );
            })}
          </div>
        </GlassPanel>
      )}

      {/* Dedicated Workspace Launchers */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <GlassPanel variant="design" className="p-5 flex flex-col justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="p-2.5 rounded-xl bg-stone-100 border border-stone-200 text-slate-800">
                <Compass className="w-5 h-5" />
              </span>
              <span className="text-xs font-mono font-semibold text-slate-500">WHITE STUDIO</span>
            </div>
            <h3 className="text-[20px] font-bold text-slate-900">Design & Architecture</h3>
            <p className="text-[14px] text-slate-600">
              Requirements, research, system architecture, tech stack selection, and operator approvals.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('design')}
            className="w-full py-2.5 px-4 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-[15px] font-semibold transition-colors flex items-center justify-center gap-2"
          >
            <span>Open Design Studio</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>

        <GlassPanel variant="dev" className="p-5 flex flex-col justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="p-2.5 rounded-xl bg-blue-100 border border-blue-200 text-blue-800">
                <Code2 className="w-5 h-5" />
              </span>
              <span className="text-xs font-mono font-semibold text-blue-700">BLUE CORPS</span>
            </div>
            <h3 className="text-[20px] font-bold text-slate-900">Development</h3>
            <p className="text-[14px] text-slate-600">
              Implementation tasks, source generation, scaffolding, Git publishing, and deployment.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('development')}
            className="w-full py-2.5 px-4 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[15px] font-semibold transition-colors flex items-center justify-center gap-2"
          >
            <span>Open Development</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>

        <GlassPanel variant="testing" className="p-5 flex flex-col justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="p-2.5 rounded-xl bg-red-100 border border-red-200 text-red-700">
                <ShieldAlert className="w-5 h-5" />
              </span>
              <span className="text-xs font-mono font-semibold text-red-700">RED SIREN QA</span>
            </div>
            <h3 className="text-[20px] font-bold text-slate-900">Testing & QA</h3>
            <p className="text-[14px] text-slate-600">
              Automated unit & security validation, test failure diagnostics, and Red Siren tracking.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('testing')}
            className="w-full py-2.5 px-4 rounded-xl bg-red-700 hover:bg-red-800 text-white text-[15px] font-semibold transition-colors flex items-center justify-center gap-2"
          >
            <span>Open Testing ({activeIssues.length} active)</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>

        <GlassPanel variant="hulk" className="p-5 flex flex-col justify-between gap-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="p-2.5 rounded-xl bg-emerald-100 border border-emerald-200 text-emerald-800">
                <Hammer className="w-5 h-5" />
              </span>
              <span className="text-xs font-mono font-semibold text-emerald-700">GREEN REPAIR</span>
            </div>
            <h3 className="text-[20px] font-bold text-slate-900">HULK SMASH MODE</h3>
            <p className="text-[14px] text-slate-600">
              Dedicated bug-fixing & vulnerability repair workstation with automated re-validation.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('hulk')}
            className="w-full py-2.5 px-4 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-[15px] font-semibold transition-colors flex items-center justify-center gap-2"
          >
            <span>Launch Hulk Smash</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>
      </div>

      {/* Bottom Summary Row: Recent Missions + AI Team & Active Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <GlassPanel className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-[20px] font-bold text-slate-900">Recent Missions</h2>
            <button
              type="button"
              onClick={() => onNavigateWorkspace('archive')}
              className="text-sm font-semibold text-blue-700 hover:text-blue-900"
            >
              View Archive ({projects.length})
            </button>
          </div>
          {projects.length === 0 ? (
            <p className="text-[15px] text-slate-600">
              No missions recorded yet. Launch a new mission above to begin.
            </p>
          ) : (
            <div className="space-y-2.5">
              {projects.slice(0, 4).map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onSelectProject(p)}
                  className={`w-full text-left p-3.5 rounded-xl border transition-colors flex items-center justify-between gap-3 ${
                    currentProject?.id === p.id
                      ? 'bg-blue-50/80 border-blue-300'
                      : 'bg-white/70 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="text-[15px] font-semibold text-slate-900 truncate">{p.name}</div>
                    <div className="text-[13px] text-slate-500 truncate">{p.idea}</div>
                  </div>
                  <StatusBadge tone={p.status === 'completed' ? 'green' : 'blue'}>
                    <span>{p.status}</span>
                  </StatusBadge>
                </button>
              ))}
            </div>
          )}
        </GlassPanel>

        <GlassPanel className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-[20px] font-bold text-slate-900">Command Readiness & Alerts</h2>
            <button
              type="button"
              onClick={() => onNavigateWorkspace('ai_team')}
              className="text-sm font-semibold text-blue-700 hover:text-blue-900 flex items-center gap-1"
            >
              <Users className="w-4 h-4" />
              <span>AI Team</span>
            </button>
          </div>

          <div className="space-y-3 text-[15px]">
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between">
              <span className="font-medium text-slate-700">Active AI Provider</span>
              <span className="font-mono text-sm font-semibold text-blue-800 uppercase">
                {systemHealth?.active_provider || 'builtin-expert'}
              </span>
            </div>

            {activeIssues.length > 0 ? (
              <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 text-red-900">
                  <Siren className="w-5 h-5 text-red-600 shrink-0" />
                  <span className="font-semibold">
                    {activeIssues.length} unresolved Red Siren {activeIssues.length === 1 ? 'alert' : 'alerts'}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigateWorkspace('hulk')}
                  className="px-3 py-1.5 rounded-lg bg-emerald-700 text-white text-sm font-semibold"
                >
                  Repair
                </button>
              </div>
            ) : (
              <div className="p-3.5 rounded-xl bg-emerald-50/70 border border-emerald-200 text-emerald-900 flex items-center gap-2.5">
                <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                <span className="font-medium">All security & testing perimeters clear.</span>
              </div>
            )}
          </div>
        </GlassPanel>
      </div>
    </div>
  );
};
