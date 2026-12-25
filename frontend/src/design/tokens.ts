import { AvengerId, WorkspaceId } from '../types';

export type IdentityId =
  | 'steve_rogers'
  | 'steve_rogers_stealth'
  | 'tony_stark'
  | 'tony_stark_arc'
  | 'bruce_banner'
  | 'hulk_smash'
  | 'natasha_romanoff'
  | 'natasha_red_room'
  | 'clint_barton'
  | 'clint_ronin'
  | 'thor'
  | 'thor_stormbreaker';

export interface IdentityPaletteSpec {
  id: IdentityId;
  avengerId: AvengerId;
  characterName: string;
  identityLabel: string;
  modeType: 'primary' | 'alternate';
  department: string;
  description: string;
  primaryHex: string;
  secondaryHex: string;
  alternateOf?: IdentityId;
}

export const ROGERS_IDENTITIES: IdentityPaletteSpec[] = [
  {
    id: 'steve_rogers',
    avengerId: 'steve_rogers',
    characterName: 'Steve Rogers',
    identityLabel: 'Captain America',
    modeType: 'primary',
    department: 'Central Command',
    description: 'Balanced strategic command palette in Command Blue, Mission Red, and Shield White.',
    primaryHex: '#1D4ED8',
    secondaryHex: '#DC2626',
  },
  {
    id: 'steve_rogers_stealth',
    avengerId: 'steve_rogers',
    characterName: 'Steve Rogers',
    identityLabel: 'Stealth Command',
    modeType: 'alternate',
    department: 'Central Command',
    description: 'Low-contrast slate and muted crimson operational mode for focused late-night command.',
    primaryHex: '#1E293B',
    secondaryHex: '#B91C1C',
    alternateOf: 'steve_rogers',
  },
  {
    id: 'tony_stark',
    avengerId: 'tony_stark',
    characterName: 'Tony Stark',
    identityLabel: 'Iron Man',
    modeType: 'primary',
    department: 'Design & Architecture',
    description: 'Precision crimson and amber palette for systems engineering and architecture blueprints.',
    primaryHex: '#B91C1C',
    secondaryHex: '#D97706',
  },
  {
    id: 'tony_stark_arc',
    avengerId: 'tony_stark',
    characterName: 'Tony Stark',
    identityLabel: 'Arc Systems',
    modeType: 'alternate',
    department: 'Design & Architecture',
    description: 'Clean technical cyan and gold operational mode for high-density architecture review.',
    primaryHex: '#0369A1',
    secondaryHex: '#D97706',
    alternateOf: 'tony_stark',
  },
  {
    id: 'bruce_banner',
    avengerId: 'bruce_banner',
    characterName: 'Bruce Banner',
    identityLabel: 'Core Engineering',
    modeType: 'primary',
    department: 'Development',
    description: 'Calm analytical emerald palette for focused software engineering and code synthesis.',
    primaryHex: '#15803D',
    secondaryHex: '#0F766E',
  },
  {
    id: 'hulk_smash',
    avengerId: 'bruce_banner',
    characterName: 'Bruce Banner',
    identityLabel: 'Hulk Smash Mode',
    modeType: 'alternate',
    department: 'Bug & Security Repair',
    description: 'High-priority repair operational mode signaling active diagnosis and remediation.',
    primaryHex: '#B91C1C',
    secondaryHex: '#15803D',
    alternateOf: 'bruce_banner',
  },
  {
    id: 'natasha_romanoff',
    avengerId: 'natasha_romanoff',
    characterName: 'Natasha Romanoff',
    identityLabel: 'Black Widow',
    modeType: 'primary',
    department: 'Testing & Security',
    description: 'Tactical amber-orange and charcoal palette for security verification and QA audits.',
    primaryHex: '#C2410C',
    secondaryHex: '#18181B',
  },
  {
    id: 'natasha_red_room',
    avengerId: 'natasha_romanoff',
    characterName: 'Natasha Romanoff',
    identityLabel: 'Red Room Ops',
    modeType: 'alternate',
    department: 'Testing & Security',
    description: 'Deep rose-crimson operational mode for Red Siren threat hunting and penetration reviews.',
    primaryHex: '#9F1239',
    secondaryHex: '#27272A',
    alternateOf: 'natasha_romanoff',
  },
  {
    id: 'clint_barton',
    avengerId: 'clint_barton',
    characterName: 'Clint Barton',
    identityLabel: 'Hawkeye',
    modeType: 'primary',
    department: 'Accuracy & Evidence',
    description: 'Measured royal purple and slate palette for precision evidence and citation verification.',
    primaryHex: '#7E22CE',
    secondaryHex: '#1E293B',
  },
  {
    id: 'clint_ronin',
    avengerId: 'clint_barton',
    characterName: 'Clint Barton',
    identityLabel: 'Ronin Precision',
    modeType: 'alternate',
    department: 'Accuracy & Evidence',
    description: 'High-contrast violet and gold operational mode for zero-tolerance regression audits.',
    primaryHex: '#5B21B6',
    secondaryHex: '#CA8A04',
    alternateOf: 'clint_barton',
  },
  {
    id: 'thor',
    avengerId: 'thor',
    characterName: 'Thor',
    identityLabel: 'God of Thunder',
    modeType: 'primary',
    department: 'DevOps & Infrastructure',
    description: 'Asgardian gold and royal blue palette for infrastructure health and release readiness.',
    primaryHex: '#A16207',
    secondaryHex: '#1D4ED8',
  },
  {
    id: 'thor_stormbreaker',
    avengerId: 'thor',
    characterName: 'Thor',
    identityLabel: 'Stormbreaker',
    modeType: 'alternate',
    department: 'DevOps & Infrastructure',
    description: 'Teal-storm and blue operational mode for deployment execution and reliability recovery.',
    primaryHex: '#0F766E',
    secondaryHex: '#1D4ED8',
    alternateOf: 'thor',
  },
];

