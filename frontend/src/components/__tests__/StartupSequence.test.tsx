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

  it('automatically transitions to dashboard after Google OAuth succeeds without manual refresh', async () => {
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);
    const onComplete = vi.fn();
    const authenticatedPayload: AuthMeResponse = {
      authenticated: true,
      google_configured: true,
      user: {
        id: 'user-1',
        email: 'steve@rogers.dev',
        display_name: 'Steve Rogers',
        status: 'active',
        connected_providers: [],
        created_at: new Date().toISOString(),
        last_login_at: new Date().toISOString(),
      },
      csrf_token: 'csrf-123',
    };

    const { rerender } = render(
      <StartupSequence
        onComplete={(a, h) => onComplete(a, h)}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    await screen.findByText('OPERATOR AUTHENTICATION');

    // Simulate GoogleAuthModal completing and parent re-rendering with new inline onComplete ref
    rerender(
      <StartupSequence
        onComplete={(a, h) => onComplete(a, h)}
        onOpenGoogleAuth={vi.fn()}
        authResult={authenticatedPayload}
      />
    );

    expect(await screen.findByText('CLEARANCE GRANTED')).toBeInTheDocument();

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 550));
    });

    expect(onComplete).toHaveBeenCalledTimes(1);
    expect(onComplete).toHaveBeenCalledWith(authenticatedPayload, {
      status: 'healthy',
      active_provider: 'ollama',
    });
  });

  it('remains on authentication screen if authResult is not authenticated', async () => {
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(unauthenticatedResponse);
    const onComplete = vi.fn();

    const { rerender } = render(
      <StartupSequence
        onComplete={onComplete}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    await screen.findByText('OPERATOR AUTHENTICATION');

    rerender(
      <StartupSequence
        onComplete={onComplete}
        onOpenGoogleAuth={vi.fn()}
        authResult={{ authenticated: false, google_configured: true, user: null }}
      />
    );

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 550));
    });

    expect(onComplete).not.toHaveBeenCalled();
    expect(screen.getByText('OPERATOR AUTHENTICATION')).toBeInTheDocument();
  });

  it('auto-completes immediately when existing session is valid on mount', async () => {
    const existingAuth: AuthMeResponse = {
      authenticated: true,
      google_configured: true,
      user: {
        id: 'user-2',
        email: 'tony@stark.dev',
        display_name: 'Tony Stark',
        status: 'active',
        connected_providers: [],
        created_at: new Date().toISOString(),
        last_login_at: new Date().toISOString(),
      },
    };
    vi.mocked(getSystemHealth).mockResolvedValue(healthResponse);
    vi.mocked(getAuthMe).mockResolvedValue(existingAuth);
    const onComplete = vi.fn();

    render(
      <StartupSequence
        onComplete={onComplete}
        onOpenGoogleAuth={vi.fn()}
        authResult={null}
      />
    );

    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 350));
    });

    expect(onComplete).toHaveBeenCalledWith(existingAuth, {
      status: 'healthy',
      active_provider: 'ollama',
    });
  });
});
