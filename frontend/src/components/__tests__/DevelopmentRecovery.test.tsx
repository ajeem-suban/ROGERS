import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { DevelopmentWorkspace } from '../workspaces/DevelopmentWorkspace';
import * as api from '../../api/rogers';
import type { Project } from '../../types';

vi.mock('../../api/rogers', async () => {
  const actual = await vi.importActual<typeof import('../../api/rogers')>('../../api/rogers');
  return {
    ...actual,
    resumeTask: vi.fn(),
    retryTaskStep: vi.fn(),
    restartTask: vi.fn(),
    getTaskCheckpoint: vi.fn(),
  };
});

const MOCK_PROJECT: Project = {
  id: 'campus-event-management-system',
  name: 'Campus Event Management System',
  idea: 'Manage campus events',
  status: 'in_progress',
  created_at: '2026-12-25T00:00:00Z',
  updated_at: '2026-12-25T00:00:00Z',
  blueprint: {
    summary: 'Campus events app',
    requirements: ['Events CRUD'],
    tech_stack: { frontend: 'React', backend: 'FastAPI', database: 'SQLite', ai: 'Multi-AI' },
    architecture: { description: 'Layered', components: ['API'] },
    next_steps: [],
    development_tasks: [
      {
        id: 'task_events_api',
        title: 'Build Events API',
        description: 'Implement CRUD endpoints',
        priority: 'high',
        status: 'failed',
      },
    ],
  },
};

describe('DevelopmentWorkspace task recovery actions', () => {
  afterEach(() => cleanup());
  beforeEach(() => vi.clearAllMocks());

  it('shows Resume, Retry Failed Step, Restart (with confirmation), and checkpoint details for failed task', async () => {
    const onRefresh = vi.fn().mockResolvedValue(undefined);
    vi.mocked(api.resumeTask).mockResolvedValue({
      status: 'completed',
      task_id: 'task_events_api',
      summary: 'Resumed',
      files_changed: [],
      changes: [],
      validation: { status: 'passed', command: 'compileall', output: '' },
      repair_attempts: [],
      mission_logs: [],
      verified: false,
      security_checks: {},
    });
    vi.mocked(api.getTaskCheckpoint).mockResolvedValue({
      project_id: MOCK_PROJECT.id,
      task_id: 'task_events_api',
      status: 'failed',
      is_running: false,
      checkpoint: { current_step: 'implement_code', retry_count: 1 },
      execution_history: [{ timestamp: '2026-12-25T00:00:00Z', event: 'task_failed', message: 'HTTP 429 TPM exceeded' }],
      last_error: 'HTTP 429 TPM exceeded',
    });
    vi.mocked(api.restartTask).mockResolvedValue({
      project_id: MOCK_PROJECT.id,
      task_id: 'task_events_api',
      status: 'pending',
      retain_files: true,
      message: 'Task reset to pending. Existing project files were preserved.',
    });

    render(
      <DevelopmentWorkspace
        project={MOCK_PROJECT}
        departmentName="Core Engineering"
        systemHealth={{ status: 'healthy', active_provider: 'openrouter' }}
        onRefreshProject={onRefresh}
        onNavigateWorkspace={vi.fn()}
      />
    );

    expect(screen.getByRole('button', { name: /Resume Task/i })).toBeTruthy();
    expect(screen.getByRole('button', { name: /Retry Failed Step/i })).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /View Details/i }));
    const errMatches = await screen.findAllByText(/HTTP 429 TPM exceeded/i);
    expect(errMatches.length).toBeGreaterThanOrEqual(2);

    fireEvent.click(screen.getByRole('button', { name: /Resume Task/i }));
    await waitFor(() => expect(api.resumeTask).toHaveBeenCalledWith(MOCK_PROJECT.id, 'task_events_api'));

    fireEvent.click(screen.getByRole('button', { name: /Restart Task/i }));
    expect(await screen.findByText(/Confirm Restart: Build Events API/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Confirm Restart/i }));
    await waitFor(() => expect(api.restartTask).toHaveBeenCalledWith(MOCK_PROJECT.id, 'task_events_api', true));
  });
});
