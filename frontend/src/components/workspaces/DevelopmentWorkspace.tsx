import React, { useState } from 'react';
import {
  Code2,
  Cpu,
  FolderGit2,
  FileCode,
  ShieldCheck,
  Users,
  ArrowRight,
  Play,
  Sparkles,
  RotateCcw,
  RefreshCw,
  AlertTriangle,
  History,
  CheckCircle2,
} from 'lucide-react';
import {
  getTaskCheckpoint,
  restartTask,
  resumeTask,
  retryTaskStep,
} from '../../api/rogers';
import { AVENGERS_DIALOGUES } from '../../design/tokens';
import { DevelopmentTask, Project, WorkspaceId } from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';
import { ScaffoldPanel } from '../ScaffoldPanel';
import { MissionControlPanel } from '../MissionControlPanel';
import { ParallelAgentPanel } from '../ParallelAgentPanel';
import { GitPanel } from '../GitPanel';
import { DeliveryPanel } from '../DeliveryPanel';
import { DeploymentPanel } from '../DeploymentPanel';
import { TaskImplementationModal } from '../TaskImplementationModal';

interface DevelopmentWorkspaceProps {
  project: Project | null;
  departmentName: string;
  systemHealth: { status: string; active_provider: string } | null;
  onRefreshProject: () => Promise<void>;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
}

type DevTab = 'tasks' | 'mission' | 'parallel' | 'scaffold' | 'git' | 'deploy' | 'delivery';

