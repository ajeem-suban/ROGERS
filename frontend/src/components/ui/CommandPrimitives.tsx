import React, { useEffect, useRef } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import { cn } from '../../lib/cn';

/* ─── Surface Panel ──────────────────────────────────────────────────────── */

interface GlassPanelProps {
  children: React.ReactNode;
  variant?: 'default' | 'design' | 'dev' | 'testing' | 'hulk';
  className?: string;
  'data-testid'?: string;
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
  'data-testid': dataTestId,
}) => {
  return (
    <section
      data-testid={dataTestId}
      className={cn(VARIANT_CLASSES[variant], 'rounded-2xl liquid-transition', className)}
    >
      {children}
    </section>
  );
};

/* ─── Buttons ────────────────────────────────────────────────────────────── */

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'destructive' | 'identity';
  size?: 'sm' | 'md' | 'lg';
}

const BUTTON_VARIANTS: Record<NonNullable<ButtonProps['variant']>, string> = {
  primary: 'identity-accent-bg shadow-sm border border-transparent',
  identity: 'identity-accent-bg shadow-sm border border-transparent',
  secondary:
    'bg-white dark:bg-slate-800 hover:bg-slate-50 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 border border-slate-300 dark:border-slate-600',
  ghost:
    'bg-transparent hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 border border-transparent',
  destructive:
    'bg-red-700 hover:bg-red-800 text-white border border-transparent shadow-sm',
};

const BUTTON_SIZES: Record<NonNullable<ButtonProps['size']>, string> = {
  sm: 'px-3 py-1.5 text-xs rounded-lg gap-1.5',
  md: 'px-4 py-2 text-sm rounded-xl gap-2',
  lg: 'px-5 py-2.5 text-[15px] rounded-xl gap-2',
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = 'primary', size = 'md', className = '', type = 'button', ...props }, ref) => {
    return (
      <button
        ref={ref}
        type={type}
        className={cn(
          'inline-flex items-center justify-center font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap',
          BUTTON_VARIANTS[variant],
          BUTTON_SIZES[size],
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = 'Button';

/* ─── Status Badge ───────────────────────────────────────────────────────── */

interface StatusBadgeProps {
  tone: 'blue' | 'red' | 'green' | 'neutral' | 'amber' | 'identity';
  children: React.ReactNode;
  pulse?: boolean;
  className?: string;
}

const TONE_CLASSES: Record<StatusBadgeProps['tone'], string> = {
  blue: 'bg-blue-50 text-blue-800 border-blue-200 dark:bg-blue-950/60 dark:text-blue-200 dark:border-blue-800/60',
  red: 'bg-red-50 text-red-800 border-red-200 dark:bg-red-950/60 dark:text-red-200 dark:border-red-800/60',
  green: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-200 dark:border-emerald-800/60',
  neutral: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  amber: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800/60',
  identity: 'identity-accent-soft border',
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  tone,
  children,
  pulse = false,
  className = '',
}) => {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs sm:text-[13px] font-medium',
        TONE_CLASSES[tone],
        pulse && 'animate-siren-repair',
        className
      )}
    >
      {children}
    </span>
  );
};

/* ─── Workspace Header ───────────────────────────────────────────────────── */

interface WorkspaceHeaderProps {
  eyebrow: string;
  title: string;
  description: string;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  accentColor?: 'blue' | 'slate' | 'red' | 'green' | 'identity';
}

const EYEBROW_COLORS = {
  blue: 'text-blue-700 dark:text-blue-400',
  slate: 'text-slate-600 dark:text-slate-400',
  red: 'text-red-700 dark:text-red-400',
  green: 'text-emerald-700 dark:text-emerald-400',
  identity: 'identity-accent-text',
};

export const WorkspaceHeader: React.FC<WorkspaceHeaderProps> = ({
  eyebrow,
  title,
  description,
  badge,
  actions,
  accentColor = 'identity',
}) => {
  return (
    <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pb-5 border-b border-slate-200/80 dark:border-slate-700/70">
      <div className="space-y-1 min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className={cn('text-xs sm:text-sm font-mono font-semibold tracking-wider uppercase', EYEBROW_COLORS[accentColor])}>
            {eyebrow}
          </span>
          {badge}
        </div>
        <h1 className="text-[28px] sm:text-[34px] font-command font-bold tracking-wide text-slate-900 dark:text-slate-100 leading-tight">
          {title}
        </h1>
        <p className="text-[14px] sm:text-[15px] text-slate-600 dark:text-slate-300 max-w-3xl">
          {description}
        </p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  );
};

/* ─── Metric Card ────────────────────────────────────────────────────────── */

interface MetricCardProps {
  label: string;
  value: string | number;
  helper?: string;
  icon?: React.ReactNode;
  tone?: 'neutral' | 'identity' | 'green' | 'red' | 'amber';
  className?: string;
}

export const MetricCard: React.FC<MetricCardProps> = ({
  label,
  value,
  helper,
  icon,
  tone = 'neutral',
  className = '',
}) => {
  const valueTone = {
    neutral: 'text-slate-900 dark:text-slate-100',
    identity: 'identity-accent-text',
    green: 'text-emerald-700 dark:text-emerald-400',
    red: 'text-red-700 dark:text-red-400',
    amber: 'text-amber-700 dark:text-amber-400',
  }[tone];

  return (
    <GlassPanel className={cn('p-4 sm:p-5 flex flex-col gap-1.5', className)}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-mono font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          {label}
        </span>
        {icon && <span className="text-slate-400 dark:text-slate-500">{icon}</span>}
      </div>
      <div className={cn('text-2xl font-command font-bold tracking-wide leading-none', valueTone)}>
        {value}
      </div>
      {helper && (
        <div className="text-xs text-slate-600 dark:text-slate-400 truncate">{helper}</div>
      )}
    </GlassPanel>
  );
};

