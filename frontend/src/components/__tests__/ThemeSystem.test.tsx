import '@testing-library/jest-dom/vitest';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { Header } from '../Header';
import { SettingsWorkspace } from '../workspaces/SettingsWorkspace';
import { DEFAULT_APP_PREFERENCES } from '../../design/tokens';

describe('Light & Dark Theme System', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('toggles Light/Dark theme from Header', () => {
    const onToggleTheme = vi.fn();
    render(<Header resolvedTheme="light" onToggleTheme={onToggleTheme} />);

    const btn = screen.getByRole('button', { name: /Switch to Dark Mode/i });
    fireEvent.click(btn);
    expect(onToggleTheme).toHaveBeenCalledTimes(1);
  });

  it('renders Theme selector in Settings -> Appearance and switches modes', () => {
    const onChangeTheme = vi.fn();
    render(
      <SettingsWorkspace
        user={null}
        backendPreferences={null}
        appPreferences={DEFAULT_APP_PREFERENCES}
        theme="light"
        onChangeTheme={onChangeTheme}
        onUpdateAppPreferences={vi.fn()}
        onOpenGoogleAuth={vi.fn()}
        onUserUpdated={vi.fn()}
        onPreferencesUpdated={vi.fn()}
        onSignedOut={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: /Appearance/i }));
    expect(screen.getByText(/Appearance, Theme & Typography/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Dark Mode/i }));
    expect(onChangeTheme).toHaveBeenCalledWith('dark');

    fireEvent.click(screen.getByRole('button', { name: /System/i }));
    expect(onChangeTheme).toHaveBeenCalledWith('system');
  });
});
