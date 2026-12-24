import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import '@testing-library/jest-dom/vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { PostDeliverySupportPanel } from '../PostDeliverySupportPanel';
import * as api from '../../api/rogers';

vi.mock('../../api/rogers', async () => {
  const actual = await vi.importActual<typeof import('../../api/rogers')>('../../api/rogers');
  return {
    ...actual,
    listDeliveryVersions: vi.fn(),
    getProjectInstallGuide: vi.fn(),
    listBugReports: vi.fn(),
    createDeliveryPackage: vi.fn(),
    submitBugReport: vi.fn(),
  };
});

const mockProject = {
  id: 'proj-del-1',
  name: 'DeliveryApp',
  idea: 'Build API',
  status: 'completed',
  created_at: '2026-12-19T00:00:00Z',
  updated_at: '2026-12-19T00:00:00Z',
  stages: {},
};

describe('PostDeliverySupportPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listDeliveryVersions).mockResolvedValue({
      project_id: 'proj-del-1',
      versions: [
        {
          version: 'v1.0.0',
          reason: 'Initial delivery',
          verification_status: 'verified',
          package_metadata: { sha256_checksum: 'abcdef1234567890', files_count: 12 },
        },
      ],
    });
    vi.mocked(api.getProjectInstallGuide).mockResolvedValue({
      project_id: 'proj-del-1',
      project_name: 'DeliveryApp',
      version: 'v1.0.0',
      steps: [{ step: 1, title: 'Download Archive', instructions: 'Download ZIP' }],
    });
    vi.mocked(api.listBugReports).mockResolvedValue({ project_id: 'proj-del-1', bug_reports: [] });
    vi.mocked(api.submitBugReport).mockResolvedValue({
      report_id: 'bug-1234',
      status: 'RESOLVED_AND_PACKAGED',
      new_version: 'v1.0.1',
      triaged_agents: ['steve_rogers', 'natasha_romanoff', 'bruce_banner', 'clint_barton'],
    });
  });

  afterEach(() => cleanup());

  it('displays versioned ZIP download, install guide, and bug reporting workflow', async () => {
    render(<PostDeliverySupportPanel project={mockProject as any} />);
    expect(await screen.findByText(/Download v1\.0\.0 ZIP/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Install Guide/i }));
    expect(await screen.findByText(/Step 1: Download Archive/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Report a Bug/i }));
    fireEvent.change(screen.getByPlaceholderText(/Describe the issue/i), {
      target: { value: 'Crash on zero input' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit & Triage with Steve Rogers/i }));

    await waitFor(() => {
      expect(api.submitBugReport).toHaveBeenCalledWith(
        'proj-del-1',
        expect.objectContaining({ description: 'Crash on zero input', auto_repair: true })
      );
    });
    expect(await screen.findByText(/Resolved & packaged v1\.0\.1/i)).toBeInTheDocument();
  });
});
