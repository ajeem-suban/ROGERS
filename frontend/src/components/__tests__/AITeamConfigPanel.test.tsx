import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { AITeamConfigPanel } from '../AITeamConfigPanel';
import * as api from '../../api/rogers';

vi.mock('../../api/rogers', async () => {
  const actual = await vi.importActual<typeof import('../../api/rogers')>('../../api/rogers');
  return {
    ...actual,
    getAiTeam: vi.fn(),
    discoverOllamaModels: vi.fn(),
    validateAiTeam: vi.fn(),
    verifyAiTeam: vi.fn(),
    saveAiTeam: vi.fn(),
  };
});

describe('AITeamConfigPanel', () => {
  beforeEach(() => {
    vi.mocked(api.getAiTeam).mockResolvedValue({ configured: false, team: null });
    vi.mocked(api.discoverOllamaModels).mockResolvedValue({
      available: true,
      base_url: 'http://localhost:11434',
      models: ['qwen3:4b', 'qwen2.5-coder:7b', 'llama3.2:3b'],
    });
  });

  afterEach(() => {
    cleanup();
  });

  it('renders operating mode selector and discovers Ollama models', async () => {
    render(<AITeamConfigPanel />);
    expect(await screen.findByText(/Connected \(3 models installed\)/i)).toBeTruthy();
    expect(screen.getByText('Complete Local AI')).toBeTruthy();
    expect(screen.getByText('Complete Online AI')).toBeTruthy();
    expect(screen.getByText('Hybrid AI')).toBeTruthy();
  });

  it('validates operating mode rules when clicking Validate Rules', async () => {
    vi.mocked(api.validateAiTeam).mockResolvedValue({
      valid: false,
      operating_mode: 'online',
      distinct_models_count: 1,
      local_models_count: 0,
      cloud_models_count: 3,
      errors: ['ONLINE mode requires at least 3 DISTINCT model identifiers across Architect, Developer, and Reviewer.'],
      warnings: [],
      role_statuses: {},
    });

    render(<AITeamConfigPanel />);
    fireEvent.click(screen.getByText('Complete Online AI'));
    fireEvent.click(screen.getByText('Validate Rules'));

    await waitFor(() => {
      expect(screen.getByText(/ONLINE mode requires at least 3 DISTINCT/i)).toBeTruthy();
    });
  });
});
