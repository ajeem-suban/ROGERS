import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ROGERS_IDENTITIES, AVENGER_ALTERNATE_IDENTITY } from '../../design/tokens';
import { Header } from '../Header';
import { CommandNavigation } from '../CommandNavigation';
import { IdentitySwitcherDialog } from '../IdentitySwitcherDialog';
import {
  DataTable,
  EmptyState,
  ErrorState,
  MetricCard,
  ProgressBar,
} from '../ui/CommandPrimitives';

describe('ROGERS 2.0 Design System, 12 Identities & Application Shell', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('defines exactly 12 identities (6 primary + 6 alternate operational modes)', () => {
    expect(ROGERS_IDENTITIES).toHaveLength(12);
    const primaries = ROGERS_IDENTITIES.filter((i) => i.modeType === 'primary');
    const alternates = ROGERS_IDENTITIES.filter((i) => i.modeType === 'alternate');
    expect(primaries).toHaveLength(6);
    expect(alternates).toHaveLength(6);
    expect(Object.keys(AVENGER_ALTERNATE_IDENTITY)).toHaveLength(6);
  });

  it('supports collapsible left navigation rail', () => {
    const onToggleCollapse = vi.fn();
    render(
      <CommandNavigation
        activeWorkspace="command"
        onSelectWorkspace={vi.fn()}
        issues={[]}
        hasActiveProject={false}
        collapsed={false}
        onToggleCollapse={onToggleCollapse}
      />
    );

    const toggle = screen.getByRole('button', { name: /Collapse sidebar navigation/i });
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(toggle);
    expect(onToggleCollapse).toHaveBeenCalledTimes(1);
  });

  it('renders actionable Notification Center and Active Identity pill in Header', () => {
    const onNavigate = vi.fn();
    const onOpenSwitcher = vi.fn();
    render(
      <Header
        activeIdentity="tony_stark_arc"
        onOpenIdentitySwitcher={onOpenSwitcher}
        onNavigateWorkspace={onNavigate}
        activeIssuesCount={1}
        issues={[
          {
            id: 'iss-1',
            project_id: 'p1',
            title: 'SQL Injection Risk',
            description: 'Unsanitized query',
            severity: 'CRITICAL',
            affected_component: 'api/db.py',
            assigned_developer: 'Bruce Banner',
            detection_source: 'security',
            detected_at: '2026-12-24T00:00:00Z',
            status: 'DETECTED',
            validation_passed: false,
          },
        ]}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: /Active identity: Tony Stark/i }));
    expect(onOpenSwitcher).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole('button', { name: /Notifications/i }));
    const alertBtn = screen.getByText(/SQL Injection Risk/i);
    expect(alertBtn).toBeInTheDocument();
    fireEvent.click(alertBtn);
    expect(onNavigate).toHaveBeenCalledWith('testing');
  });

  it('requires confirmation before switching global identity in IdentitySwitcherDialog', () => {
    const onSelectIdentity = vi.fn();
    const onClose = vi.fn();
    render(
      <IdentitySwitcherDialog
        open={true}
        activeIdentity="steve_rogers"
        onSelectIdentity={onSelectIdentity}
        onClose={onClose}
      />
    );

    fireEvent.click(screen.getByText(/Stormbreaker/i));
    expect(screen.getByText(/Switch to Stormbreaker\?/i)).toBeInTheDocument();
    expect(onSelectIdentity).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /Apply Identity Theme/i }));
    expect(onSelectIdentity).toHaveBeenCalledWith('thor_stormbreaker');
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('renders core UI primitives cleanly', () => {
    const onRetry = vi.fn();
    render(
      <div>
        <MetricCard label="Tasks" value="3/5" helper="Active" />
        <ProgressBar value={60} label="Build Progress" />
        <EmptyState title="Empty" description="Nothing yet" />
        <ErrorState message="Network timeout" onRetry={onRetry} />
        <DataTable
          columns={[{ key: 'name', header: 'Name', render: (r: { name: string }) => r.name }]}
          rows={[{ name: 'alpha.py' }]}
          rowKey={(r) => r.name}
        />
      </div>
    );

    expect(screen.getByText('3/5')).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '60');
    expect(screen.getByText('alpha.py')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
