import React, { useCallback, useEffect, useState } from 'react';
import {
  Shield,
  Cpu,
  Hammer,
  ShieldAlert,
  Crosshair,
  Zap,
  Play,
  Square,
  CheckCircle2,
  AlertTriangle,
  Clock,
  History,
  Volume2,
  VolumeX,
  Sparkles,
} from 'lucide-react';
import {
  approveAvengersStep,
  cancelAvengersWorkflow,
  getAvengersRoster,
  getAvengersStatus,
  getProjectEventStreamUrl,
  runAvengersWorkflow,
} from '../api/rogers';
import {
  AgentExecutionStatus,
  AvengerId,
  AvengerIdentitySpec,
  AvengersTaskType,
  AvengersWorkflowState,
  Project,
} from '../types';
import {
  AVENGER_ALTERNATE_IDENTITY,
  AVENGERS_CHARACTER_THEMES,
  IDENTITY_MAP,
  IdentityId,
} from '../design/tokens';
import { ConfirmDialog, GlassPanel, ProgressBar, StatusBadge } from './ui/CommandPrimitives';

interface AvengersCommandCenterProps {
  project: Project | null;
  activeIdentity?: IdentityId;
  onSelectIdentity?: (id: IdentityId) => void;
}

const DEFAULT_ROSTER: AvengerIdentitySpec[] = [
  {
    agent_id: 'steve_rogers',
    codename: 'Captain America',
    character_name: 'Steve Rogers',
    functional_role: 'Central AI Commander & Orchestrator',
    department_name: 'ROGERS CENTRAL COMMAND',
    color_identity: ['Red', 'Blue', 'White'],
    accent_hex: '#1D4ED8',
    secondary_hex: '#DC2626',
    legacy_role_key: 'reviewer',
    responsibilities: [],
    required_outputs: [],
  },
  {
    agent_id: 'tony_stark',
    codename: 'Iron Man',
    character_name: 'Tony Stark',
    functional_role: 'Software Architect & Systems Designer',
    department_name: 'STARK SYSTEMS & ARCHITECTURE LAB',
    color_identity: ['Red'],
    accent_hex: '#DC2626',
    secondary_hex: '#F59E0B',
    legacy_role_key: 'architect',
    responsibilities: [],
    required_outputs: [],
  },
  {
    agent_id: 'bruce_banner',
    codename: 'Hulk',
    character_name: 'Bruce Banner',
    functional_role: 'Software Developer & Repair Engineer',
    department_name: 'BANNER CORE ENGINEERING & HULK REPAIR UNIT',
    color_identity: ['Green'],
    accent_hex: '#16A34A',
    secondary_hex: '#15803D',
    legacy_role_key: 'developer',
    responsibilities: [],
    required_outputs: [],
  },
  {
    agent_id: 'natasha_romanoff',
    codename: 'Black Widow',
    character_name: 'Natasha Romanoff',
    functional_role: 'Software Testing, Security & Quality Assurance',
    department_name: 'BLACK WIDOW VERIFICATION & RED SIREN UNIT',
    color_identity: ['Black', 'Orange'],
    accent_hex: '#EA580C',
    secondary_hex: '#18181B',
    legacy_role_key: 'tester',
    responsibilities: [],
    required_outputs: [],
  },
  {
    agent_id: 'clint_barton',
    codename: 'Hawkeye',
    character_name: 'Clint Barton',
    functional_role: 'Accuracy, Precision & Evidence Verification',
    department_name: 'HAWKEYE ACCURACY & PRECISION DIVISION',
    color_identity: ['Purple', 'Black'],
    accent_hex: '#7E22CE',
    secondary_hex: '#18181B',
    legacy_role_key: 'reviewer',
    responsibilities: [],
    required_outputs: [],
  },
  {
    agent_id: 'thor',
    codename: 'Thor',
    character_name: 'Thor',
    functional_role: 'Infrastructure, System Operations & Reliability Engineer',
    department_name: 'ASGARDIAN INFRASTRUCTURE & RELIABILITY DIVISION',
    color_identity: ['Asgardian Gold', 'Royal Blue', 'Silver'],
    accent_hex: '#CA8A04',
    secondary_hex: '#1D4ED8',
    legacy_role_key: 'reviewer',
    responsibilities: [],
    required_outputs: [],
  },
];