export const IDENTITY_MAP: Record<IdentityId, IdentityPaletteSpec> = ROGERS_IDENTITIES.reduce(
  (acc, item) => {
    acc[item.id] = item;
    return acc;
  },
  {} as Record<IdentityId, IdentityPaletteSpec>
);

export const AVENGER_ALTERNATE_IDENTITY: Record<AvengerId, IdentityId> = {
  steve_rogers: 'steve_rogers_stealth',
  tony_stark: 'tony_stark_arc',
  bruce_banner: 'hulk_smash',
  natasha_romanoff: 'natasha_red_room',
  clint_barton: 'clint_ronin',
  thor: 'thor_stormbreaker',
};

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
  ai_verification: {
    id: 'ai_verification',
    label: 'AI Verification',
    shortLabel: 'Verification',
    subtitle: 'Provider credential diagnostics, model response checks & core role readiness',
    surfaceClass: 'glass-panel',
    pageBgClass: 'from-slate-50 via-blue-50/35 to-slate-100',
    darkPageBgClass: 'from-slate-950 via-slate-900 to-blue-950/40',
    accentBadgeClass: 'bg-blue-700 text-white',
    accentTextClass: 'text-blue-800 dark:text-blue-300',
    borderClass: 'border-blue-200 dark:border-blue-800/50',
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

export interface CharacterThemeToken {
  id: 'steve_rogers' | 'tony_stark' | 'bruce_banner' | 'hulk_smash' | 'natasha_romanoff' | 'clint_barton' | 'thor';
  name: string;
  codename: string;
  ambientClass: string;
  borderAccentClass: string;
  eyebrowClass: string;
  badgeClass: string;
  iconClass: string;
}

export const AVENGERS_CHARACTER_THEMES: Record<CharacterThemeToken['id'], CharacterThemeToken> = {
  steve_rogers: {
    id: 'steve_rogers',
    name: 'Steve Rogers',
    codename: 'Captain America',
    ambientClass: 'avenger-ambient-steve',
    borderAccentClass: 'border-l-4 border-l-blue-700 dark:border-l-blue-500',
    eyebrowClass: 'text-blue-800 dark:text-blue-300',
    badgeClass: 'bg-blue-50 text-blue-900 border-blue-200 dark:bg-blue-950/70 dark:text-blue-200 dark:border-blue-800',
    iconClass: 'text-blue-700 dark:text-blue-400',
  },
  tony_stark: {
    id: 'tony_stark',
    name: 'Tony Stark',
    codename: 'Iron Man',
    ambientClass: 'avenger-ambient-tony',
    borderAccentClass: 'border-l-4 border-l-red-600 dark:border-l-red-500',
    eyebrowClass: 'text-red-800 dark:text-red-300',
    badgeClass: 'bg-red-50 text-red-900 border-red-200 dark:bg-red-950/60 dark:text-red-200 dark:border-red-800',
    iconClass: 'text-red-700 dark:text-red-400',
  },
  bruce_banner: {
    id: 'bruce_banner',
    name: 'Bruce Banner',
    codename: 'Hulk',
    ambientClass: 'avenger-ambient-bruce',
    borderAccentClass: 'border-l-4 border-l-emerald-700 dark:border-l-emerald-500',
    eyebrowClass: 'text-emerald-800 dark:text-emerald-300',
    badgeClass: 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800',
    iconClass: 'text-emerald-700 dark:text-emerald-400',
  },
  hulk_smash: {
    id: 'hulk_smash',
    name: 'Bruce Banner',
    codename: 'Hulk Smash Mode',
    ambientClass: 'avenger-ambient-hulk-smash',
    borderAccentClass: 'border-l-4 border-l-red-700 dark:border-l-red-500',
    eyebrowClass: 'text-red-800 dark:text-red-300',
    badgeClass: 'bg-red-100 text-red-900 border-red-300 dark:bg-red-950/80 dark:text-red-200 dark:border-red-700',
    iconClass: 'text-red-700 dark:text-red-400',
  },
  natasha_romanoff: {
    id: 'natasha_romanoff',
    name: 'Natasha Romanoff',
    codename: 'Black Widow',
    ambientClass: 'avenger-ambient-natasha',
    borderAccentClass: 'border-l-4 border-l-orange-600 dark:border-l-orange-500',
    eyebrowClass: 'text-orange-800 dark:text-orange-300',
    badgeClass: 'bg-orange-50 text-orange-900 border-orange-200 dark:bg-orange-950/60 dark:text-orange-200 dark:border-orange-800',
    iconClass: 'text-orange-700 dark:text-orange-400',
  },
  clint_barton: {
    id: 'clint_barton',
    name: 'Clint Barton',
    codename: 'Hawkeye',
    ambientClass: 'avenger-ambient-clint',
    borderAccentClass: 'border-l-4 border-l-purple-700 dark:border-l-purple-500',
    eyebrowClass: 'text-purple-800 dark:text-purple-300',
    badgeClass: 'bg-purple-50 text-purple-900 border-purple-200 dark:bg-purple-950/60 dark:text-purple-200 dark:border-purple-800',
    iconClass: 'text-purple-700 dark:text-purple-400',
  },
  thor: {
    id: 'thor',
    name: 'Thor',
    codename: 'Thor',
    ambientClass: 'avenger-ambient-thor',
    borderAccentClass: 'border-l-4 border-l-amber-600 dark:border-l-amber-400',
    eyebrowClass: 'text-amber-800 dark:text-amber-300',
    badgeClass: 'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800',
    iconClass: 'text-amber-700 dark:text-amber-400',
  },
};
