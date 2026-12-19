import { WorkspaceId } from '../types';

export interface WorkspaceTheme {
  id: WorkspaceId;
  label: string;
  shortLabel: string;
  subtitle: string;
  surfaceClass: string;
  pageBgClass: string;
  darkPageBgClass: string;
  accentBadgeClass: string;
  accentTextClass: string;
  borderClass: string;
}

export const WORKSPACE_THEMES: Record<WorkspaceId, WorkspaceTheme> = {
  command: {
    id: 'command',
    label: 'Command Center',
    shortLabel: 'Command',
    subtitle: 'Strategic engineering overview & mission dispatch',
    surfaceClass: 'glass-panel',
    pageBgClass: 'from-slate-50 via-blue-50/40 to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-slate-950',
    accentBadgeClass: 'bg-blue-700 text-white',
    accentTextClass: 'text-blue-800 dark:text-blue-300',
    borderClass: 'border-slate-200 dark:border-slate-700',
  },
  design: {
    id: 'design',
    label: 'Design & Architecture',
    shortLabel: 'Design',
    subtitle: 'Requirements, research, system design & technical specifications',
    surfaceClass: 'glass-panel-design',
    pageBgClass: 'from-stone-50 via-white to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-zinc-950',
    accentBadgeClass: 'bg-slate-800 text-white',
    accentTextClass: 'text-slate-800 dark:text-slate-200',
    borderClass: 'border-stone-200 dark:border-slate-700',
  },
  development: {
    id: 'development',
    label: 'Development',
    shortLabel: 'Development',
    subtitle: 'Implementation, source generation, code review & scaffolding',
    surfaceClass: 'glass-panel-dev',
    pageBgClass: 'from-blue-50/80 via-sky-50/40 to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-blue-950/60',
    accentBadgeClass: 'bg-blue-700 text-white',
    accentTextClass: 'text-blue-800 dark:text-blue-300',
    borderClass: 'border-blue-200 dark:border-blue-800/50',
  },
  testing: {
    id: 'testing',
    label: 'Testing & QA',
    shortLabel: 'Testing',
    subtitle: 'Unit, integration, security validation & Red Siren alerts',
    surfaceClass: 'glass-panel-testing',
    pageBgClass: 'from-rose-50/75 via-white to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-rose-950/40',
    accentBadgeClass: 'bg-red-700 text-white',
    accentTextClass: 'text-red-800 dark:text-red-300',
    borderClass: 'border-red-200 dark:border-red-800/50',
  },
  hulk: {
    id: 'hulk',
    label: 'HULK SMASH MODE',
    shortLabel: 'Hulk Smash',
    subtitle: 'Dedicated developer bug-fixing & vulnerability repair workstation',
    surfaceClass: 'glass-panel-hulk',
    pageBgClass: 'from-emerald-50/80 via-green-50/35 to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-emerald-950/45',
    accentBadgeClass: 'bg-emerald-700 text-white',
    accentTextClass: 'text-emerald-800 dark:text-emerald-300',
    borderClass: 'border-emerald-200 dark:border-emerald-800/50',
  },
  live_progress: {
    id: 'live_progress',
    label: 'Live Mission Progress',
    shortLabel: 'Live Progress',
    subtitle: 'Real-time SSE telemetry, operation timeline & active AI agents',
    surfaceClass: 'glass-panel',
    pageBgClass: 'from-white via-slate-50 to-blue-50/50',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-slate-950',
    accentBadgeClass: 'bg-blue-800 text-white',
    accentTextClass: 'text-blue-900 dark:text-blue-300',
    borderClass: 'border-slate-200 dark:border-slate-700',
  },
  ai_team: {
    id: 'ai_team',
    label: 'AI Team & Divisions',
    shortLabel: 'AI Team',
    subtitle: 'Multi-model role assignments, operating mode & department proposals',
    surfaceClass: 'glass-panel',
    pageBgClass: 'from-slate-50 via-white to-blue-50/40',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-slate-950',
    accentBadgeClass: 'bg-blue-700 text-white',
    accentTextClass: 'text-blue-800 dark:text-blue-300',
    borderClass: 'border-slate-200 dark:border-slate-700',
  },
  archive: {
    id: 'archive',
    label: 'Mission Archive',
    shortLabel: 'Archive',
    subtitle: 'Saved engineering projects, blueprints & mission history',
    surfaceClass: 'glass-panel',
    pageBgClass: 'from-slate-50 via-white to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-slate-950',
    accentBadgeClass: 'bg-slate-800 text-white',
    accentTextClass: 'text-slate-800 dark:text-slate-200',
    borderClass: 'border-slate-200 dark:border-slate-700',
  },
  settings: {
    id: 'settings',
    label: 'Settings',
    shortLabel: 'Settings',
    subtitle: 'Preferences, appearance, AI providers, API Key Vault & security',
    surfaceClass: 'glass-panel',
    pageBgClass: 'from-slate-50 via-white to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-slate-950',
    accentBadgeClass: 'bg-slate-800 text-white',
    accentTextClass: 'text-slate-800 dark:text-slate-200',
    borderClass: 'border-slate-200 dark:border-slate-700',
  },
};

