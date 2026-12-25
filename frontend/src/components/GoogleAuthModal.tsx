import React, { useEffect, useRef, useState } from 'react';
import { X, ShieldAlert, KeyRound } from 'lucide-react';
import { signInWithGoogleToken } from '../api/rogers';
import { AuthMeResponse } from '../types';

interface GoogleAuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAuthSuccess?: (auth: AuthMeResponse) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (config: {
            client_id: string;
            callback: (response: { credential?: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: Record<string, string | number>
          ) => void;
        };
      };
    };
  }
}

/**
 * Google OpenID Connect Sign-In modal.
 * Uses Google Identity Services when VITE_GOOGLE_CLIENT_ID is configured;
 * otherwise honestly reports that OAuth credentials are not configured yet.
 */
export const GoogleAuthModal: React.FC<GoogleAuthModalProps> = ({
  isOpen,
  onClose,
  onAuthSuccess,
}) => {
  const googleClientId = (import.meta.env.VITE_GOOGLE_CLIENT_ID || '').trim();
  const isConfigured = googleClientId.length > 0;
  const gsiContainerRef = useRef<HTMLDivElement>(null);
  const onAuthSuccessRef = useRef(onAuthSuccess);
  onAuthSuccessRef.current = onAuthSuccess;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  useEffect(() => {
    if (!isOpen || !isConfigured) return;
    setError(null);

    const initGsi = () => {
      if (!window.google?.accounts?.id || !gsiContainerRef.current) return;
      gsiContainerRef.current.innerHTML = '';
      window.google.accounts.id.initialize({
        client_id: googleClientId,
        callback: async (response: { credential?: string }) => {
          if (!response.credential) {
            setError('Google did not return a valid ID token.');
            return;
          }
          setIsSubmitting(true);
          setError(null);
          try {
            const auth = await signInWithGoogleToken(response.credential);
            if (!auth.authenticated || !auth.user) {
              setError('Google sign-in did not establish an active session.');
              return;
            }
            onAuthSuccessRef.current?.(auth);
            onCloseRef.current();
          } catch (err: any) {
            setError(err.message || 'Backend Google authentication failed.');
          } finally {
            setIsSubmitting(false);
          }
        },
      });
      window.google.accounts.id.renderButton(gsiContainerRef.current, {
        theme: 'filled_black',
        size: 'large',
        width: 320,
      });
    };

    if (window.google?.accounts?.id) {
      initGsi();
      return;
    }

    const existingScript = document.querySelector<HTMLScriptElement>(
      'script[src="https://accounts.google.com/gsi/client"]'
    );
    if (existingScript) {
      existingScript.addEventListener('load', initGsi);
      return () => existingScript.removeEventListener('load', initGsi);
    }

    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.async = true;
    script.defer = true;
    script.onload = initGsi;
    script.onerror = () =>
      setError('Unable to load Google Identity Services script. Check network connectivity.');
    document.head.appendChild(script);
  }, [isOpen, isConfigured, googleClientId]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="google-auth-modal-title"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-xl bg-slate-900 border border-slate-800 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-600/20 border border-indigo-500/30 flex items-center justify-center text-indigo-400">
              <KeyRound className="w-4 h-4" />
            </div>
            <h2 id="google-auth-modal-title" className="text-base font-semibold text-white">
              Google Sign-In
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Google Sign-In dialog"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {isConfigured ? (
            <div className="space-y-4">
              <p className="text-sm text-slate-300 leading-relaxed">
                Sign in with your Google account to isolate your projects and manage your
                AES-256-GCM encrypted API credential vault.
              </p>
              <div
                ref={gsiContainerRef}
                className="flex justify-center py-2 min-h-[44px]"
              />
              {isSubmitting && (
                <p className="text-xs text-indigo-400 text-center">
                  Verifying Google ID token with ROGERS backend...
                </p>
              )}
              {error && (
                <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
                  {error}
                </div>
              )}
            </div>
          ) : (
            <>
              <div className="flex items-start gap-3 p-3.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-200">
                <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                <div className="text-sm space-y-1">
                  <p className="font-medium text-amber-300">
                    Google Authentication Not Configured
                  </p>
                  <p className="text-slate-300 leading-relaxed">
                    Google OAuth credentials are not configured yet. Add your OAuth client
                    configuration later to enable sign-in.
                  </p>
                </div>
              </div>

              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3.5 text-xs text-slate-400 space-y-1.5 font-mono">
                <div className="text-slate-300 font-semibold">Integration Configuration</div>
                <div>• Frontend: VITE_GOOGLE_CLIENT_ID</div>
                <div>• Backend: ROGERS_GOOGLE_CLIENT_ID</div>
              </div>
            </>
          )}
        </div>

        <div className="px-5 py-3.5 bg-slate-900/60 border-t border-slate-800 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium border border-slate-700 transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
