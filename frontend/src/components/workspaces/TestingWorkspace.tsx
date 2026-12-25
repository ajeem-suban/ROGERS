import React, { useState } from 'react';
import {
  ShieldAlert,
  Play,
  CheckCircle2,
  Siren,
  Hammer,
  Loader2,
  ArrowRight,
} from 'lucide-react';
import { runProjectTests } from '../../api/rogers';
import { Project, RedSirenIssue, TestRunResponse, WorkspaceId } from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';

interface TestingWorkspaceProps {
  project: Project | null;
  departmentName: string;
  issues: RedSirenIssue[];
  onRefreshIssues: () => Promise<void>;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
  onSelectIssueForRepair: (issue: RedSirenIssue) => void;
}

export const TestingWorkspace: React.FC<TestingWorkspaceProps> = ({
  project,
  departmentName,
  issues,
  onRefreshIssues,
  onNavigateWorkspace,
  onSelectIssueForRepair,
}) => {
  const [isRunning, setIsRunning] = useState(false);
  const [lastRun, setLastRun] = useState<TestRunResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!project) {
    return (
      <div className="max-w-6xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <WorkspaceHeader
          eyebrow={`TESTING & QA // ${departmentName.toUpperCase()}`}
          title="Testing & Verification"
          description="Select a mission to execute automated validation, pytest suites, and Red Siren security monitoring."
          accentColor="red"
        />
        <GlassPanel variant="testing" className="p-8 text-center space-y-4">
          <ShieldAlert className="w-10 h-10 text-red-700 mx-auto" />
          <h2 className="text-[22px] font-bold text-slate-900">No Active Mission Selected</h2>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('command')}
            className="px-5 py-2.5 rounded-xl bg-red-700 hover:bg-red-800 text-white text-[15px] font-semibold inline-flex items-center gap-2"
          >
            <span>Return to Command Center</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>
      </div>
    );
  }

  const activeIssues = issues.filter((i) => i.status !== 'RESOLVED');
  const resolvedIssues = issues.filter((i) => i.status === 'RESOLVED');

  const handleRunTests = async () => {
    setIsRunning(true);
    setErrorMsg(null);
    try {
      const res = await runProjectTests(project.id);
      setLastRun(res);
      await onRefreshIssues();
    } catch (err: any) {
      setErrorMsg(err.message || 'Failed to execute project test suite.');
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow={`TESTING & QA // ${departmentName.toUpperCase()}`}
        title={`Verification: ${project.name}`}
        description="Red-team quality assurance workstation for automated unit/integration testing, static validation, and Red Siren issue tracking."
        accentColor="red"
        badge={
          <StatusBadge tone={activeIssues.length > 0 ? 'red' : 'green'} pulse={activeIssues.length > 0}>
            <Siren className="w-3.5 h-3.5" />
            <span>
              {activeIssues.length > 0
                ? `${activeIssues.length} Active Red Siren`
                : 'All Clear'}
            </span>
          </StatusBadge>
        }
        actions={
          <button
            type="button"
            onClick={handleRunTests}
            disabled={isRunning}
            className="px-5 py-2.5 rounded-xl bg-red-700 hover:bg-red-800 disabled:opacity-50 text-white text-[15px] font-semibold shadow-sm transition-colors flex items-center gap-2"
          >
            {isRunning ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            <span>{isRunning ? 'Running Verification...' : 'Run Validation & Tests'}</span>
          </button>
        }
      />

      {errorMsg && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-300 text-red-900 text-[15px]">
          {errorMsg}
        </div>
      )}

      {lastRun && (
        <GlassPanel variant="testing" className="p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[20px] font-bold text-slate-900">Latest Verification Run</h2>
            <div className="flex items-center gap-2">
              <StatusBadge tone={lastRun.validation.status === 'passed' ? 'green' : 'red'}>
                <span>Static Check: {lastRun.validation.status}</span>
              </StatusBadge>
              <StatusBadge tone={lastRun.test_result.status === 'passed' ? 'green' : lastRun.test_result.status === 'no_tests' ? 'neutral' : 'red'}>
                <span>
                  Tests: {lastRun.test_result.tests_passed}/{lastRun.test_result.tests_total} ({lastRun.test_result.status})
                </span>
              </StatusBadge>
            </div>
          </div>
          {lastRun.test_result.stdout && (
            <pre className="p-3.5 rounded-xl bg-slate-900 text-slate-100 text-[13px] font-mono overflow-x-auto max-h-64">
              {lastRun.test_result.stdout}
            </pre>
          )}
          {lastRun.test_result.stderr && (
            <pre className="p-3.5 rounded-xl bg-red-950 text-red-100 text-[13px] font-mono overflow-x-auto max-h-48">
              {lastRun.test_result.stderr}
            </pre>
          )}
        </GlassPanel>
      )}

      {/* Active Red Siren Issues */}
      <GlassPanel variant="testing" className="p-5 sm:p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Siren className="w-5 h-5 text-red-700" />
            <h2 className="text-[20px] font-bold text-slate-900">
              Active Red Siren Alerts ({activeIssues.length})
            </h2>
          </div>
        </div>

        {activeIssues.length === 0 ? (
          <div className="p-4 rounded-xl bg-emerald-50/80 border border-emerald-200 text-emerald-900 flex items-center gap-2.5 text-[15px]">
            <CheckCircle2 className="w-5 h-5 text-emerald-700 shrink-0" />
            <span>No active bugs or security vulnerabilities detected.</span>
          </div>
        ) : (
          <div className="space-y-3">
            {activeIssues.map((issue) => (
              <div
                key={issue.id}
                className="p-4 rounded-xl bg-white border border-red-200 space-y-3"
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded bg-red-700 text-white text-xs font-mono font-bold">
                      {issue.severity}
                    </span>
                    <span className="text-[16px] font-bold text-slate-900">{issue.title}</span>
                    <StatusBadge
                      tone={issue.status === 'UNDER_REPAIR' ? 'amber' : 'red'}
                      pulse={issue.status === 'UNDER_REPAIR'}
                    >
                      <span>{issue.status}</span>
                    </StatusBadge>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      onSelectIssueForRepair(issue);
                      onNavigateWorkspace('hulk');
                    }}
                    className="px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-[14px] font-semibold inline-flex items-center gap-2 shrink-0"
                  >
                    <Hammer className="w-4 h-4" />
                    <span>Assign to Hulk Smash Mode</span>
                  </button>
                </div>
                <p className="text-[14px] text-slate-700">{issue.description}</p>
                <div className="flex flex-wrap gap-4 text-[13px] font-mono text-slate-500">
                  <span>Component: {issue.affected_component}</span>
                  <span>Assigned: {issue.assigned_developer}</span>
                  <span>Source: {issue.detection_source}</span>
                  <span>Detected: {new Date(issue.detected_at).toLocaleTimeString()}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </GlassPanel>

      {/* Resolved History */}
      {resolvedIssues.length > 0 && (
        <GlassPanel variant="testing" className="p-5 sm:p-6 space-y-3">
          <h2 className="text-[20px] font-bold text-slate-900">
            Validated & Resolved Issues ({resolvedIssues.length})
          </h2>
          <div className="space-y-2">
            {resolvedIssues.map((issue) => (
              <div
                key={issue.id}
                className="p-3.5 rounded-xl bg-white/80 border border-slate-200 flex items-center justify-between gap-3"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
                  <span className="text-[15px] font-medium text-slate-800 truncate">
                    {issue.title} — {issue.affected_component}
                  </span>
                </div>
                <StatusBadge tone="green">
                  <span>RESOLVED</span>
                </StatusBadge>
              </div>
            ))}
          </div>
        </GlassPanel>
      )}
    </div>
  );
};