/* ─── Progress Bar ───────────────────────────────────────────────────────── */

interface ProgressBarProps {
  value: number;
  label?: string;
  tone?: 'identity' | 'green' | 'red' | 'amber';
  className?: string;
}

export const ProgressBar: React.FC<ProgressBarProps> = ({
  value,
  label,
  tone = 'identity',
  className = '',
}) => {
  const clamped = Math.max(0, Math.min(100, Math.round(value)));
  const fillClass = {
    identity: 'identity-accent-bg',
    green: 'bg-emerald-600 dark:bg-emerald-500',
    red: 'bg-red-600 dark:bg-red-500',
    amber: 'bg-amber-600 dark:bg-amber-500',
  }[tone];

  return (
    <div className={cn('space-y-1', className)}>
      {label && (
        <div className="flex items-center justify-between text-xs font-mono text-slate-600 dark:text-slate-400">
          <span>{label}</span>
          <span>{clamped}%</span>
        </div>
      )}
      <div
        role="progressbar"
        aria-valuenow={clamped}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label || 'Progress'}
        className="w-full h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden"
      >
        <div
          className={cn('h-full rounded-full liquid-transition', fillClass)}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
};

/* ─── Empty / Loading / Error States ────────────────────────────────────── */

export const EmptyState: React.FC<{
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="py-10 px-6 text-center space-y-3 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-900/40">
    {icon && <div className="flex justify-center text-slate-400 dark:text-slate-500">{icon}</div>}
    <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100">{title}</h3>
    <p className="text-sm text-slate-600 dark:text-slate-400 max-w-md mx-auto">{description}</p>
    {action && <div className="pt-1 flex justify-center">{action}</div>}
  </div>
);

export const LoadingSkeleton: React.FC<{ lines?: number; className?: string }> = ({
  lines = 3,
  className = '',
}) => (
  <div className={cn('space-y-2.5 animate-pulse', className)} aria-busy="true" aria-label="Loading">
    {Array.from({ length: lines }).map((_, i) => (
      <div
        key={i}
        className={cn(
          'h-4 rounded-lg bg-slate-200 dark:bg-slate-800',
          i === lines - 1 ? 'w-2/3' : 'w-full'
        )}
      />
    ))}
  </div>
);

export const ErrorState: React.FC<{
  title?: string;
  message: string;
  onRetry?: () => void;
}> = ({ title = 'Operational Error', message, onRetry }) => (
  <div
    role="alert"
    className="p-4 rounded-xl border border-red-300 dark:border-red-800 bg-red-50/90 dark:bg-red-950/60 text-red-900 dark:text-red-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
  >
    <div className="flex items-start gap-2.5">
      <AlertTriangle className="w-5 h-5 text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
      <div>
        <div className="text-sm font-bold">{title}</div>
        <div className="text-sm opacity-90">{message}</div>
      </div>
    </div>
    {onRetry && (
      <Button variant="destructive" size="sm" onClick={onRetry}>
        Retry
      </Button>
    )}
  </div>
);

/* ─── Accessible Confirm Dialog ──────────────────────────────────────────── */

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  children?: React.ReactNode;
  onConfirm: () => void;
  onCancel: () => void;
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  destructive = false,
  children,
  onConfirm,
  onCancel,
}) => {
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    cancelRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCancel();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onCancel]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-sm"
      role="presentation"
      onClick={onCancel}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="rogers-confirm-title"
        aria-describedby="rogers-confirm-desc"
        className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-2xl p-6 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <h2
              id="rogers-confirm-title"
              className="text-xl font-command font-bold tracking-wide text-slate-900 dark:text-slate-100"
            >
              {title}
            </h2>
            <p
              id="rogers-confirm-desc"
              className="text-sm text-slate-600 dark:text-slate-300"
            >
              {description}
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close dialog"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {children}

        <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-200 dark:border-slate-800">
          <Button ref={cancelRef} variant="secondary" size="sm" onClick={onCancel}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? 'destructive' : 'primary'}
            size="sm"
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
};

/* ─── Responsive Data Table ──────────────────────────────────────────────── */

export interface DataTableColumn<T> {
  key: string;
  header: string;
  className?: string;
  render: (row: T) => React.ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  emptyMessage = 'No records available.',
}: {
  columns: DataTableColumn<T>[];
  rows: T[];
  rowKey: (row: T, idx: number) => string;
  emptyMessage?: string;
}) {
  if (rows.length === 0) {
    return (
      <div className="p-6 text-center text-sm text-slate-500 dark:text-slate-400 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-900/40">
        {emptyMessage}
      </div>
    );
  }
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-700">
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-700">
            {columns.map((col) => (
              <th
                key={col.key}
                className={cn(
                  'px-4 py-2.5 text-[11px] font-mono font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300',
                  col.className
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-800 bg-white/80 dark:bg-slate-900/60">
          {rows.map((row, idx) => (
            <tr
              key={rowKey(row, idx)}
              className="hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors"
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn('px-4 py-3 text-sm text-slate-800 dark:text-slate-200', col.className)}
                >
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
