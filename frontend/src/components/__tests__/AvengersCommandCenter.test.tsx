import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import '@testing-library/jest-dom/vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AvengersCommandCenter } from '../AvengersCommandCenter';
import { AITeamWorkspace } from '../workspaces/AITeamWorkspace';
import { DEFAULT_APP_PREFERENCES } from '../../design/tokens';
import * as api from '../../api/rogers';

vi.mock('../../api/rogers', async () => {
  const actual = await vi.importActual<typeof import('../../api/rogers')>('../../api/rogers');
  return {
    ...actual,
    getAvengersRoster: vi.fn(),
    getAvengersStatus: vi.fn(),
    runAvengersWorkflow: vi.fn(),
    approveAvengersStep: vi.fn(),
    cancelAvengersWorkflow: vi.fn(),
    getAiTeam: vi.fn().mockResolvedValue({ configured: false, team: null }),
    discoverOllamaModels: vi.fn().mockResolvedValue({ available: false, base_url: '', models: [] }),
  };
});

const mockProject = {
  id: 'proj-av-1',
  name: 'Avengers Test App',
  idea: 'Build a secure API',
  status: 'created',
  created_at: '2026-12-19T00:00:00Z',
  updated_at: '2026-12-19T00:00:00Z',
  stages: {},
};

const mockWorkflowState = {
  project_id: 'proj-av-1',
  workflow_id: 'avengers-123',
  status: 'REQUIRES_APPROVAL' as const,
  task_type: 'full_lifecycle',
  active_agent: 'tony_stark' as const,
  selected_agents: ['steve_rogers', 'tony_stark', 'bruce_banner', 'natasha_romanoff', 'clint_barton', 'thor'] as const,
  skipped_agents: {},
  agents: {
    steve_rogers: {
      agent_id: 'steve_rogers' as const,
      status: 'RUNNING' as const,
      assigned_provider: 'gemini',
      assigned_model: 'gemini-2.5-pro',
      errors: [],
      warnings: [],
      requires_approval: false,
    },
    tony_stark: {
      agent_id: 'tony_stark' as const,
      status: 'COMPLETED' as const,
      assigned_provider: 'gemini',
      assigned_model: 'gemini-2.5-pro',
      current_task_title: 'Design Architecture',
      last_output: {
        agent_identity: 'tony_stark' as const,
        task_id: 't1',
        execution_status: 'COMPLETED' as const,
        analysis: 'Architecture spec complete.',
        actions_performed: ['Designed API'],
        files_changed: [],
        evidence: {},
        outstanding_issues: [],
        recommendations: [],
        next_required_action: 'none',
        duration_ms: 100,
        timestamp: '2026-12-19T00:00:00Z',
      },
      errors: [],
      warnings: [],
      requires_approval: false,
    },
  },
  steps: [],
  history: [],
  pending_approvals: [{ step_id: 'step_infra_1', reason: 'Approve Thor infrastructure action' }],
  repair_attempts: 0,
  max_repair_attempts: 2,
  cancelled: false,
  updated_at: '2026-12-19T00:00:00Z',
};

describe('AvengersCommandCenter & Dark Mode Readability', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getAvengersRoster).mockResolvedValue({ agents: [] });
    vi.mocked(api.getAvengersStatus).mockResolvedValue(mockWorkflowState as any);
    vi.mocked(api.runAvengersWorkflow).mockResolvedValue({ ...mockWorkflowState, status: 'COMPLETED' } as any);
    vi.mocked(api.approveAvengersStep).mockResolvedValue({ ...mockWorkflowState, pending_approvals: [] } as any);
  });

  afterEach(() => {
    cleanup();
  });

  it('renders Steve Rogers central commander and all five specialist cards', async () => {
    render(<AvengersCommandCenter project={mockProject as any} />);
    expect(await screen.findByText(/Architecture spec complete\./i)).toBeInTheDocument();
    expect(screen.getByText(/Steve Rogers — Central AI Commander & Orchestrator/i)).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-tony_stark')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-bruce_banner')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-natasha_romanoff')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-clint_barton')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-thor')).toBeInTheDocument();
  });

  it('handles Assemble Team workflow execution and approval interaction', async () => {
    render(<AvengersCommandCenter project={mockProject as any} />);
    await waitFor(() => {
      expect(screen.getByText(/Approve Thor infrastructure action/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => {
      expect(api.approveAvengersStep).toHaveBeenCalledWith('proj-av-1', {
        step_id: 'step_infra_1',
        approved: true,
      });
    });

    fireEvent.click(screen.getByRole('button', { name: /Assemble Team/i }));
    await waitFor(() => {
      expect(api.runAvengersWorkflow).toHaveBeenCalledWith('proj-av-1', {
        task_type: 'full_lifecycle',
      });
    });
  });

  it('renders AITeamWorkspace with dark-mode readable classes', () => {
    const { container } = render(
      <div className="dark">
        <AITeamWorkspace preferences={DEFAULT_APP_PREFERENCES} onUpdatePreferences={vi.fn()} />
      </div>
    );
    expect(screen.getByText(/Avengers Department Naming Proposals/i)).toBeInTheDocument();
    expect(container.innerHTML).toContain('dark:bg-slate-900');
    expect(container.innerHTML).toContain('dark:text-slate-100');
  });

  it('transitions Bruce Banner card to Red Hulk Smash Mode during active repair and triggers Assemble once', async () => {
    vi.mocked(api.getAvengersStatus).mockResolvedValueOnce({
      ...mockWorkflowState,
      status: 'RUNNING',
      steps: [
        {
          step_id: 's_hulk',
          agent_id: 'bruce_banner',
          task_id: 't1',
          phase: 'hulk_smash_repair',
          status: 'RUNNING',
        },
      ],
    } as any);

    render(<AvengersCommandCenter project={mockProject as any} />);
    const bruceCard = await screen.findByTestId('agent-card-bruce_banner');
    await waitFor(() => {
      expect(bruceCard).toHaveAttribute('data-hulk-smash', 'active');
    });
    expect(screen.getByText('HULK SMASH MODE')).toBeInTheDocument();

    sessionStorage.clear();
    fireEvent.click(screen.getByRole('button', { name: /Assemble Team/i }));
    expect(await screen.findByTestId('avengers-assemble-banner')).toHaveTextContent(/AVENGERS, ASSEMBLE!/i);
  });
});