export interface MissionLifecycleStage {
  key: string;
  label: string;
  commandCode: string;
  backendStageKey?: string;
}

export const MISSION_LIFECYCLE: MissionLifecycleStage[] = [
  { key: 'research', label: 'Research', commandCode: 'RECON', backendStageKey: 'research' },
  { key: 'requirements', label: 'Requirements', commandCode: 'INTEL', backendStageKey: 'requirements' },
  { key: 'design', label: 'Design', commandCode: 'DESIGN', backendStageKey: 'architecture' },
  { key: 'architecture', label: 'Architecture', commandCode: 'ARCH', backendStageKey: 'tech_stack' },
  { key: 'development', label: 'Development', commandCode: 'BUILD', backendStageKey: 'development' },
  { key: 'testing', label: 'Testing', commandCode: 'VERIFY' },
  { key: 'diagnosis', label: 'Diagnosis', commandCode: 'DIAG' },
  { key: 'repair', label: 'Repair', commandCode: 'SMASH' },
  { key: 'final_validation', label: 'Final Validation', commandCode: 'ENDGAME' },
];

export const AVENGERS_DIALOGUES = {
  missionStart: 'Avengers, assemble!',
  retryPersistence: 'I can do this all day.',
  securityPrivacy: "We don't trade lives.",
  criticalExecution: 'Whatever it takes.',
  finalStageRunning: "WE'RE IN THE ENDGAME NOW.",
  hulkRepair: 'HULK SMASH!',
  finalSuccess: 'I am Iron Man.',
} as const;

export const DASHBOARD_EASTER_EGGS: readonly string[] = [
  'Steve Rogers: "I can do this all day."',
  'Steve Rogers: "On your left — pipeline telemetry is nominal."',
  'Tony Stark: "Sometimes you gotta run before you can walk."',
  'Bruce Banner: "Keep the tests green and nobody needs a Smash."',
  'Natasha Romanoff: "Security perimeter verified. Zero exposed secrets."',
  'Nick Fury: "Every mission needs a clear chain of command."',
  'Steve Rogers: "Whatever it takes — ship clean, verified code."',
];

export interface DepartmentProposal {
  roleKey: 'architect' | 'developer' | 'tester';
  functionalTitle: string;
  options: {
    id: string;
    divisionName: string;
    inspiration: string;
    rationale: string;
  }[];
}

export const DEPARTMENT_NAMING_PROPOSALS: DepartmentProposal[] = [
  {
    roleKey: 'architect',
    functionalTitle: 'Designer & Architect',
    options: [
      {
        id: 'stark_design',
        divisionName: 'Stark Systems & Architecture Lab',
        inspiration: 'Tony Stark (Iron Man)',
        rationale: 'Precision systems engineering, rapid prototyping, and modular blueprint design.',
      },
      {
        id: 'wakanda_design',
        divisionName: 'Shuri Design & Systems Division',
        inspiration: 'Shuri (Wakanda Design Group)',
        rationale: 'Clean, forward-looking architecture and resilient technology selection.',
      },
    ],
  },
  {
    roleKey: 'developer',
    functionalTitle: 'Developer',
    options: [
      {
        id: 'banner_dev',
        divisionName: 'Banner Core Engineering & Hulk Repair Unit',
        inspiration: 'Bruce Banner / Hulk',
        rationale: 'Deep analytical implementation paired with unstoppable bug-fixing in Hulk Smash Mode.',
      },
      {
        id: 'stark_dev',
        divisionName: 'Avengers Forge Engineering Corps',
        inspiration: 'Stark & Banner Engineering',
        rationale: 'Collaborative, high-discipline software construction and code synthesis.',
      },
    ],
  },
  {
    roleKey: 'tester',
    functionalTitle: 'Tester & Quality Assurance',
    options: [
      {
        id: 'romanoff_qa',
        divisionName: 'Black Widow Verification & Red Siren Unit',
        inspiration: 'Natasha Romanoff',
        rationale: 'Relentless threat detection, security auditing, and zero-blindspot validation.',
      },
      {
        id: 'shield_qa',
        divisionName: 'Strategic Defense & Quality Directorate',
        inspiration: 'Nick Fury / S.H.I.E.L.D.',
        rationale: 'Strict operational readiness checks before any mission clears final validation.',
      },
    ],
  },
];

export interface RogersAppPreferences {
  defaultWorkspace: WorkspaceId;
  fontSize: 'standard' | 'comfortable' | 'large';
  density: 'comfortable' | 'compact';
  reducedMotion: boolean;
  easterEggsEnabled: boolean;
  sirenSoundEnabled: boolean;
  selectedDepartmentNames: Record<'architect' | 'developer' | 'tester', string>;
}

export const DEFAULT_APP_PREFERENCES: RogersAppPreferences = {
  defaultWorkspace: 'command',
  fontSize: 'comfortable',
  density: 'comfortable',
  reducedMotion: false,
  easterEggsEnabled: true,
  sirenSoundEnabled: false,
  selectedDepartmentNames: {
    architect: 'Stark Systems & Architecture Lab',
    developer: 'Banner Core Engineering & Hulk Repair Unit',
    tester: 'Black Widow Verification & Red Siren Unit',
  },
};
