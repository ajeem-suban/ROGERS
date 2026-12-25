import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Clock,
  FileCode2,
  Radio,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Wifi,
  WifiOff,
  Wrench,
  ArrowRight,
} from 'lucide-react';
import { getProjectEventStreamUrl, pollProjectEvents } from '../../api/rogers';
import { AVENGERS_DIALOGUES } from '../../design/tokens';
import { MissionEvent, Project, RedSirenIssue, WorkspaceId } from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';

interface LiveProgressWorkspaceProps {
  project: Project | null;
  issues: RedSirenIssue[];
  systemHealth: { status: string; active_provider: string } | null;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
  onRefreshProject: () => Promise<void>;
}

type ConnectionState = 'connecting' | 'sse_live' | 'polling_fallback' | 'disconnected';

export const LiveProgressWorkspace: React.FC<LiveProgressWorkspaceProps> = ({
  project,
  issues,
  systemHealth,
  onNavigateWorkspace,
  onRefreshProject,
}) => {
  const [events, setEvents] = useState<MissionEvent[]>([]);
  const [connState, setConnState] = useState<ConnectionState>('disconnected');
  const lastSeqRef = useRef<number>(0);

  useEffect(() => {
    if (!project) {
      setEvents([]);
      setConnState('disconnected');
      lastSeqRef.current = 0;
      return;
    }

    let cancelled = false;
    let eventSource: EventSource | null = null;
    let pollTimer: number | null = null;

    const mergeEvents = (incoming: MissionEvent[]) => {
      if (incoming.length === 0) return;
      setEvents((prev) => {
        const seen = new Set(prev.map((e) => e.id));
        const next = [...prev];
        for (const ev of incoming) {
          if (!seen.has(ev.id)) {
            next.push(ev);
            seen.add(ev.id);
            if (ev.seq > lastSeqRef.current) {
              lastSeqRef.current = ev.seq;
            }
          }
        }
        return next.sort((a, b) => a.seq - b.seq);
      });
    };

    const startPolling = () => {
      if (cancelled || pollTimer !== null) return;
      setConnState('polling_fallback');
      const pollOnce = async () => {
        try {
          const batch = await pollProjectEvents(project.id, lastSeqRef.current);
          if (!cancelled) mergeEvents(batch);
        } catch {
          // keep trying cleanly
        }
      };
      void pollOnce();
      pollTimer = window.setInterval(pollOnce, 4000);
    };

    // Initial history fetch
    void pollProjectEvents(project.id, 0)
      .then((initial) => {
        if (!cancelled) mergeEvents(initial);
      })
      .catch(() => {});

    if (typeof EventSource !== 'undefined') {
      setConnState('connecting');
      eventSource = new EventSource(getProjectEventStreamUrl(project.id), {
        withCredentials: true,
      });

      eventSource.addEventListener('connected', () => {
        if (!cancelled) setConnState('sse_live');
      });

      eventSource.addEventListener('mission_event', (e: MessageEvent) => {
        try {
          const parsed = JSON.parse(e.data) as MissionEvent;
          if (!cancelled) {
            mergeEvents([parsed]);
          }
        } catch {
          // ignore malformed event payload
        }
      });

      eventSource.onerror = () => {
        if (cancelled) return;
        eventSource?.close();
        eventSource = null;
        startPolling();
      };
    } else {
      startPolling();
    }

    return () => {
      cancelled = true;
      eventSource?.close();
      if (pollTimer !== null) window.clearInterval(pollTimer);
    };
  }, [project?.id]);

  const metrics = useMemo(() => {
    if (!project) {
      return {
        stageEntries: [] as { name: string; label: string; status: string }[],
        completedOps: 0,
        totalOps: 0,
        progressPct: 0,
        pendingApprovals: 0,
        filesModified: [] as string[],
        testsPassed: 0,
        testsTotal: 0,
        testsFailed: 0,
      };
    }
    const stages = Object.values(project.stages || {});
    const tasks = project.blueprint?.development_tasks || [];
    const completedStages = stages.filter((s) => s.status === 'approved').length;
    const completedTasks = tasks.filter(
      (t) => t.status === 'verified' || t.status === 'completed'
    ).length;
    const totalOps = stages.length + tasks.length;
    const completedOps = completedStages + completedTasks;
    const progressPct = totalOps > 0 ? Math.round((completedOps / totalOps) * 100) : 0;
    const pendingApprovals = stages.filter((s) => s.status === 'waiting_approval').length;

    const filesSet = new Set<string>();
    for (const t of tasks) {
      for (const f of t.implementation_result?.files_changed || []) {
        filesSet.add(f);
      }
    }
    for (const ev of events) {
      const evFiles = ev.metadata?.files_changed;
      if (Array.isArray(evFiles)) {
        evFiles.forEach((f: string) => filesSet.add(f));
      }
    }

    let testsPassed = 0;
    let testsTotal = 0;
    let testsFailed = 0;
    for (const t of tasks) {
      if (t.implementation_result?.test_result) {
        testsPassed += t.implementation_result.test_result.tests_passed;
        testsTotal += t.implementation_result.test_result.tests_total;
        testsFailed += t.implementation_result.test_result.tests_failed;
      }
    }

    return {
      stageEntries: stages,
      completedOps,
      totalOps,
      progressPct,
      pendingApprovals,
      filesModified: Array.from(filesSet),
      testsPassed,
      testsTotal,
      testsFailed,
    };
  }, [project, events]);

  if (!project) {
    return (
      <div className="max-w-6xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <WorkspaceHeader
          eyebrow="LIVE MISSION PROGRESS // REAL-TIME TELEMETRY"
          title="Live Mission Progress"
          description="Select or launch a mission in the Command Center to stream real-time backend operations, agent activity, and validation events."
          accentColor="blue"
        />
        <GlassPanel className="p-8 text-center space-y-4">
          <Activity className="w-10 h-10 text-blue-700 mx-auto" />
          <h2 className="text-[22px] font-bold text-slate-900">No Active Mission Stream</h2>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('command')}
            className="px-5 py-2.5 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[15px] font-semibold inline-flex items-center gap-2"
          >
            <span>Go to Command Center</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>
      </div>
    );
  }

  const activeIssues = issues.filter((i) => i.status !== 'RESOLVED');
  const latestEvent = events[events.length - 1];
  const isFinalStage =
    project.current_stage === 'development' ||
    latestEvent?.stage === 'final_validation' ||
    (metrics.totalOps > 0 && metrics.completedOps === metrics.totalOps - 1);

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="LIVE MISSION PROGRESS // SSE REAL-TIME TELEMETRY"
        title={`Live Mission: ${project.name}`}
        description="Real-time backend-driven operation stream, stage progress, file modifications, test outcomes, and repair activity."
        accentColor="blue"
        badge={
          <StatusBadge
            tone={
              connState === 'sse_live'
                ? 'green'
                : connState === 'polling_fallback'
                ? 'blue'
                : 'amber'
            }
          >
            {connState === 'sse_live' ? (
              <Wifi className="w-3.5 h-3.5" />
            ) : connState === 'polling_fallback' ? (
              <Radio className="w-3.5 h-3.5" />
            ) : (
              <WifiOff className="w-3.5 h-3.5" />
            )}
            <span>
              {connState === 'sse_live'
                ? 'SSE Connected'
                : connState === 'polling_fallback'
                ? 'Polling Fallback'
                : 'Connecting...'}
            </span>
          </StatusBadge>
        }
        actions={
          <button
            type="button"
            onClick={() => void onRefreshProject()}
            className="px-4 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-[14px] font-semibold flex items-center gap-2"
          >
            <RefreshCw className="w-4 h-4" />
            <span>Sync State</span>
          </button>
        }
      />

      {isFinalStage && project.status !== 'completed' && (
        <div className="glass-panel rounded-2xl p-4 border-l-4 border-l-blue-700 animate-endgame-reveal flex items-center gap-3">
          <Sparkles className="w-5 h-5 text-blue-700 shrink-0" />
          <div>
            <div className="text-sm font-mono font-bold text-blue-900">
              {AVENGERS_DIALOGUES.finalStageRunning}
            </div>
            <div className="text-[14px] text-slate-700">
              Final engineering stage is active. Completion will be confirmed only after validation passes.
            </div>
          </div>
        </div>
      )}

      {/* Top Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <GlassPanel className="p-5 space-y-2">
          <div className="text-xs font-mono font-semibold text-slate-500">OVERALL PROGRESS</div>
          <div className="text-[28px] font-bold text-slate-900">
            {metrics.progressPct}%
          </div>
          <div className="w-full h-2.5 rounded-full bg-slate-200 overflow-hidden">
            <div
              className="h-full bg-blue-700 rounded-full liquid-transition"
              style={{ width: `${metrics.progressPct}%` }}
            />
          </div>
          <div className="text-[13px] text-slate-600">
            {metrics.completedOps} of {metrics.totalOps} recorded operations complete
          </div>
        </GlassPanel>

        <GlassPanel className="p-5 space-y-1.5">
          <div className="text-xs font-mono font-semibold text-slate-500">CURRENT STAGE & AGENT</div>
          <div className="text-[20px] font-bold text-blue-900 capitalize">
            {project.current_stage || 'research'}
          </div>
          <div className="text-[14px] text-slate-700">
            Agent: <span className="font-semibold">{latestEvent?.agent || 'architect'}</span>
          </div>
          <div className="text-[13px] font-mono text-slate-500">
            Provider: {latestEvent?.provider || systemHealth?.active_provider || 'builtin-expert'}
          </div>
        </GlassPanel>

        <GlassPanel className="p-5 space-y-1.5">
          <div className="text-xs font-mono font-semibold text-slate-500">TEST & VALIDATION</div>
          <div className="text-[22px] font-bold text-slate-900">
            {metrics.testsPassed}/{metrics.testsTotal} Passed
          </div>
          <div className="text-[14px] text-slate-600">
            {metrics.testsFailed > 0 ? (
              <span className="text-red-700 font-semibold">{metrics.testsFailed} failed</span>
            ) : (
              <span>No test failures recorded</span>
            )}
          </div>
          <div className="text-[13px] text-slate-500">
            Approvals pending: {metrics.pendingApprovals}
          </div>
        </GlassPanel>

        <GlassPanel className="p-5 space-y-1.5">
          <div className="text-xs font-mono font-semibold text-slate-500">RED SIREN & REPAIRS</div>
          <div className="text-[22px] font-bold text-slate-900">
            {activeIssues.length} Active Alerts
          </div>
          <div className="text-[14px] text-slate-600">
            Files modified: {metrics.filesModified.length}
          </div>
          {activeIssues.length > 0 && (
            <button
              type="button"
              onClick={() => onNavigateWorkspace('hulk')}
              className="text-sm font-semibold text-emerald-700 hover:underline flex items-center gap-1"
            >
              <Wrench className="w-3.5 h-3.5" />
              <span>Open Hulk Smash Mode</span>
            </button>
          )}
        </GlassPanel>
      </div>

      {/* Event Timeline + Files & Stages */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <GlassPanel className="lg:col-span-2 p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-[20px] font-bold text-slate-900">Live Activity Timeline</h2>
            <span className="text-xs font-mono text-slate-500">{events.length} events</span>
          </div>

          {events.length === 0 ? (
            <div className="p-6 rounded-xl bg-slate-50 border border-slate-200 text-[15px] text-slate-600">
              Listening for backend events. Run a stage, implement a task, or execute tests to observe real-time activity.
            </div>
          ) : (
            <ol className="space-y-3">
              {events.map((ev) => (
                <li
                  key={ev.id}
                  className="p-3.5 rounded-xl bg-white/90 border border-slate-200 flex items-start gap-3"
                >
                  <span className="text-xs font-mono font-semibold text-slate-500 pt-0.5 shrink-0">
                    {new Date(ev.timestamp).toLocaleTimeString([], { hour12: false })}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-blue-50 text-blue-800 border border-blue-200">
                        {ev.stage.toUpperCase()}
                      </span>
                      {ev.agent && (
                        <span className="text-xs font-mono text-slate-500">{ev.agent}</span>
                      )}
                    </div>
                    <p className="text-[15px] text-slate-800 mt-1">{ev.message}</p>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </GlassPanel>

        <div className="space-y-5">
          <GlassPanel className="p-5 space-y-3">
            <h3 className="text-[18px] font-bold text-slate-900">Stage Status</h3>
            <div className="space-y-2">
              {metrics.stageEntries.map((s) => (
                <div
                  key={s.name}
                  className="p-3 rounded-xl bg-white/80 border border-slate-200 flex items-center justify-between text-[14px]"
                >
                  <span className="font-medium text-slate-800">{s.label}</span>
                  <span className="inline-flex items-center gap-1 font-mono text-xs font-semibold text-slate-700">
                    {s.status === 'approved' ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                    ) : s.status === 'failed' ? (
                      <ShieldAlert className="w-3.5 h-3.5 text-red-600" />
                    ) : (
                      <Clock className="w-3.5 h-3.5 text-blue-600" />
                    )}
                    {s.status}
                  </span>
                </div>
              ))}
            </div>
          </GlassPanel>

          <GlassPanel className="p-5 space-y-3">
            <h3 className="text-[18px] font-bold text-slate-900 flex items-center gap-2">
              <FileCode2 className="w-4 h-4 text-blue-700" />
              <span>Files Modified ({metrics.filesModified.length})</span>
            </h3>
            {metrics.filesModified.length === 0 ? (
              <p className="text-[14px] text-slate-600">No files modified yet.</p>
            ) : (
              <ul className="space-y-1.5 text-[13px] font-mono text-slate-700">
                {metrics.filesModified.map((f) => (
                  <li key={f} className="px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 truncate">
                    {f}
                  </li>
                ))}
              </ul>
            )}
          </GlassPanel>
        </div>
      </div>
    </div>
  );
};
