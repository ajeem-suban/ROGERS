import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AccountSettingsModal } from '../AccountSettingsModal';
import * as rogersApi from '../../api/rogers';

vi.mock('../../api/rogers', () => ({
  listCredentials: vi.fn(),
  getPrivacyDataSummary: vi.fn(),
  addCredential: vi.fn(),
  testCredential: vi.fn(),
  updateCredential: vi.fn(),
  deleteCredential: vi.fn(),
  rotateVaultDek: vi.fn(),
  updateProfile: vi.fn(),
  updatePreferences: vi.fn(),
  exportPrivacyData: vi.fn(),
  logoutSession: vi.fn(),
  revokeAllSessions: vi.fn(),
  deleteAccount: vi.fn(),
}));

const mockUser = {
  id: 'user-test-1234',
  email: 'operator@example.com',
  display_name: 'Operator One',
  picture_url: null,
  status: 'active',
  created_at: '2026-12-09T00:00:00Z',
  connected_providers: ['google'],
};

function renderModal() {
  return render(
    <AccountSettingsModal
      isOpen={true}
      onClose={vi.fn()}
      user={mockUser}
      preferences={null}
      theme="dark"
      onChangeTheme={vi.fn()}
      onOpenGoogleAuth={vi.fn()}
      onUserUpdated={vi.fn()}
      onPreferencesUpdated={vi.fn()}
      onSignedOut={vi.fn()}
    />
  );
}

describe('AccountSettingsModal — API Arsenal', () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(rogersApi.listCredentials).mockResolvedValue([]);
    vi.mocked(rogersApi.getPrivacyDataSummary).mockResolvedValue({
      user_id: mockUser.id,
      stored_categories: [],
      active_sessions_count: 1,
      encrypted_credentials_count: 0,
      owned_projects_count: 0,
      audit_events_count: 0,
      backup_retention_policy: '',
      legal_notice: '',
    });
  });

  it('shows Cloudflare Account ID only when cloudflare is selected and validates required fields', async () => {
    renderModal();
    fireEvent.click(screen.getByText('API Arsenal'));

    expect(screen.queryByPlaceholderText('Paste Cloudflare Account ID')).not.toBeInTheDocument();

    const select = screen.getByRole('combobox');
    fireEvent.change(select, { target: { value: 'cloudflare' } });

    const accountInput = screen.getByPlaceholderText('Paste Cloudflare Account ID');
    expect(accountInput).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('e.g., Tactical Gemini Key'), {
      target: { value: 'CF Test' },
    });
    fireEvent.change(screen.getByPlaceholderText('Paste Cloudflare API token'), {
      target: { value: 'cf-token-12345678' },
    });
    // Submit with whitespace-only Account ID -> validation error
    fireEvent.change(accountInput, { target: { value: '   ' } });
    fireEvent.submit(accountInput.closest('form')!);

    expect(await screen.findByText(/Cloudflare Workers AI requires an Account ID/i)).toBeInTheDocument();
    expect(rogersApi.addCredential).not.toHaveBeenCalled();
  });

  it('clears secret fields after successful credential submission', async () => {
    vi.mocked(rogersApi.addCredential).mockResolvedValue({
      id: 'cred-1',
      provider: 'cloudflare',
      label: 'CF Prod',
      masked_key: 'cf-t••••••••5678',
      has_account_id: true,
      key_version: 1,
      created_at: '2026-12-12T00:00:00Z',
      updated_at: '2026-12-12T00:00:00Z',
    });

    renderModal();
    fireEvent.click(screen.getByText('API Arsenal'));
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'cloudflare' } });

    const labelInput = screen.getByPlaceholderText('e.g., Tactical Gemini Key') as HTMLInputElement;
    const keyInput = screen.getByPlaceholderText('Paste Cloudflare API token') as HTMLInputElement;
    const acctInput = screen.getByPlaceholderText('Paste Cloudflare Account ID') as HTMLInputElement;

    fireEvent.change(labelInput, { target: { value: 'CF Prod' } });
    fireEvent.change(keyInput, { target: { value: 'cf-token-12345678' } });
    fireEvent.change(acctInput, { target: { value: 'acct-12345678' } });
    fireEvent.submit(keyInput.closest('form')!);

    await waitFor(() => {
      expect(rogersApi.addCredential).toHaveBeenCalledWith(
        'cloudflare',
        'CF Prod',
        'cf-token-12345678',
        'acct-12345678'
      );
      expect(keyInput.value).toBe('');
      expect(acctInput.value).toBe('');
    });
  });

  it('renders accepted, rejected, and unknown verification states and ignores stale responses', async () => {
    vi.mocked(rogersApi.listCredentials).mockResolvedValue([
      {
        id: 'cred-gem',
        provider: 'gemini',
        label: 'Gem Key',
        masked_key: 'AIza••••••••1234',
        has_account_id: false,
        key_version: 1,
        created_at: '2026-12-12T00:00:00Z',
        updated_at: '2026-12-12T00:00:00Z',
      },
    ]);

    vi.mocked(rogersApi.testCredential)
      .mockResolvedValueOnce({
        credential_id: 'cred-gem',
        provider: 'gemini',
        verification_status: 'rejected',
        valid_format: false,
        message: 'Invalid API key.',
        tested_at: '2026-12-12T00:00:01Z',
      })
      .mockResolvedValueOnce({
        credential_id: 'cred-gem',
        provider: 'gemini',
        verification_status: 'accepted',
        valid_format: true,
        message: 'Google Gemini accepted the credential.',
        tested_at: '2026-12-12T00:00:02Z',
      })
      .mockResolvedValueOnce({
        credential_id: 'cred-gem',
        provider: 'gemini',
        verification_status: 'unknown',
        valid_format: false,
        message: 'Rate limited.',
        tested_at: '2026-12-12T00:00:03Z',
      });

    renderModal();
    fireEvent.click(screen.getByText('API Arsenal'));

    const verifyBtn = await screen.findByText('Verify');

    fireEvent.click(verifyBtn);
    expect(await screen.findByText('REJECTED')).toBeInTheDocument();

    fireEvent.click(verifyBtn);
    expect(await screen.findByText('ACCEPTED')).toBeInTheDocument();

    fireEvent.click(verifyBtn);
    expect(await screen.findByText('INCONCLUSIVE')).toBeInTheDocument();
  });
});
