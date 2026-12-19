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
} from 'lucide-react';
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
              <h2 className="text-[20px] font-bold text-slate-900">Development Tasks</h2>
              <p className="text-[14px] text-slate-600">
                {completedCount} of {tasks.length} tasks verified/completed
              </p>
            </div>
          </div>

          {tasks.length === 0 ? (
            <p className="text-[15px] text-slate-600">
              No development tasks generated yet. Approve the Design & Architecture stages first.
            </p>
          ) : (
            <div className="space-y-3">
              {tasks.map((task, idx) => (
                <div
                  key={task.id || idx}
                  className="p-4 rounded-xl bg-white/90 border border-blue-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[16px] font-semibold text-slate-900">{task.title}</span>
                      <StatusBadge
                        tone={
                          task.status === 'verified' || task.status === 'completed'
                            ? 'green'
                            : task.status === 'failed'
                            ? 'red'
                            : 'blue'
                        }
                      >
                        <span>{task.status || 'pending'}</span>
                      </StatusBadge>
                    </div>
                    <p className="text-[14px] text-slate-600">{task.description}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedTask(task);
                      setIsImplOpen(true);
                    }}
                    className="px-4 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[14px] font-semibold shrink-0 transition-colors"
                  >
                    {task.implementation_result ? 'Inspect / Re-run' : 'Implement Task'}
                  </button>
                </div>
              ))}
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