export const DevelopmentWorkspace: React.FC<DevelopmentWorkspaceProps> = ({
  project,
  departmentName,
  systemHealth,
  onRefreshProject,
  onNavigateWorkspace,
}) => {
  const [activeTab, setActiveTab] = useState<DevTab>('tasks');
  const [selectedTask, setSelectedTask] = useState<DevelopmentTask | null>(null);
  const [isImplOpen, setIsImplOpen] = useState(false);
  const [recoveryBusyId, setRecoveryBusyId] = useState<string | null>(null);
  const [recoveryMsg, setRecoveryMsg] = useState<string | null>(null);
  const [recoveryErr, setRecoveryErr] = useState<string | null>(null);
  const [expandedTaskId, setExpandedTaskId] = useState<string | null>(null);
  const [checkpointDetails, setCheckpointDetails] = useState<
    Record<string, { last_error: string | null; execution_history: Array<Record<string, any>>; checkpoint: Record<string, any> | null }>
  >({});
  const [restartConfirmTask, setRestartConfirmTask] = useState<DevelopmentTask | null>(null);

  const handleResume = async (task: DevelopmentTask) => {
    if (!project || !task.id) return;
    setRecoveryBusyId(task.id);
    setRecoveryMsg(null);
    setRecoveryErr(null);
    try {
      await resumeTask(project.id, task.id);
      setRecoveryMsg(`Task '${task.title}' resumed from checkpoint.`);
      await onRefreshProject();
    } catch (err: any) {
      setRecoveryErr(err?.message || `Failed to resume '${task.title}'.`);
    } finally {
      setRecoveryBusyId(null);
    }
  };

  const handleRetryStep = async (task: DevelopmentTask) => {
    if (!project || !task.id) return;
    setRecoveryBusyId(task.id);
    setRecoveryMsg(null);
    setRecoveryErr(null);
    try {
      await retryTaskStep(project.id, task.id);
      setRecoveryMsg(`Retried failed step for '${task.title}'.`);
      await onRefreshProject();
    } catch (err: any) {
      setRecoveryErr(err?.message || `Failed to retry step for '${task.title}'.`);
    } finally {
      setRecoveryBusyId(null);
    }
  };

  const handleConfirmRestart = async () => {
    if (!project || !restartConfirmTask?.id) return;
    const t = restartConfirmTask;
    setRestartConfirmTask(null);
    setRecoveryBusyId(t.id!);
    setRecoveryMsg(null);
    setRecoveryErr(null);
    try {
      const res = await restartTask(project.id, t.id!, true);
      setRecoveryMsg(res.message);
      await onRefreshProject();
    } catch (err: any) {
      setRecoveryErr(err?.message || `Failed to restart '${t.title}'.`);
    } finally {
      setRecoveryBusyId(null);
    }
  };

  const handleToggleDetails = async (task: DevelopmentTask) => {
    if (!project || !task.id) return;
    if (expandedTaskId === task.id) {
      setExpandedTaskId(null);
      return;
    }
    setExpandedTaskId(task.id);
    try {
      const info = await getTaskCheckpoint(project.id, task.id);
      setCheckpointDetails((prev) => ({
        ...prev,
        [task.id!]: {
          last_error: info.last_error,
          execution_history: info.execution_history || [],
          checkpoint: info.checkpoint,
        },
      }));
    } catch (err: any) {
      setRecoveryErr(err?.message || 'Failed to load task checkpoint details.');
    }
  };

  if (!project) {
    return (
      <div className="max-w-6xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <WorkspaceHeader
          eyebrow={`DEVELOPMENT WORKSTATION // ${departmentName.toUpperCase()}`}
          title="Development"
          description="Select or launch a mission to implement tasks, scaffold files, and run code reviews."
          accentColor="blue"
        />
        <GlassPanel variant="dev" className="p-8 text-center space-y-4">
          <Code2 className="w-10 h-10 text-blue-700 mx-auto" />
          <h2 className="text-[22px] font-bold text-slate-900">No Active Project</h2>
          <p className="text-[15px] text-slate-600 max-w-lg mx-auto">
            Launch a mission from the Command Center first so the Developer AI can access your blueprint and tasks.
          </p>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('command')}
            className="px-5 py-2.5 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[15px] font-semibold inline-flex items-center gap-2"
          >
            <span>Return to Command Center</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>
      </div>
    );
  }

  const tasks = project.blueprint?.development_tasks || [];
  const completedCount = tasks.filter((t) => t.status === 'verified' || t.status === 'completed').length;
  const isEndgameActive =
    tasks.length > 0 && completedCount === tasks.length - 1 && tasks.some((t) => t.status === 'implementing' || t.status === 'validating');

  const tabs: { id: DevTab; label: string; icon: React.FC<{ className?: string }> }[] = [
    { id: 'tasks', label: `Tasks (${tasks.length})`, icon: Code2 },
    { id: 'mission', label: 'Sequential Mission', icon: Play },
    { id: 'parallel', label: 'Parallel Agents', icon: Users },
    { id: 'scaffold', label: 'Scaffold', icon: FileCode },
    { id: 'git', label: 'Git & Publishing', icon: FolderGit2 },
    { id: 'deploy', label: 'Deployment', icon: ShieldCheck },
    { id: 'delivery', label: 'Delivery', icon: Cpu },
  ];

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow={`DEVELOPMENT WORKSTATION // ${departmentName.toUpperCase()}`}
        title={`Engineering: ${project.name}`}
        description="Blue-team development workstation for code generation, file modifications, AI review, and deployment."
        accentColor="blue"
        badge={
          <StatusBadge tone="blue">
            <span>AI Provider: {systemHealth?.active_provider || 'builtin-expert'}</span>
          </StatusBadge>
        }
        actions={
          <button
            type="button"
            onClick={() => onNavigateWorkspace('testing')}
            className="px-4 py-2.5 rounded-xl bg-red-700 hover:bg-red-800 text-white text-[15px] font-semibold transition-colors flex items-center gap-2"
          >
            <span>Proceed to Testing</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        }
      />

      {isEndgameActive && (
        <div className="glass-panel-dev rounded-2xl p-4 border-l-4 border-l-blue-700 animate-endgame-reveal flex items-center gap-3">
          <Sparkles className="w-5 h-5 text-blue-700 shrink-0" />
          <div>
            <div className="text-sm font-mono font-bold text-blue-900">
              {AVENGERS_DIALOGUES.finalStageRunning}
            </div>
            <div className="text-[14px] text-slate-700">
              Final development task is executing. Proceed to Testing & Final Validation once complete.
            </div>
          </div>
        </div>
      )}

      {/* Sub-navigation */}
      <div className="flex flex-wrap items-center gap-2">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-4 py-2.5 rounded-xl text-[14px] font-semibold transition-colors flex items-center gap-2 ${
                active
                  ? 'bg-blue-700 text-white shadow-sm'
                  : 'bg-white/80 border border-blue-200 text-slate-700 hover:bg-blue-50'
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {activeTab === 'tasks' && (
        <GlassPanel variant="dev" className="p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-[20px] font-bold text-slate-900 dark:text-slate-100">Development Tasks</h2>
              <p className="text-[14px] text-slate-600 dark:text-slate-300">
                {completedCount} of {tasks.length} tasks verified/completed
              </p>
            </div>
          </div>

          {recoveryMsg && (
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{recoveryMsg}</span>
            </div>
          )}
          {recoveryErr && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-900 text-sm flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{recoveryErr}</span>
            </div>
          )}

          {tasks.length === 0 ? (
            <p className="text-[15px] text-slate-600">
              No development tasks generated yet. Approve the Design & Architecture stages first.
            </p>
          ) : (
            <div className="space-y-3">
              {tasks.map((task, idx) => {
                const st = (task.status || 'pending').toLowerCase();
                const isFailed = st === 'failed' || st === 'interrupted';
                const canRecover = isFailed || st === 'recovering';
                const tid = task.id || String(idx);
                const details = task.id ? checkpointDetails[task.id] : undefined;
                const isBusy = recoveryBusyId === task.id;
                return (
                  <div
                    key={tid}
                    className="p-4 rounded-xl bg-white/90 dark:bg-slate-900/70 border border-blue-100 dark:border-slate-700 space-y-3"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[16px] font-semibold text-slate-900 dark:text-slate-100">{task.title}</span>
                          <StatusBadge
                            tone={
                              st === 'verified' || st === 'completed'
                                ? 'green'
                                : isFailed
                                ? 'red'
                                : st === 'recovering'
                                ? 'amber'
                                : 'blue'
                            }
                          >
                            <span>{st}</span>
                          </StatusBadge>
                        </div>
                        <p className="text-[14px] text-slate-600 dark:text-slate-300">{task.description}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        {canRecover && (
                          <>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void handleResume(task)}
                              className="px-3 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5"
                            >
                              <Play className="w-3.5 h-3.5" />
                              <span>{isBusy ? 'Working...' : 'Resume Task'}</span>
                            </button>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void handleRetryStep(task)}
                              className="px-3 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5"
                            >
                              <RefreshCw className="w-3.5 h-3.5" />
                              <span>Retry Failed Step</span>
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedTask(task);
                            setIsImplOpen(true);
                          }}
                          className="px-3.5 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold transition-colors"
                        >
                          {task.implementation_result ? 'Inspect / Re-run' : 'Implement Task'}
                        </button>
                        {task.id && (
                          <>
                            <button
                              type="button"
                              onClick={() => void handleToggleDetails(task)}
                              className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-semibold inline-flex items-center gap-1"
                            >
                              <History className="w-3.5 h-3.5" />
                              <span>{expandedTaskId === task.id ? 'Hide Details' : 'View Details'}</span>
                            </button>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => setRestartConfirmTask(task)}
                              className="px-3 py-2 rounded-xl border border-red-300 text-red-700 hover:bg-red-50 text-xs font-semibold inline-flex items-center gap-1"
                            >
                              <RotateCcw className="w-3.5 h-3.5" />
                              <span>Restart Task</span>
                            </button>
                          </>
                        )}
                      </div>
                    </div>

                    {expandedTaskId === task.id && details && (
                      <div className="pt-3 border-t border-slate-200 dark:border-slate-700 space-y-2 text-xs">
                        {details.last_error && (
                          <div className="p-2.5 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800 text-red-800 dark:text-red-200 font-mono">
                            <strong>Last Error:</strong> {details.last_error}
                          </div>
                        )}
                        <div className="font-mono text-slate-600 dark:text-slate-300">
                          Checkpoint step: {details.checkpoint?.current_step || 'none'} • Retries: {details.checkpoint?.retry_count ?? 0}
                        </div>
                        <div className="space-y-1">
                          <div className="font-semibold text-slate-700 dark:text-slate-200">Execution History</div>
                          {details.execution_history.length === 0 ? (
                            <div className="text-slate-500">No recovery or execution history recorded yet.</div>
                          ) : (
                            details.execution_history.map((h, i) => (
                              <div key={i} className="font-mono text-slate-600 dark:text-slate-400">
                                [{h.timestamp ? new Date(h.timestamp).toLocaleString() : '—'}] {h.event || h.status}: {h.message}
                              </div>
                            ))
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {restartConfirmTask && (
            <div
              role="dialog"
              aria-modal="true"
              className="p-4 rounded-xl bg-red-50 border border-red-300 space-y-3 text-sm"
            >
              <div className="font-bold text-red-900">
                Confirm Restart: {restartConfirmTask.title}
              </div>
              <p className="text-red-800">
                This resets the task state to <strong>pending</strong> for a fresh run. Existing generated project files will be <strong>retained</strong> and never silently deleted.
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => void handleConfirmRestart()}
                  className="px-3.5 py-1.5 rounded-lg bg-red-700 hover:bg-red-800 text-white text-xs font-semibold"
                >
                  Confirm Restart
                </button>
                <button
                  type="button"
                  onClick={() => setRestartConfirmTask(null)}
                  className="px-3.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </GlassPanel>
      )}

      {activeTab === 'mission' && (
        <GlassPanel variant="dev" className="p-5">
          <MissionControlPanel project={project} onRefreshProject={onRefreshProject} />
        </GlassPanel>
      )}

      {activeTab === 'parallel' && (
        <GlassPanel variant="dev" className="p-5">
          <ParallelAgentPanel project={project} onRefreshProject={onRefreshProject} />
        </GlassPanel>
      )}

      {activeTab === 'scaffold' && (
        <GlassPanel variant="dev" className="p-5">
          <ScaffoldPanel projectId={project.id} />
        </GlassPanel>
      )}

      {activeTab === 'git' && (
        <GlassPanel variant="dev" className="p-5">
          <GitPanel project={project} onRefreshProject={onRefreshProject} />
        </GlassPanel>
      )}

      {activeTab === 'deploy' && (
        <GlassPanel variant="dev" className="p-5">
          <DeploymentPanel project={project} onRefreshProject={onRefreshProject} />
        </GlassPanel>
      )}

      {activeTab === 'delivery' && (
        <GlassPanel variant="dev" className="p-5">
          <DeliveryPanel project={project} onRefreshProject={onRefreshProject} />
        </GlassPanel>
      )}

      {selectedTask && (
        <TaskImplementationModal
          isOpen={isImplOpen}
          onClose={() => setIsImplOpen(false)}
          projectId={project.id}
          projectName={project.name}
          task={selectedTask}
          onTaskUpdated={() => {
            void onRefreshProject();
          }}
        />
      )}
    </div>
  );
};
