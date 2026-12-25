import React, { useState } from 'react';
import {
  Hammer,
  CheckCircle2,
  Siren,
  Wrench,
  ShieldCheck,
  Loader2,
  ArrowRight,
} from 'lucide-react';
import { repairProjectIssue } from '../../api/rogers';
import { AVENGERS_DIALOGUES } from '../../design/tokens';
import { Project, RedSirenIssue, RepairIssueResponse, WorkspaceId } from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';

interface HulkSmashWorkspaceProps {
  project: Project | null;
  issues: RedSirenIssue[];
  selectedIssue: RedSirenIssue | null;
  onSelectIssue: (issue: RedSirenIssue) => void;
  onRefreshIssues: () => Promise<void>;
  onRefreshProject: () => Promise<void>;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
}

export const HulkSmashWorkspace: React.FC<HulkSmashWorkspaceProps> = ({
  project,
  issues,
  selectedIssue,
  onSelectIssue,
  onRefreshIssues,
  onRefreshProject,
  onNavigateWorkspace,
}) => {
  const [isSmashing, setIsSmashing] = useState(false);
  const [repairResponse, setRepairResponse] = useState<RepairIssueResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!project) {
    return (
      <div className="max-w-6xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <WorkspaceHeader
          eyebrow="HULK SMASH MODE // GREEN REPAIR WORKSTATION"
          title="HULK SMASH MODE"
          description="Select a mission with active Red Siren alerts to launch targeted bug & vulnerability repair."
          accentColor="green"
        />
        <GlassPanel variant="hulk" className="p-8 text-center space-y-4">
          <Hammer className="w-10 h-10 text-emerald-700 mx-auto" />
          <h2 className="text-[22px] font-bold text-slate-900">No Active Mission</h2>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('command')}
            className="px-5 py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-[15px] font-semibold inline-flex items-center gap-2"
          >
            <span>Return to Command Center</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>
      </div>
    );
  }

  const activeIssues = issues.filter((i) => i.status !== 'RESOLVED');
  const currentIssue =
    selectedIssue && issues.some((i) => i.id === selectedIssue.id)
      ? issues.find((i) => i.id === selectedIssue.id)!
      : activeIssues[0] || issues[0] || null;

  const handleHulkSmash = async () => {
    if (!currentIssue) return;
    setIsSmashing(true);
    setErrorMsg(null);
    setRepairResponse(null);
    try {
      const res = await repairProjectIssue(project.id, currentIssue.id);
      setRepairResponse(res);
      await onRefreshIssues();
      await onRefreshProject();
    } catch (err: any) {
      setErrorMsg(err.message || 'Repair workflow encountered an error.');
    } finally {
      setIsSmashing(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="HULK SMASH MODE // DEVELOPER BUG & VULNERABILITY REPAIR"
        title="HULK SMASH MODE"
        description="Dedicated green repair workstation. Triggers automated diagnosis, code repair, and re-validation. Red Siren clears only after validation passes."
        accentColor="green"
        badge={
          <StatusBadge tone={activeIssues.length > 0 ? 'green' : 'neutral'}>
            <Wrench className="w-3.5 h-3.5" />
            <span>{activeIssues.length} Pending Repair</span>
          </StatusBadge>
        }
        actions={
          <button
            type="button"
            onClick={() => onNavigateWorkspace('testing')}
            className="px-4 py-2.5 rounded-xl border border-emerald-300 bg-white hover:bg-emerald-50 text-emerald-900 text-[15px] font-semibold transition-colors"
          >
            View Testing & Red Siren
          </button>
        }
      />

      {errorMsg && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-300 text-red-900 text-[15px]">
          {errorMsg}
        </div>
      )}

      {!currentIssue ? (
        <GlassPanel variant="hulk" className="p-8 text-center space-y-3">
          <CheckCircle2 className="w-10 h-10 text-emerald-700 mx-auto" />
          <h2 className="text-[22px] font-bold text-slate-900">No Bugs Assigned</h2>
          <p className="text-[15px] text-slate-600">
            Run verification in the Testing workspace to detect any issues requiring Hulk Smash repair.
          </p>
        </GlassPanel>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          {/* Issue Queue */}
          <GlassPanel variant="hulk" className="p-5 space-y-3">
            <h2 className="text-[18px] font-bold text-slate-900">Assigned Issues ({issues.length})</h2>
            <div className="space-y-2">
              {issues.map((issue) => (
                <button
                  key={issue.id}
                  type="button"
                  onClick={() => onSelectIssue(issue)}
                  className={`w-full text-left p-3.5 rounded-xl border transition-colors ${
                    currentIssue.id === issue.id
                      ? 'bg-emerald-50 border-emerald-400'
                      : 'bg-white/80 border-emerald-100 hover:bg-emerald-50/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[14px] font-bold text-slate-900 truncate">{issue.title}</span>
                    <span className="text-xs font-mono font-semibold text-emerald-800">{issue.status}</span>
                  </div>
                  <div className="text-[13px] text-slate-600 truncate mt-0.5">
                    {issue.affected_component}
                  </div>
                </button>
              ))}
            </div>
          </GlassPanel>

          {/* Active Repair Workstation */}
          <GlassPanel variant="hulk" className="lg:col-span-2 p-6 space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-emerald-200">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded bg-red-700 text-white text-xs font-mono font-bold">
                    {currentIssue.severity}
                  </span>
                  <StatusBadge
                    tone={currentIssue.status === 'RESOLVED' ? 'green' : 'red'}
                    pulse={currentIssue.status === 'UNDER_REPAIR'}
                  >
                    <Siren className="w-3.5 h-3.5" />
                    <span>{currentIssue.status}</span>
                  </StatusBadge>
                </div>
                <h2 className="text-[22px] font-bold text-slate-900">{currentIssue.title}</h2>
              </div>

              <button
                type="button"
                onClick={handleHulkSmash}
                disabled={isSmashing || currentIssue.status === 'RESOLVED'}
                className="px-6 py-3 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-[16px] font-bold tracking-wide shadow-md transition-all flex items-center justify-center gap-2.5 shrink-0"
              >
                {isSmashing ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    <span>SMASHING & VALIDATING...</span>
                  </>
                ) : (
                  <>
                    <Hammer className="w-5 h-5" />
                    <span>{AVENGERS_DIALOGUES.hulkRepair}</span>
                  </>
                )}
              </button>
            </div>

            <div className="space-y-3 text-[15px] text-slate-700">
              <div>
                <div className="text-xs font-mono font-semibold text-emerald-800">ERROR DETAILS</div>
                <p className="mt-1 p-3.5 rounded-xl bg-white border border-emerald-200 font-mono text-[13px] text-slate-800">
                  {currentIssue.description}
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[14px]">
                <div className="p-3.5 rounded-xl bg-white/90 border border-emerald-200">
                  <div className="text-xs font-mono text-slate-500">AFFECTED COMPONENT</div>
                  <div className="font-semibold text-slate-900 mt-0.5">{currentIssue.affected_component}</div>
                </div>
                <div className="p-3.5 rounded-xl bg-white/90 border border-emerald-200">
                  <div className="text-xs font-mono text-slate-500">ASSIGNED DEVELOPER</div>
                  <div className="font-semibold text-slate-900 mt-0.5">{currentIssue.assigned_developer}</div>
                </div>
              </div>

              {currentIssue.repair_info && (
                <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-950 text-[14px]">
                  <span className="font-semibold">Repair Log:</span> {currentIssue.repair_info}
                </div>
              )}

              {repairResponse && (
                <div className="p-4 rounded-xl bg-white border border-emerald-300 space-y-2">
                  <div className="flex items-center gap-2 font-semibold text-slate-900">
                    <ShieldCheck className="w-5 h-5 text-emerald-700" />
                    <span>Validation Result: {repairResponse.issue?.validation_result || 'checked'}</span>
                  </div>
                  {repairResponse.test_result && (
                    <p className="text-[14px] text-slate-600 font-mono">
                      Tests passed: {repairResponse.test_result.tests_passed}/{repairResponse.test_result.tests_total} ({repairResponse.test_result.status})
                    </p>
                  )}
                </div>
              )}
            </div>
          </GlassPanel>
        </div>
      )}
    </div>
  );
};