const AGENT_ICONS: Record<AvengerId, React.FC<{ className?: string }>> = {
  steve_rogers: Shield,
  tony_stark: Cpu,
  bruce_banner: Hammer,
  natasha_romanoff: ShieldAlert,
  clint_barton: Crosshair,
  thor: Zap,
};

function statusTone(status: AgentExecutionStatus): 'blue' | 'green' | 'red' | 'amber' | 'neutral' {
  switch (status) {
    case 'COMPLETED':
      return 'green';
    case 'RUNNING':
      return 'blue';
    case 'FAILED':
    case 'BLOCKED':
      return 'red';
    case 'REQUIRES_APPROVAL':
      return 'amber';
    default:
      return 'neutral';
  }
}

function playOriginalAssembleChime(): void {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const notes = [392.0, 523.25, 659.25]; // Original G4-C5-E5 tactical triad
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.06, ctx.currentTime + idx * 0.09);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.09 + 0.25);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.09);
      osc.stop(ctx.currentTime + idx * 0.09 + 0.26);
    });
  } catch {
    // ignore audio context restrictions in headless/restricted browsers
  }
}

export const AvengersCommandCenter: React.FC<AvengersCommandCenterProps> = ({
  project,
  activeIdentity = 'steve_rogers',
  onSelectIdentity,
}) => {
  const [roster, setRoster] = useState<AvengerIdentitySpec[]>(DEFAULT_ROSTER);
  const [workflowState, setWorkflowState] = useState<AvengersWorkflowState | null>(null);
  const [taskType, setTaskType] = useState<AvengersTaskType>('full_lifecycle');
  const [isRunning, setIsRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [assembleBanner, setAssembleBanner] = useState<string | null>(null);
  const [soundEnabled, setSoundEnabled] = useState(false);
  const [pendingSwitchId, setPendingSwitchId] = useState<IdentityId | null>(null);
  const [animationsEnabled, setAnimationsEnabled] = useState(() => {
    if (typeof window !== 'undefined' && window.matchMedia) {
      return !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }
    return true;
  });

  const loadState = useCallback(async () => {
    if (!project) {
      setWorkflowState(null);
      return;
    }
    try {
      const state = await getAvengersStatus(project.id);
      setWorkflowState(state);
    } catch {
      // keep existing state on transient errors
    }
  }, [project]);

  useEffect(() => {
    getAvengersRoster()
      .then((res) => {
        if (res.agents?.length === 6) setRoster(res.agents);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  useEffect(() => {
    if (!project || typeof EventSource === 'undefined') return;
    const source = new EventSource(getProjectEventStreamUrl(project.id), { withCredentials: true });
    source.onmessage = () => {
      void loadState();
    };
    return () => source.close();
  }, [project, loadState]);

  const handleRun = async () => {
    if (!project || isRunning) return;
    setIsRunning(true);
    setErrorMsg(null);
    const missionKey = `rogers_assembled_${project.id}_${taskType}`;
    const alreadyAssembled = typeof sessionStorage !== 'undefined' && sessionStorage.getItem(missionKey);
    if (!alreadyAssembled) {
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.setItem(missionKey, '1');
      }
      setAssembleBanner('AVENGERS, ASSEMBLE! — Steve Rogers: Initializing six-agent engineering sequence.');
      if (soundEnabled) {
        playOriginalAssembleChime();
      }
      setTimeout(() => setAssembleBanner(null), 4000);
    }
    try {
      const next = await runAvengersWorkflow(project.id, { task_type: taskType });
      setWorkflowState(next);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to run Avengers workflow.');
    } finally {
      setIsRunning(false);
    }
  };

  const handleCancel = async () => {
    if (!project) return;
    try {
      const next = await cancelAvengersWorkflow(project.id);
      setWorkflowState(next);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to cancel workflow.');
    }
  };

  const handleApproval = async (stepId: string, approved: boolean) => {
    if (!project) return;
    try {
      const next = await approveAvengersStep(project.id, { step_id: stepId, approved });
      setWorkflowState(next);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Approval action failed.');
    }
  };

  const steveSpec = roster.find((a) => a.agent_id === 'steve_rogers') || DEFAULT_ROSTER[0];
  const steveTheme = AVENGERS_CHARACTER_THEMES.steve_rogers;
  const steveRuntime = workflowState?.agents?.steve_rogers;
  const steveAltId = AVENGER_ALTERNATE_IDENTITY.steve_rogers;
  const steveIsActive =
    activeIdentity === 'steve_rogers' || activeIdentity === steveAltId;
  const specialists = roster.filter((a) => a.agent_id !== 'steve_rogers');
  const pendingSpec = pendingSwitchId ? IDENTITY_MAP[pendingSwitchId] : null;

  const progressForStatus = (status: AgentExecutionStatus) => {
    switch (status) {
      case 'COMPLETED':
        return 100;
      case 'RUNNING':
        return 62;
      case 'REQUIRES_APPROVAL':
        return 75;
      case 'FAILED':
      case 'BLOCKED':
        return 35;
      default:
        return 0;
    }
  };

  return (
    <GlassPanel className="p-5 sm:p-6 space-y-5" data-testid="avengers-command-center">
      {/* Central Commander Banner: Steve Rogers */}
      <div
        className={`rounded-2xl p-4 sm:p-5 bg-slate-50/95 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-700 liquid-transition ${steveTheme.borderAccentClass} ${steveTheme.ambientClass}`}
      >
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Shield className={`w-5 h-5 ${steveTheme.iconClass}`} />
              <span className={`text-xs font-mono font-bold uppercase tracking-wider ${steveTheme.eyebrowClass}`}>
                {steveSpec.department_name} // {steveSpec.codename.toUpperCase()}
              </span>
              <StatusBadge tone={statusTone(steveRuntime?.status || 'PENDING')}>
                <span>{steveRuntime?.status || 'PENDING'}</span>
              </StatusBadge>
              {workflowState?.final_verdict && (
                <StatusBadge tone={workflowState.final_verdict === 'APPROVED' ? 'green' : 'red'}>
                  <span>Verdict: {workflowState.final_verdict}</span>
                </StatusBadge>
              )}
            </div>
            <h2 className="text-[22px] font-command font-bold tracking-wide text-slate-900 dark:text-slate-100">
              {steveSpec.character_name} — {steveSpec.functional_role}
            </h2>
            <p className="text-[14px] text-slate-600 dark:text-slate-300">
              {steveRuntime?.last_output?.analysis ||
                'Central coordinator validating deliverables, dependencies, security gates, and final delivery.'}
            </p>
            <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
              Provider: {steveRuntime?.assigned_provider || 'configured'} /{' '}
              {steveRuntime?.assigned_model || 'default'}
              {workflowState?.active_agent && ` • Active Agent: ${workflowState.active_agent}`}
              {project && ` • Mission: ${project.name}`}
            </div>
            {onSelectIdentity && (
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    if (activeIdentity !== 'steve_rogers') setPendingSwitchId('steve_rogers');
                  }}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-semibold border transition-colors ${
                    activeIdentity === 'steve_rogers'
                      ? 'identity-accent-bg border-transparent'
                      : 'bg-white dark:bg-slate-800 border-slate-300 dark:border-slate-600 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700'
                  }`}
                >
                  {activeIdentity === 'steve_rogers' ? 'Active: ' : ''}Captain America
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (activeIdentity !== steveAltId) setPendingSwitchId(steveAltId);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-semibold border transition-colors ${
                    activeIdentity === steveAltId
                      ? 'identity-accent-bg border-transparent'
                      : 'bg-white dark:bg-slate-800 border-slate-300 dark:border-slate-600 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700'
                  }`}
                >
                  {activeIdentity === steveAltId ? 'Active: ' : 'Alt Mode: '}Stealth Command
                </button>
                {steveIsActive && (
                  <span className="text-[11px] font-mono identity-accent-text font-semibold">
                    Global Theme Active
                  </span>
                )}
              </div>
            )}
          </div>

          {project && (
            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <select
                aria-label="Workflow task type"
                value={taskType}
                onChange={(e) => setTaskType(e.target.value as AvengersTaskType)}
                className="px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-sm font-medium"
              >
                <option value="full_lifecycle">Full 6-Agent Lifecycle</option>
                <option value="architecture">Architecture Review</option>
                <option value="feature">Feature Build & Verify</option>
                <option value="security">Security & Red Siren Audit</option>
                <option value="calculation">Calculation & Accuracy</option>
                <option value="documentation">Documentation Change</option>
                <option value="infrastructure">Infrastructure & Reliability</option>
                <option value="repair">Hulk Smash Repair</option>
              </select>
              <button
                type="button"
                aria-label={animationsEnabled ? 'Disable activation animation' : 'Enable activation animation'}
                onClick={() => setAnimationsEnabled((v) => !v)}
                className="p-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
                title={animationsEnabled ? 'Animations On' : 'Animations Off'}
              >
                <Sparkles className="w-4 h-4" />
              </button>
              <button
                type="button"
                aria-label={soundEnabled ? 'Mute activation sound' : 'Enable activation sound'}
                onClick={() => setSoundEnabled((v) => !v)}
                className="p-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
                title={soundEnabled ? 'Sound On' : 'Sound Off'}
              >
                {soundEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
              </button>
              <button
                type="button"
                disabled={isRunning}
                onClick={handleRun}
                className="px-4 py-2 rounded-xl bg-blue-700 hover:bg-blue-800 disabled:opacity-50 text-white text-sm font-semibold flex items-center gap-2 transition-colors"
              >
                <Play className="w-4 h-4" />
                <span>{isRunning ? 'Orchestrating...' : 'Assemble Team'}</span>
              </button>
              {workflowState?.status === 'RUNNING' && (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="px-3 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-sm font-semibold flex items-center gap-1.5"
                >
                  <Square className="w-3.5 h-3.5" />
                  <span>Cancel</span>
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {assembleBanner && (
        <div
          role="status"
          data-testid="avengers-assemble-banner"
          className={`p-3.5 rounded-xl bg-blue-50 dark:bg-blue-950/70 border border-blue-300 dark:border-blue-700 text-blue-900 dark:text-blue-100 text-sm font-bold flex items-center gap-2 ${
            animationsEnabled ? 'transition-all duration-300' : ''
          }`}
        >
          <Shield className="w-4 h-4 text-red-600 dark:text-red-400 shrink-0" />
          <span>{assembleBanner}</span>
        </div>
      )}

      {errorMsg && (
        <div className="p-3 rounded-xl bg-red-50 dark:bg-red-950/60 border border-red-300 dark:border-red-700 text-red-800 dark:text-red-200 text-sm flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Pending Human Approval Gates */}
      {workflowState && workflowState.pending_approvals.length > 0 && (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-300 dark:border-amber-700 space-y-2">
          <div className="text-sm font-bold text-amber-900 dark:text-amber-200">
            Approval Gate Required
          </div>
          {workflowState.pending_approvals.map((item, idx) => (
            <div key={idx} className="flex flex-wrap items-center justify-between gap-2 text-sm text-slate-800 dark:text-slate-200">
              <span>{item.reason || `Approve step ${item.step_id}`}</span>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => handleApproval(String(item.step_id), true)}
                  className="px-3 py-1 rounded-lg bg-emerald-700 text-white text-xs font-semibold"
                >
                  Approve
                </button>
                <button
                  type="button"
                  onClick={() => handleApproval(String(item.step_id), false)}
                  className="px-3 py-1 rounded-lg bg-red-700 text-white text-xs font-semibold"
                >
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Five Specialist Agent Cards (+ Steve above = 6 Avengers) */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {specialists.map((spec) => {
          const Icon = AGENT_ICONS[spec.agent_id];
          const rt = workflowState?.agents?.[spec.agent_id];
          const status = rt?.status || 'PENDING';
          const skippedReason = workflowState?.skipped_agents?.[spec.agent_id];
          const isHulkSmashActive =
            spec.agent_id === 'bruce_banner' &&
            workflowState?.status !== 'COMPLETED' &&
            (workflowState?.steps?.some(
              (s) => s.agent_id === 'bruce_banner' && s.phase === 'hulk_smash_repair' && s.status === 'RUNNING'
            ) ||
              (rt?.status === 'RUNNING' && (rt?.current_task_title || '').toLowerCase().includes('hulk smash')) ||
              (rt?.last_output?.evidence?.mode === 'HULK_SMASH_REPAIR' && workflowState?.status === 'RUNNING'));

          const isRedSirenBlocked =
            spec.agent_id === 'natasha_romanoff' &&
            (status === 'BLOCKED' || Boolean(rt?.last_output?.evidence?.red_siren_triggered));

          const themeToken = isHulkSmashActive
            ? AVENGERS_CHARACTER_THEMES.hulk_smash
            : AVENGERS_CHARACTER_THEMES[spec.agent_id];

          const cardThemeClass = isHulkSmashActive
            ? `bg-red-50/90 dark:bg-red-950/60 border-red-300 dark:border-red-700 ${themeToken.borderAccentClass} ${themeToken.ambientClass}`
            : `bg-white/95 dark:bg-slate-900/90 border-slate-200 dark:border-slate-700 ${themeToken.borderAccentClass} ${themeToken.ambientClass}`;

          return (
            <div
              key={spec.agent_id}
              data-testid={`agent-card-${spec.agent_id}`}
              data-hulk-smash={isHulkSmashActive ? 'active' : 'normal'}
              className={`p-4 rounded-xl border space-y-3 liquid-transition ${cardThemeClass}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Icon className={`w-4 h-4 shrink-0 ${themeToken.iconClass}`} />
                    <span className="text-[16px] font-command font-bold tracking-wide text-slate-900 dark:text-slate-100 truncate">
                      {spec.character_name}
                    </span>
                    <span className="text-xs font-mono text-slate-600 dark:text-slate-300">
                      ({spec.codename})
                    </span>
                    {isHulkSmashActive && (
                      <span className="px-2 py-0.5 rounded bg-red-700 text-white text-xs font-mono font-bold uppercase animate-siren-repair">
                        HULK SMASH MODE
                      </span>
                    )}
                    {isRedSirenBlocked && (
                      <span className="px-2 py-0.5 rounded bg-red-700 text-white text-xs font-mono font-bold uppercase animate-siren-repair">
                        RED SIREN BLOCK
                      </span>
                    )}
                  </div>
                  <div className="text-[14px] font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                    {spec.functional_role}
                  </div>
                  <div className={`text-xs font-mono uppercase tracking-wide break-words ${themeToken.eyebrowClass}`}>
                    {spec.department_name}
                  </div>
                </div>
                <StatusBadge tone={statusTone(status)} pulse={isHulkSmashActive || isRedSirenBlocked}>
                  <span>{status}</span>
                </StatusBadge>
              </div>

              <div className="text-xs font-mono text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/80 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700">
                Provider: {rt?.assigned_provider || 'unconfigured'} / {rt?.assigned_model || 'default'}
              </div>

              <ProgressBar
                value={progressForStatus(status)}
                tone={
                  status === 'COMPLETED'
                    ? 'green'
                    : status === 'FAILED' || status === 'BLOCKED' || isHulkSmashActive
                    ? 'red'
                    : status === 'REQUIRES_APPROVAL'
                    ? 'amber'
                    : 'identity'
                }
              />

              {skippedReason ? (
                <p className="text-xs text-slate-500 dark:text-slate-400 italic">
                  Skipped: {skippedReason}
                </p>
              ) : (
                <div className="space-y-1.5">
                  <div className="text-xs text-slate-700 dark:text-slate-300">
                    <span className="font-semibold">Task:</span>{' '}
                    {rt?.current_task_title || 'Awaiting assignment from Steve Rogers'}
                  </div>
                  {rt?.last_output && (
                    <div className="text-xs text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-800/60 p-2 rounded-lg border border-slate-200 dark:border-slate-700">
                      {rt.last_output.analysis}
                    </div>
                  )}
                </div>
              )}

              {onSelectIdentity && (() => {
                const primaryId = spec.agent_id as IdentityId;
                const altId = AVENGER_ALTERNATE_IDENTITY[spec.agent_id];
                const altSpec = IDENTITY_MAP[altId];
                return (
                  <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-200/80 dark:border-slate-700/80">
                    <button
                      type="button"
                      onClick={() => {
                        if (activeIdentity !== primaryId) setPendingSwitchId(primaryId);
                      }}
                      className={`px-2 py-1 rounded-md text-[11px] font-mono font-semibold border transition-colors ${
                        activeIdentity === primaryId
                          ? 'identity-accent-bg border-transparent'
                          : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700'
                      }`}
                    >
                      {activeIdentity === primaryId ? 'Active: ' : ''}{spec.codename}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        if (activeIdentity !== altId) setPendingSwitchId(altId);
                      }}
                      className={`px-2 py-1 rounded-md text-[11px] font-mono font-semibold border transition-colors ${
                        activeIdentity === altId
                          ? 'identity-accent-bg border-transparent'
                          : 'bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700'
                      }`}
                    >
                      {activeIdentity === altId ? 'Active: ' : 'Alt: '}{altSpec.identityLabel}
                    </button>
                  </div>
                );
              })()}

              {rt?.errors && rt.errors.length > 0 && (
                <div className="text-xs text-red-700 dark:text-red-300 bg-red-50 dark:bg-red-950/50 p-2 rounded-lg border border-red-200 dark:border-red-800">
                  {rt.errors[rt.errors.length - 1]}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Execution History */}
      {workflowState && workflowState.history.length > 0 && (
        <div className="pt-2 border-t border-slate-200 dark:border-slate-700 space-y-2">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-slate-100">
            <History className="w-4 h-4 text-blue-700 dark:text-blue-400" />
            <span>Execution History ({workflowState.history.length})</span>
          </div>
          <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
            {workflowState.history.slice(-8).reverse().map((item, idx) => (
              <div
                key={`${item.agent_identity}-${idx}`}
                className="flex items-center justify-between gap-3 text-xs p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200"
              >
                <div className="flex items-center gap-2 min-w-0">
                  {item.execution_status === 'COMPLETED' ? (
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                  ) : (
                    <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                  )}
                  <span className="font-mono font-semibold shrink-0">{item.agent_identity}</span>
                  <span className="truncate">{item.analysis}</span>
                </div>
                <span className="font-mono text-slate-500 dark:text-slate-400 shrink-0">
                  {item.execution_status}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
      <ConfirmDialog
        open={Boolean(pendingSpec)}
        title={pendingSpec ? `Switch Global Identity to ${pendingSpec.identityLabel}?` : ''}
        description={
          pendingSpec
            ? `Switching to ${pendingSpec.characterName}'s ${
                pendingSpec.modeType === 'alternate' ? 'alternate operational mode' : 'primary identity'
              } updates the global ROGERS color system. It does not create another agent.`
            : ''
        }
        confirmLabel="Switch Identity"
        onConfirm={() => {
          if (pendingSwitchId && onSelectIdentity) {
            onSelectIdentity(pendingSwitchId);
          }
          setPendingSwitchId(null);
        }}
        onCancel={() => setPendingSwitchId(null)}
      />
    </GlassPanel>
  );
};
