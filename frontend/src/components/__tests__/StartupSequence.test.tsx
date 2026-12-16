import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup, act } from '@testing-library/react';
import { StartupSequence } from '../StartupSequence';
import { getAuthMe, getSystemHealth } from '../../api/rogers';
import type { AuthMeResponse } from '../../types';

vi.mock('../../api/rogers', () => ({
  getAuthMe: vi.fn(),
  getSystemHealth: vi.fn(),
}));

const healthResponse = {
  status: 'healthy',
  service: 'ROGERS',
  version: '1.0.0',
  active_provider: 'ollama',
};

const unauthenticatedResponse: AuthMeResponse = {
  authenticated: false,
  google_configured: true,
  user: null,
};

describe('StartupSequence', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    vi.useRealTimers();
  });

  it('displays initialization before checking backend services', () => {
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);

    render(
      <StartupSequence
        onComplete={vi.fn()}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    expect(screen.getByText('SYSTEM INITIALIZATION')).toBeInTheDocument();
    expect(getSystemHealth).not.toHaveBeenCalled();
  });

  it('shows authentication screen for an unauthenticated user', async () => {
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);

    render(
      <StartupSequence
        onComplete={vi.fn()}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 300));
    });

    expect(await screen.findByText('OPERATOR AUTHENTICATION')).toBeInTheDocument();
    expect(screen.getByText('AFFIRMATIVE — ONLINE')).toBeInTheDocument();
    expect(screen.getByText('ollama')).toBeInTheDocument();
  });

  it('opens Google authentication when requested', async () => {
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);
    const onOpenGoogleAuth = vi.fn();

    render(
      <StartupSequence
        onComplete={vi.fn()}
        onOpenGoogleAuth={onOpenGoogleAuth}
        authResult={null}
      />
    );

    await screen.findByText('OPERATOR AUTHENTICATION');
    fireEvent.click(screen.getByRole('button', { name: /Sign in with Google/i }));

    expect(onOpenGoogleAuth).toHaveBeenCalledTimes(1);
  });

  it('continues in Local Tactical Mode', async () => {
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);
    const onComplete = vi.fn();

    render(
      <StartupSequence
        onComplete={onComplete}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    await screen.findByText('OPERATOR AUTHENTICATION');
    fireEvent.click(screen.getByRole('button', { name: /Local Tactical Mode/i }));

    expect(onComplete).toHaveBeenCalledWith(unauthenticatedResponse, {
      status: 'healthy',
      active_provider: 'ollama',
    });
    expect(screen.queryByText('OPERATOR AUTHENTICATION')).not.toBeInTheDocument();
  });

  it('continues to authentication screen when backend health check fails', async () => {
    vi.mocked(getSystemHealth).mockRejectedValue(new Error('Backend unavailable'));
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);

    render(
      <StartupSequence
        onComplete={vi.fn()}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    expect(await screen.findByText('OPERATOR AUTHENTICATION')).toBeInTheDocument();
    expect(screen.getByText('STANDBY / OFFLINE')).toBeInTheDocument();
    expect(screen.getByText('unknown')).toBeInTheDocument();
  });
});
