import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { RedSirenBanner } from '../RedSirenBanner';
import { CommandNavigation } from '../CommandNavigation';
import type { RedSirenIssue } from '../../types';

const sampleIssue: RedSirenIssue = {
  id: 'iss-1',
  project_id: 'proj-1',
  title: 'Auth token validation failure',
  description: 'Expected 401 on expired token',
  severity: 'CRITICAL',
  affected_component: 'backend/app/routes/auth.py',
  assigned_developer: 'Hulk Repair Unit (Developer AI)',
  detection_source: 'pytest',
  detected_at: new Date().toISOString(),
  status: 'DETECTED',
  validation_passed: false,
};

describe('RedSirenBanner & CommandNavigation', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('renders active Red Siren alert and navigates to Hulk Smash Mode', () => {
    const onNav = vi.fn();
    const onSelect = vi.fn();

    render(
      <RedSirenBanner
        issues={[sampleIssue]}
        onNavigateWorkspace={onNav}
        onSelectIssue={onSelect}
      />
    );

    expect(screen.getByText(/RED SIREN ACTIVE \(1 ISSUE\)/i)).toBeInTheDocument();
    expect(screen.getByText('CRITICAL')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Open Hulk Smash Mode/i }));
    expect(onSelect).toHaveBeenCalledWith(sampleIssue);
    expect(onNav).toHaveBeenCalledWith('hulk');
  });

  it('hides Red Siren banner when all issues are resolved', () => {
    render(
      <RedSirenBanner
        issues={[{ ...sampleIssue, status: 'RESOLVED', validation_passed: true }]}
        onNavigateWorkspace={vi.fn()}
      />
    );

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('renders all dedicated workspaces in CommandNavigation', () => {
    const onSelect = vi.fn();
    render(
      <CommandNavigation
        activeWorkspace="command"
        onSelectWorkspace={onSelect}
        issues={[sampleIssue]}
        hasActiveProject={true}
      />
    );

    expect(screen.getAllByText('Command Center').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Design & Architecture').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Development').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Testing').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Hulk Smash Mode').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Live Mission Progress').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Settings').length).toBeGreaterThan(0);
  });
});
