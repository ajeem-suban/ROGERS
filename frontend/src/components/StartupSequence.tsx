import React, { useEffect, useState } from 'react';
import { CheckCircle2, ShieldAlert, ArrowRight, Loader2 } from 'lucide-react';
import { RogersEmblem } from './RogersEmblem';
import { getAuthMe, getSystemHealth } from '../api/rogers';
import { AuthMeResponse } from '../types';

export type StartupStage = 'init' | 'auth' | 'success' | 'ready';

interface StartupSequenceProps {
  onComplete: (auth: AuthMeResponse | null, health: { status: string; active_provider: string } | null) => void;
  onOpenGoogleAuth: () => void;
  authResult: AuthMeResponse | null;
}

export const StartupSequence: React.FC<StartupSequenceProps> = ({
  onComplete,
  onOpenGoogleAuth,
  authResult,
}) => {
  const [stage, setStage] = useState<StartupStage>('init');
  const [healthInfo, setHealthInfo] = useState<{ status: string; active_provider: string } | null>(null);
  const [authData, setAuthData] = useState<AuthMeResponse | null>(null);
  const [statusLine, setStatusLine] = useState('INITIALIZING STRATEGIC COMMAND SYSTEMS...');

  useEffect(() => {
    let cancelled = false;

    async function initialize() {
      setStatusLine('PROBING CORE TELEMETRY & AI PROVIDER READINESS...');
      let health: { status: string; active_provider: string } | null = null;
      try {
        const h = await getSystemHealth();
        health = { status: h.status, active_provider: h.active_provider };
      } catch {
        health = { status: 'unreachable', active_provider: 'unknown' };
      }
      if (cancelled) return;
      setHealthInfo(health);

      setStatusLine('VERIFYING OPERATOR CREDENTIALS & SESSION CLEARANCE...');
      let auth: AuthMeResponse | null = null;
      try {
        auth = await getAuthMe();
      } catch {
        auth = null;
      }
      if (cancelled) return;
      setAuthData(auth);

      if (auth?.authenticated && auth.user) {
        setStage('ready');
        onComplete(auth, health);
      } else {
        setStage('auth');
      }
    }

    const timer = setTimeout(initialize, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  const onCompleteRef = React.useRef(onComplete);
  onCompleteRef.current = onComplete;
  const healthInfoRef = React.useRef(healthInfo);
  healthInfoRef.current = healthInfo;

  // When user signs in via GoogleAuthModal while on the 'init' or 'auth' screen
  useEffect(() => {
    if ((stage === 'init' || stage === 'auth') && authResult?.authenticated && authResult.user) {
      setAuthData(authResult);
      setStage('success');
    }
  }, [authResult, stage]);

  // Complete transition cleanly once in 'success' stage without self-cancelling timer
  useEffect(() => {
    if (stage !== 'success') return;
    const resolvedAuth = authData || authResult;
    if (!resolvedAuth?.authenticated || !resolvedAuth.user) return;

    const t = setTimeout(() => {
      setStage('ready');
      onCompleteRef.current(resolvedAuth, healthInfoRef.current);
    }, 450);
    return () => clearTimeout(t);
  }, [stage, authData, authResult]);

  if (stage === 'ready') return null;

  return (
    <div className="min-h-screen war-room-grid flex items-center justify-center p-4 bg-[var(--rogers-bg)] text-[var(--rogers-text)]">
      <div className="w-full max-w-lg rounded-2xl border border-blue-600/30 bg-[var(--rogers-surface)] shadow-2xl overflow-hidden">
        {/* Top Blue/Red/White Command Bar */}
        <div className="h-1.5 w-full flex">
          <div className="flex-1 bg-blue-600" />
          <div className="w-16 bg-red-600" />
          <div className="w-12 bg-white" />
        </div>

        <div className="p-7 sm:p-9 text-center space-y-6">
          <div className="flex justify-center">
            <RogersEmblem size={72} animated={stage === 'init'} />
          </div>

          <div className="space-y-1.5">
            <div className="text-[11px] font-mono uppercase tracking-[0.25em] text-blue-500 font-semibold">
              ROGERS // STRATEGIC COMMAND SYSTEM
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight">
              {stage === 'init' && 'SYSTEM INITIALIZATION'}
              {stage === 'auth' && 'OPERATOR AUTHENTICATION'}
              {stage === 'success' && 'CLEARANCE GRANTED'}
            </h1>
          </div>

          {stage === 'init' && (
            <div className="space-y-3 py-2">
              <div className="flex items-center justify-center gap-2 text-xs font-mono text-blue-400">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>{statusLine}</span>
              </div>
              <div className="w-full h-1.5 rounded-full bg-slate-800/40 overflow-hidden">
                <div className="h-full w-2/3 bg-gradient-to-r from-blue-600 via-white to-red-600 rounded-full" />
              </div>
            </div>
          )}

          {stage === 'auth' && (
            <div className="space-y-5 text-left">
              <div className="rounded-xl border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/60 p-4 text-xs space-y-2 font-mono">
                <div className="flex items-center justify-between">
                  <span className="text-[var(--rogers-text-muted)]">SYSTEM STATUS</span>
                  <span className={healthInfo?.status === 'healthy' ? 'text-blue-500 font-semibold' : 'text-red-500 font-semibold'}>
                    {healthInfo?.status === 'healthy' ? 'AFFIRMATIVE — ONLINE' : 'STANDBY / OFFLINE'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--rogers-text-muted)]">AI PROVIDER</span>
                  <span className="font-semibold uppercase">{healthInfo?.active_provider || 'builtin-expert'}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--rogers-text-muted)]">GOOGLE OIDC</span>
                  <span className={authData?.google_configured ? 'text-blue-500 font-semibold' : 'text-red-500 font-semibold'}>
                    {authData?.google_configured ? 'CONFIGURED' : 'NOT CONFIGURED'}
                  </span>
                </div>
              </div>

              {!authData?.google_configured && (
                <div className="flex items-start gap-2.5 p-3 rounded-lg bg-red-600/10 border border-red-600/30 text-xs">
                  <ShieldAlert className="w-4 h-4 text-red-500 shrink-0 mt-0.5" />
                  <span className="text-[var(--rogers-text-muted)]">
                    Google OAuth Client ID is not configured yet. You may inspect the auth dialog or proceed in Local Tactical Mode.
                  </span>
                </div>
              )}

              <div className="flex flex-col sm:flex-row gap-3">
                <button
                  type="button"
                  onClick={onOpenGoogleAuth}
                  className="flex-1 py-2.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold uppercase tracking-wider transition-colors flex items-center justify-center gap-2 shadow-md"
                >
                  <span>Sign in with Google</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setStage('ready');
                    onComplete(authData, healthInfo);
                  }}
                  className="py-2.5 px-4 rounded-xl border border-[var(--rogers-border)] hover:bg-[var(--rogers-surface-elevated)] text-xs font-semibold uppercase tracking-wider transition-colors"
                >
                  Local Tactical Mode
                </button>
              </div>
            </div>
          )}

          {stage === 'success' && (
            <div className="py-3 space-y-3">
              <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-blue-600/15 border border-blue-500/40 text-blue-400 text-xs font-mono font-semibold">
                <CheckCircle2 className="w-4 h-4" />
                <span>ACKNOWLEDGED — ENTERING COMMAND CENTER</span>
              </div>
              <p className="text-xs text-[var(--rogers-text-muted)] font-mono">
                Operator: {authData?.user?.display_name} ({authData?.user?.email})
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
