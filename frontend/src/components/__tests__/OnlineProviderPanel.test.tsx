import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { OnlineProviderPanel } from '../OnlineProviderPanel';
import { AITeamConfigPanel } from '../AITeamConfigPanel';
import * as api from '../../api/rogers';

vi.mock('../../api/rogers', async () => {
  const actual = await vi.importActual<typeof import('../../api/rogers')>('../../api/rogers');
  return {
    ...actual,
    getSupportedProviders: vi.fn(),
    listCredentials: vi.fn(),
    addCredential: vi.fn(),
    testCredential: vi.fn(),
    listCredentialModels: vi.fn(),
    updateCredential: vi.fn(),
    deleteCredential: vi.fn(),
    getAiTeam: vi.fn(),
    discoverOllamaModels: vi.fn(),
  };
});

const MOCK_USER = {
  id: 'u-1234',
  email: 'commander@example.com',
  display_name: 'Commander',
  status: 'active',
  created_at: '2026-12-25T00:00:00Z',
  connected_providers: ['google'],
};

const MOCK_PROVIDERS = [
  {
    id: 'gemini' as const,
    display_name: 'Google Gemini',
    requires_account_id: false,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: 'gemini-2.5-flash',
    required_fields: ['api_key'],
    optional_fields: [],
  },
  {
    id: 'groq' as const,
    display_name: 'Groq',
    requires_account_id: false,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: 'llama-3.1-8b-instant',
    required_fields: ['api_key'],
    optional_fields: [],
  },
  {
    id: 'openrouter' as const,
    display_name: 'OpenRouter',
    requires_account_id: false,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: 'openai/gpt-4o-mini',
    required_fields: ['api_key'],
    optional_fields: [],
  },
  {
    id: 'cloudflare' as const,
    display_name: 'Cloudflare Workers AI',
    requires_account_id: true,
    supports_live_verification: true,
    consumes_inference_usage: false,
    default_model: '@cf/meta/llama-3.1-8b-instruct',
    required_fields: ['api_key', 'account_id'],
    optional_fields: [],
  },
];

describe('OnlineProviderPanel & Online Mode', () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getSupportedProviders).mockResolvedValue(MOCK_PROVIDERS);
    vi.mocked(api.listCredentials).mockResolvedValue([]);
    vi.mocked(api.getAiTeam).mockResolvedValue({
      configured: true,
      team: {
        operating_mode: 'online',
        roles: {
          architect: { role: 'architect', provider_id: 'openrouter', model_id: 'openai/gpt-4o-mini', is_local: false, enabled: true },
          developer: { role: 'developer', provider_id: 'gemini', model_id: 'gemini-3-flash-preview', is_local: false, enabled: true },
          reviewer: { role: 'reviewer', provider_id: 'groq', model_id: 'openai/gpt-oss-20b', is_local: false, enabled: true },
        },
        privacy: {
          allow_cloud_source_code: true,
          allow_cloud_requirements: true,
          allow_cloud_test_output: true,
          redact_secrets_before_cloud: true,
        },
        num_ctx: 4096,
        sequential_local_unload: true,
        max_repair_attempts: 3,
      },
    });
  });

  it('adds, validates missing fields, and saves encrypted provider credentials', async () => {
    vi.mocked(api.addCredential).mockResolvedValue({
      id: 'cred-1',
      provider: 'groq',
      label: 'Fast Groq',
      masked_key: 'gsk_••••1234',
      key_version: 1,
      created_at: '2026-12-25T00:00:00Z',
      updated_at: '2026-12-25T00:00:00Z',
    });

    render(<OnlineProviderPanel user={MOCK_USER} />);
    await waitFor(() => expect(api.getSupportedProviders).toHaveBeenCalled());

    fireEvent.click(screen.getByRole('button', { name: /Add AI Provider/i }));

    // Missing fields validation
    fireEvent.click(screen.getByRole('button', { name: /Save Credential/i }));
    expect(await screen.findByText(/Please enter a friendly connection name/i)).toBeTruthy();

    fireEvent.change(screen.getByLabelText('Cloud AI Provider'), { target: { value: 'groq' } });
    fireEvent.change(screen.getByLabelText('Connection Name'), { target: { value: 'Fast Groq' } });
    fireEvent.change(screen.getByLabelText('Provider API Key'), { target: { value: 'gsk_fake_key_1234' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Credential/i }));

    await waitFor(() =>
      expect(api.addCredential).toHaveBeenCalledWith('groq', 'Fast Groq', 'gsk_fake_key_1234', undefined, undefined)
    );
    expect(await screen.findByText('Fast Groq')).toBeTruthy();
  });

  it('loads models, selects model, tests connection, edits, and removes credentials', async () => {
    const existing = {
      id: 'cred-groq',
      provider: 'groq' as const,
      label: 'Team Groq',
      masked_key: 'gsk_••••9999',
      key_version: 1,
      created_at: '2026-12-25T00:00:00Z',
      updated_at: '2026-12-25T00:00:00Z',
    };
    vi.mocked(api.listCredentials).mockResolvedValue([existing]);
    vi.mocked(api.listCredentialModels).mockResolvedValue({
      credential_id: 'cred-groq',
      provider: 'groq',
      supported: true,
      models: ['openai/gpt-oss-20b', 'qwen/qwen3.8-27b'],
    });
    vi.mocked(api.testCredential).mockResolvedValue({
      credential_id: 'cred-groq',
      provider: 'groq',
      verification_status: 'accepted',
      diagnostic_code: 'model_response_successful',
      model_id: 'qwen/qwen3.8-27b',
      response_time_ms: 120,
      valid_format: true,
      message: "Groq model 'qwen/qwen3.8-27b' returned a valid response (120 ms).",
      tested_at: '2026-12-25T00:00:00Z',
    });
    vi.mocked(api.updateCredential).mockResolvedValue({ ...existing, label: 'Updated Groq' });
    vi.mocked(api.deleteCredential).mockResolvedValue(undefined);

    render(<OnlineProviderPanel user={MOCK_USER} />);
    expect(await screen.findByText('Team Groq')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Load Models/i }));
    const select = await screen.findByLabelText(/Select model for Team Groq/i);
    fireEvent.change(select, { target: { value: 'qwen/qwen3.8-27b' } });

    fireEvent.click(screen.getByRole('button', { name: /Test Model/i }));
    await waitFor(() =>
      expect(api.testCredential).toHaveBeenCalledWith('cred-groq', {
        verify_model: true,
        model: 'qwen/qwen3.8-27b',
      })
    );

    fireEvent.click(screen.getByRole('button', { name: /^Edit$/i }));
    fireEvent.change(screen.getByLabelText(/Edit name for Team Groq/i), { target: { value: 'Updated Groq' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Changes/i }));
    expect(await screen.findByText('Updated Groq')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /Remove/i }));
    await waitFor(() => expect(api.deleteCredential).toHaveBeenCalledWith('cred-groq'));
  });

  it('renders OnlineProviderPanel in Online Mode without contacting Ollama', async () => {
    render(<AITeamConfigPanel user={MOCK_USER} />);
    expect(await screen.findByText(/Online AI Provider Configuration/i)).toBeTruthy();
    expect(api.discoverOllamaModels).not.toHaveBeenCalled();
  });
});
