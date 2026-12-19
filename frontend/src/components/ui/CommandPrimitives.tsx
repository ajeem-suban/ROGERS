import React from 'react';

interface GlassPanelProps {
  children: React.ReactNode;
  variant?: 'default' | 'design' | 'dev' | 'testing' | 'hulk';
  className?: string;
}

const VARIANT_CLASSES: Record<NonNullable<GlassPanelProps['variant']>, string> = {
  default: 'glass-panel',
  design: 'glass-panel-design',
  dev: 'glass-panel-dev',
  testing: 'glass-panel-testing',
  hulk: 'glass-panel-hulk',
};

export const GlassPanel: React.FC<GlassPanelProps> = ({
  children,
  variant = 'default',
  className = '',
}) => {
  return (
    <section
      className={`${VARIANT_CLASSES[variant]} rounded-2xl liquid-transition ${className}`}
    >
      {children}
    </section>
  );
};

interface StatusBadgeProps {
  tone: 'blue' | 'red' | 'green' | 'neutral' | 'amber';
  children: React.ReactNode;
  pulse?: boolean;
}

const TONE_CLASSES: Record<StatusBadgeProps['tone'], string> = {
  blue: 'bg-blue-50 text-blue-800 border-blue-200 dark:bg-blue-950/60 dark:text-blue-200 dark:border-blue-800/60',
  red: 'bg-red-50 text-red-800 border-red-200 dark:bg-red-950/60 dark:text-red-200 dark:border-red-800/60',
  green: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800/60',
  neutral: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  amber: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800/60',
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  tone,
  children,
  pulse = false,
}) => {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-sm font-medium ${TONE_CLASSES[tone]} ${
        pulse ? 'animate-siren-repair' : ''
      }`}
    >
      {children}
    </span>
  );
};

interface WorkspaceHeaderProps {
  eyebrow: string;
  title: string;
  description: string;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  accentColor?: 'blue' | 'slate' | 'red' | 'green';
}

const EYEBROW_COLORS = {
  blue: 'text-blue-700 dark:text-blue-400',
  slate: 'text-slate-600 dark:text-slate-400',
  red: 'text-red-700 dark:text-red-400',
  green: 'text-emerald-700 dark:text-emerald-400',
};

export const WorkspaceHeader: React.FC<WorkspaceHeaderProps> = ({
  eyebrow,
  title,
  description,
  badge,
  actions,
  accentColor = 'blue',
}) => {
  return (
    <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pb-5 border-b border-slate-200/80 dark:border-slate-700/70">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className={`text-sm font-mono font-semibold tracking-wider ${EYEBROW_COLORS[accentColor]}`}>
            {eyebrow}
          </span>
          {badge}
        </div>
        <h1 className="text-[28px] sm:text-[32px] font-bold tracking-tight text-slate-900 dark:text-slate-100 leading-tight">
          {title}
        </h1>
        <p className="text-[15px] sm:text-base text-slate-600 dark:text-slate-300 max-w-3xl">
          {description}
        </p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
};
