import React, { useCallback, useEffect, useState } from 'react';
import { Header } from './components/Header';
import { ProjectsDrawer } from './components/ProjectsDrawer';
import { ErrorAlert } from './components/ErrorAlert';
import { GoogleAuthModal } from './components/GoogleAuthModal';
import { StartupSequence } from './components/StartupSequence';
import { CommandTerminal, OperationLogItem } from './components/CommandTerminal';
import { CommandNavigation } from './components/CommandNavigation';
import { RedSirenBanner } from './components/RedSirenBanner';
import { IdentitySwitcherDialog } from './components/IdentitySwitcherDialog';
import { CommandDashboard } from './components/CommandDashboard';
import { DesignWorkspace } from './components/workspaces/DesignWorkspace';
import { DevelopmentWorkspace } from './components/workspaces/DevelopmentWorkspace';
import { TestingWorkspace } from './components/workspaces/TestingWorkspace';
import { HulkSmashWorkspace } from './components/workspaces/HulkSmashWorkspace';
import { LiveProgressWorkspace } from './components/workspaces/LiveProgressWorkspace';
import { AIVerificationWorkspace } from './components/workspaces/AIVerificationWorkspace';
import { AITeamWorkspace } from './components/workspaces/AITeamWorkspace';
import { ArchiveWorkspace } from './components/workspaces/ArchiveWorkspace';
import { SettingsWorkspace } from './components/workspaces/SettingsWorkspace';
import {
  AVENGERS_DIALOGUES,
  DEFAULT_APP_PREFERENCES,
  IDENTITY_MAP,
  IdentityId,
  RogersAppPreferences,
  WORKSPACE_THEMES,
} from './design/tokens';
import {
  createProject,
  deleteProject,
  getProject,
  listProjectIssues,
  listProjects,
  runStage,
  approveStage,
  modifyStage,
  runAllStages,
} from './api/rogers';
import {
  AuthMeResponse,
  Project,
  RedSirenIssue,
  UserPreferences,
  UserProfilePublic,
  WorkspaceId,
} from './types';

function loadAppPreferences(): RogersAppPreferences {
  try {
    const raw = window.localStorage.getItem('rogers_app_preferences');
    if (raw) {
      return { ...DEFAULT_APP_PREFERENCES, ...JSON.parse(raw) };
    }
  } catch {
    // ignore storage errors
  }
  return DEFAULT_APP_PREFERENCES;
}

function loadInitialTheme(): 'light' | 'dark' | 'system' {
  try {
    const saved = window.localStorage.getItem('rogers_theme');
    if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
  } catch {
    // ignore storage errors
  }
  return 'light';
}

function resolveThemeMode(theme: 'light' | 'dark' | 'system'): 'light' | 'dark' {
  if (theme === 'dark') return 'dark';
  if (theme === 'light') return 'light';
  if (typeof window !== 'undefined' && window.matchMedia) {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  return 'light';
}

function loadInitialIdentity(): IdentityId {
  try {
    const saved = window.localStorage.getItem('rogers_identity') as IdentityId | null;
    if (saved && saved in IDENTITY_MAP) return saved;
  } catch {
    // ignore storage errors
  }
  return 'steve_rogers';
}

function loadInitialSidebarCollapsed(): boolean {
  try {
    return window.localStorage.getItem('rogers_sidebar_collapsed') === '1';
  } catch {
    return false;
  }
}

export const App: React.FC = () => {
  const [startupDone, setStartupDone] = useState(false);
  const [theme, setTheme] = useState<'light' | 'dark' | 'system'>(loadInitialTheme);
  const [resolvedTheme, setResolvedTheme] = useState<'light' | 'dark'>(() =>
    resolveThemeMode(loadInitialTheme())
  );
  const [activeIdentity, setActiveIdentity] = useState<IdentityId>(loadInitialIdentity);
  const [isIdentitySwitcherOpen, setIsIdentitySwitcherOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(loadInitialSidebarCollapsed);
  const [appPrefs, setAppPrefs] = useState<RogersAppPreferences>(loadAppPreferences);
  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceId>(
    loadAppPreferences().defaultWorkspace
  );

  const [projects, setProjects] = useState<Project[]>([]);
  const [currentProject, setCurrentProject] = useState<Project | null>(null);
  const [selectedStageName, setSelectedStageName] = useState<string>('research');
  const [issues, setIssues] = useState<RedSirenIssue[]>([]);
  const [selectedIssue, setSelectedIssue] = useState<RedSirenIssue | null>(null);

  const [isLoadingStage, setIsLoadingStage] = useState(false);
  const [isRunningAll, setIsRunningAll] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [contextualBanner, setContextualBanner] = useState<string | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);

  const [authUser, setAuthUser] = useState<UserProfilePublic | null>(null);
  const [authPrefs, setAuthPrefs] = useState<UserPreferences | null>(null);
  const [authSuccessPayload, setAuthSuccessPayload] = useState<AuthMeResponse | null>(null);
  const [systemHealth, setSystemHealth] = useState<{ status: string; active_provider: string } | null>(null);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);

  // Apply light/dark theme, typography scale, and reduced-motion preferences
  useEffect(() => {
    const root = document.documentElement;
    const apply = () => {
      const resolved = resolveThemeMode(theme);
      setResolvedTheme(resolved);
      if (resolved === 'dark') {
        root.classList.add('dark');
      } else {
        root.classList.remove('dark');
      }
    };
    apply();
    try {
      window.localStorage.setItem('rogers_theme', theme);
    } catch {
      // ignore storage errors
    }

    if (theme === 'system' && typeof window !== 'undefined' && window.matchMedia) {
      const mq = window.matchMedia('(prefers-color-scheme: dark)');
      const listener = () => apply();
      mq.addEventListener('change', listener);
      return () => mq.removeEventListener('change', listener);
    }
  }, [theme]);

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-identity', activeIdentity);
    try {
      window.localStorage.setItem('rogers_identity', activeIdentity);
    } catch {
      // ignore storage errors
    }
  }, [activeIdentity]);

  useEffect(() => {
    try {
      window.localStorage.setItem('rogers_sidebar_collapsed', sidebarCollapsed ? '1' : '0');
    } catch {
      // ignore storage errors
    }
  }, [sidebarCollapsed]);

  useEffect(() => {
    const root = document.documentElement;
    const scaleMap = { standard: '0.95', comfortable: '1', large: '1.08' };
    root.style.setProperty('--rogers-font-scale', scaleMap[appPrefs.fontSize]);
    root.setAttribute('data-density', appPrefs.density);
    if (appPrefs.reducedMotion) {
      root.classList.add('reduced-motion');
    } else {
      root.classList.remove('reduced-motion');
    }
    try {
      window.localStorage.setItem('rogers_app_preferences', JSON.stringify(appPrefs));
    } catch {
      // ignore storage errors
    }
  }, [appPrefs]);

  const updateAppPreferences = (partial: Partial<RogersAppPreferences>) => {
    setAppPrefs((prev) => ({ ...prev, ...partial }));
  };

  const triggerDialogue = (message: string) => {
    if (!appPrefs.easterEggsEnabled) return;
    setContextualBanner(message);
    window.setTimeout(() => {
      setContextualBanner((curr) => (curr === message ? null : curr));
    }, 5500);
  };

  const appendLog = (entry: Omit<OperationLogItem, 'id' | 'timestamp'>) => {
    const now = new Date().toLocaleTimeString([], { hour12: false });
    setOperationLogs((prev) => [
      ...prev.slice(-49),
      { ...entry, id: `${Date.now()}-${Math.random()}`, timestamp: now },
    ]);
  };

  const refreshProjectsList = useCallback(async () => {
    try {
      const list = await listProjects();
      setProjects(list);
    } catch {
      // ignore when backend is offline
    }
  }, []);

  const refreshIssues = useCallback(async (projectId?: string) => {
    const id = projectId || currentProject?.id;
    if (!id) {
      setIssues([]);
      return;
    }
    try {
      const list = await listProjectIssues(id);
      setIssues(list);
    } catch {
      // ignore
    }
  }, [currentProject?.id]);

  useEffect(() => {
    if (startupDone) {
      void refreshProjectsList();
    }
  }, [startupDone, refreshProjectsList]);

  useEffect(() => {
    if (!currentProject?.id) {
      setIssues([]);
      return;
    }
    void refreshIssues(currentProject.id);
    const timer = window.setInterval(() => {
      void refreshIssues(currentProject.id);
    }, 8000);
    return () => window.clearInterval(timer);
  }, [currentProject?.id, refreshIssues]);

  const handleStartProject = async (name: string, idea: string) => {
    setErrorMessage('');
    try {
      const created = await createProject({ name, idea });
      setCurrentProject(created);
      setSelectedStageName('research');
      setActiveWorkspace('design');
      triggerDialogue(AVENGERS_DIALOGUES.missionStart);
      appendLog({
        command: `dispatch ${created.name}`,
        status: 'ACKNOWLEDGED',
        output: `Mission initialized (${created.id.slice(0, 8)}). Launching RECON stage...`,
      });

      setIsLoadingStage(true);
      const firstStage = await runStage(created.id, 'research');
      const updatedStages = { ...(created.stages || {}), research: firstStage };
      setCurrentProject({
        ...created,
        current_stage: 'research',
        stages: updatedStages,
      });
      await refreshProjectsList();
      appendLog({
        command: 'recon research',
        status: 'AFFIRMATIVE',
        output: 'RECON analysis complete. Awaiting operator review.',
      });
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to initialize project.');
      appendLog({
        command: `dispatch ${name}`,
        status: 'NEGATIVE',
        output: err.message || 'Mission initialization failed.',
      });
    } finally {
      setIsLoadingStage(false);
    }
  };

  const handleRunStage = async (stageName: string, guidance?: string) => {
    if (!currentProject) return;
    setIsLoadingStage(true);
    setErrorMessage('');
    if (stageName === 'development') {
      triggerDialogue(AVENGERS_DIALOGUES.finalStageRunning);
    }
    try {
      const updatedStage = await runStage(currentProject.id, stageName, guidance);
      const updatedStages = { ...(currentProject.stages || {}), [stageName]: updatedStage };
      const freshProject = await getProject(currentProject.id);
      setCurrentProject({
        ...freshProject,
        stages: updatedStages,
        current_stage: stageName,
      });
      appendLog({
        command: `execute ${stageName}`,
        status: 'AFFIRMATIVE',
        output: `Stage '${stageName}' completed.`,
      });
    } catch (err: any) {
      setErrorMessage(err.message || `Failed to run stage '${stageName}'.`);
      triggerDialogue(AVENGERS_DIALOGUES.retryPersistence);
    } finally {
      setIsLoadingStage(false);
    }
  };

  const handleApproveStage = async (stageName: string) => {
    if (!currentProject) return;
    setIsLoadingStage(true);
    try {
      await approveStage(currentProject.id, stageName);
      const fresh = await getProject(currentProject.id);
      setCurrentProject(fresh);

      const stageKeys = ['research', 'requirements', 'architecture', 'tech_stack', 'development'];
      const currentIdx = stageKeys.indexOf(stageName);
      if (currentIdx < stageKeys.length - 1) {
        const nextStageName = stageKeys[currentIdx + 1];
        setSelectedStageName(nextStageName);
        if (nextStageName === 'development') {
          triggerDialogue(AVENGERS_DIALOGUES.finalStageRunning);
        }
        await runStage(currentProject.id, nextStageName);
        const refetched = await getProject(currentProject.id);
        setCurrentProject(refetched);
        appendLog({
          command: `advance ${stageName} -> ${nextStageName}`,
          status: 'AFFIRMATIVE',
          output: `Approved '${stageName}' and advanced to '${nextStageName}'.`,
        });
      } else {
        setActiveWorkspace('development');
        triggerDialogue(AVENGERS_DIALOGUES.finalSuccess);
        appendLog({
          command: `advance ${stageName}`,
          status: 'AFFIRMATIVE',
          output: 'MISSION COMPLETE: All stages approved. Entering Development workspace.',
        });
      }
    } catch (err: any) {
      setErrorMessage(err.message || `Failed to approve stage '${stageName}'.`);
    } finally {
      setIsLoadingStage(false);
    }
  };

  const handleModifyStage = async (stageName: string, modifications: Record<string, any>) => {
    if (!currentProject) return;
    setIsLoadingStage(true);
    try {
      await modifyStage(currentProject.id, stageName, modifications);
      const fresh = await getProject(currentProject.id);
      setCurrentProject(fresh);
      appendLog({
        command: `modify ${stageName}`,
        status: 'ACKNOWLEDGED',
        output: `Operator modifications applied to '${stageName}'.`,
      });
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to save modifications.');
    } finally {
      setIsLoadingStage(false);
    }
  };

  const handleRunAllStages = async () => {
    if (!currentProject) return;
    setIsRunningAll(true);
    setErrorMessage('');
    triggerDialogue(AVENGERS_DIALOGUES.criticalExecution);
    try {
      const completed = await runAllStages(currentProject.id);
      setCurrentProject(completed);
      setActiveWorkspace('development');
      triggerDialogue(AVENGERS_DIALOGUES.finalSuccess);
      appendLog({
        command: 'advance all',
        status: 'AFFIRMATIVE',
        output: 'MISSION COMPLETE: Full orchestration pipeline executed.',
      });
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed during automated pipeline execution.');
    } finally {
      setIsRunningAll(false);
    }
  };

  const handleSelectProject = (p: Project) => {
    setCurrentProject(p);
    setSelectedStageName(p.current_stage || 'research');
    if (p.blueprint || p.status === 'completed') {
      setActiveWorkspace('development');
    } else {
      setActiveWorkspace('design');
    }
  };

  const handleDeleteProject = async (projectId: string) => {
    await deleteProject(projectId);
    if (currentProject?.id === projectId) {
      setCurrentProject(null);
    }
    await refreshProjectsList();
  };

  const handleResetToNew = () => {
    setCurrentProject(null);
    setErrorMessage('');
    setActiveWorkspace('command');
  };

  const wsTheme = WORKSPACE_THEMES[activeWorkspace];
  const activeIssuesCount = issues.filter((i) => i.status !== 'RESOLVED').length;

  return (
    <>
      {!startupDone && (
        <StartupSequence
          authResult={authSuccessPayload}
          onOpenGoogleAuth={() => setIsAuthModalOpen(true)}
          onComplete={(auth, health) => {
            if (auth?.authenticated && auth.user) {
              setAuthUser(auth.user);
              setAuthPrefs(auth.preferences || null);
              if (
                auth.preferences?.theme === 'light' ||
                auth.preferences?.theme === 'dark' ||
                auth.preferences?.theme === 'system'
              ) {
                setTheme(auth.preferences.theme);
              }
            }
            if (health) {
              setSystemHealth(health);
            }
            setStartupDone(true);
          }}
        />
      )}

      {startupDone && (
        <div
          className={`min-h-screen war-room-grid bg-gradient-to-br ${
            resolvedTheme === 'dark' ? wsTheme.darkPageBgClass : wsTheme.pageBgClass
          } text-slate-900 dark:text-slate-100 flex flex-col transition-colors`}
        >
          <Header
            onNewProject={handleResetToNew}
            onOpenProjectsDrawer={() => setIsDrawerOpen(true)}
            onOpenAuth={() => setIsAuthModalOpen(true)}
            onOpenSettings={() => setActiveWorkspace('settings')}
            onNavigateWorkspace={setActiveWorkspace}
            authenticatedUser={authUser}
            activeProjectName={currentProject?.name}
            activeProject={currentProject}
            activeIssuesCount={activeIssuesCount}
            issues={issues}
            operationLogs={operationLogs}
            resolvedTheme={resolvedTheme}
            onToggleTheme={() => setTheme(resolvedTheme === 'dark' ? 'light' : 'dark')}
            activeIdentity={activeIdentity}
            onOpenIdentitySwitcher={() => setIsIdentitySwitcherOpen(true)}
            operatingModeLabel={
              authPrefs?.ai_team?.operating_mode
                ? `MODE: ${authPrefs.ai_team.operating_mode.toUpperCase()}`
                : authUser
                ? 'AUTHENTICATED'
                : 'LOCAL TACTICAL'
            }
          />

          <RedSirenBanner
            issues={issues}
            onNavigateWorkspace={setActiveWorkspace}
            onSelectIssue={(iss) => setSelectedIssue(iss)}
          />

          {contextualBanner && (
            <div className="identity-accent-bg px-4 py-2 text-center text-sm font-mono font-semibold tracking-wider">
              {contextualBanner}
            </div>
          )}

          {errorMessage && (
            <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 pt-4">
              <ErrorAlert message={errorMessage} onRetry={() => setErrorMessage('')} />
            </div>
          )}

          <ProjectsDrawer
            isOpen={isDrawerOpen}
            onClose={() => setIsDrawerOpen(false)}
            onSelectProject={handleSelectProject}
            currentProjectId={currentProject?.id}
          />

          <CommandTerminal
            activeProject={currentProject}
            systemHealth={systemHealth}
            onSelectProject={handleSelectProject}
            onRefreshHealth={(h) => setSystemHealth(h)}
            logs={operationLogs}
            onAppendLog={appendLog}
            onClearLogs={() => setOperationLogs([])}
          />

          <div className="flex-1 flex flex-col lg:flex-row">
            <CommandNavigation
              activeWorkspace={activeWorkspace}
              onSelectWorkspace={setActiveWorkspace}
              issues={issues}
              hasActiveProject={Boolean(currentProject)}
              collapsed={sidebarCollapsed}
              onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
            />

            <main className="flex-1 min-w-0">
              {activeWorkspace === 'command' && (
                <CommandDashboard
                  currentProject={currentProject}
                  projects={projects}
                  issues={issues}
                  systemHealth={systemHealth}
                  preferences={appPrefs}
                  isLoadingStage={isLoadingStage}
                  activeIdentity={activeIdentity}
                  onSelectIdentity={setActiveIdentity}
                  onStartProject={handleStartProject}
                  onSelectProject={handleSelectProject}
                  onNavigateWorkspace={setActiveWorkspace}
                  onUpdatePreferences={updateAppPreferences}
                />
              )}

              {activeWorkspace === 'design' && (
                <DesignWorkspace
                  project={currentProject}
                  departmentName={appPrefs.selectedDepartmentNames.architect}
                  selectedStageName={selectedStageName}
                  onSelectStage={setSelectedStageName}
                  onRunStage={handleRunStage}
                  onApproveStage={handleApproveStage}
                  onModifyStage={handleModifyStage}
                  onRunAllStages={handleRunAllStages}
                  isLoadingStage={isLoadingStage}
                  isRunningAll={isRunningAll}
                  onNavigateWorkspace={setActiveWorkspace}
                />
              )}

              {activeWorkspace === 'development' && (
                <DevelopmentWorkspace
                  project={currentProject}
                  departmentName={appPrefs.selectedDepartmentNames.developer}
                  systemHealth={systemHealth}
                  onRefreshProject={async () => {
                    if (currentProject) {
                      const fresh = await getProject(currentProject.id);
                      setCurrentProject(fresh);
                    }
                  }}
                  onNavigateWorkspace={setActiveWorkspace}
                />
              )}

              {activeWorkspace === 'testing' && (
                <TestingWorkspace
                  project={currentProject}
                  departmentName={appPrefs.selectedDepartmentNames.tester}
                  issues={issues}
                  onRefreshIssues={() => refreshIssues()}
                  onNavigateWorkspace={setActiveWorkspace}
                  onSelectIssueForRepair={(iss) => setSelectedIssue(iss)}
                />
              )}

              {activeWorkspace === 'hulk' && (
                <HulkSmashWorkspace
                  project={currentProject}
                  issues={issues}
                  selectedIssue={selectedIssue}
                  onSelectIssue={(iss) => setSelectedIssue(iss)}
                  onRefreshIssues={() => refreshIssues()}
                  onRefreshProject={async () => {
                    if (currentProject) {
                      const fresh = await getProject(currentProject.id);
                      setCurrentProject(fresh);
                    }
                  }}
                  onNavigateWorkspace={setActiveWorkspace}
                />
              )}

              {activeWorkspace === 'live_progress' && (
                <LiveProgressWorkspace
                  project={currentProject}
                  issues={issues}
                  systemHealth={systemHealth}
                  onNavigateWorkspace={setActiveWorkspace}
                  onRefreshProject={async () => {
                    if (currentProject) {
                      const fresh = await getProject(currentProject.id);
                      setCurrentProject(fresh);
                    }
                  }}
                />
              )}

              {activeWorkspace === 'ai_verification' && (
                <AIVerificationWorkspace
                  user={authUser}
                  onNavigateWorkspace={setActiveWorkspace}
                  onOpenGoogleAuth={() => setIsAuthModalOpen(true)}
                />
              )}

              {activeWorkspace === 'ai_team' && (
                <AITeamWorkspace
                  preferences={appPrefs}
                  onUpdatePreferences={updateAppPreferences}
                  user={authUser}
                  onOpenGoogleAuth={() => setIsAuthModalOpen(true)}
                  onNavigateWorkspace={setActiveWorkspace}
                />
              )}

              {activeWorkspace === 'archive' && (
                <ArchiveWorkspace
                  projects={projects}
                  currentProjectId={currentProject?.id}
                  onSelectProject={handleSelectProject}
                  onDeleteProject={handleDeleteProject}
                  onNavigateWorkspace={setActiveWorkspace}
                />
              )}

              {activeWorkspace === 'settings' && (
                <SettingsWorkspace
                  user={authUser}
                  backendPreferences={authPrefs}
                  appPreferences={appPrefs}
                  theme={theme}
                  onChangeTheme={setTheme}
                  activeIdentity={activeIdentity}
                  onChangeIdentity={(id) => {
                    setActiveIdentity(id);
                    const spec = IDENTITY_MAP[id];
                    appendLog({
                      command: `identity ${id}`,
                      status: 'ACKNOWLEDGED',
                      output: `Global theme switched to ${spec.characterName} — ${spec.identityLabel} (${spec.modeType}).`,
                    });
                  }}
                  onUpdateAppPreferences={updateAppPreferences}
                  onOpenGoogleAuth={() => setIsAuthModalOpen(true)}
                  onUserUpdated={(u) => setAuthUser(u)}
                  onPreferencesUpdated={(p) => setAuthPrefs(p)}
                  onSignedOut={() => {
                    setAuthUser(null);
                    setAuthPrefs(null);
                    setAuthSuccessPayload(null);
                    setCurrentProject(null);
                    setActiveWorkspace('command');
                  }}
                />
              )}
            </main>
          </div>

          <footer className="border-t border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 py-3.5 px-4 text-center text-xs text-slate-500 dark:text-slate-400 font-mono">
            ROGERS STRATEGIC ENGINEERING PLATFORM • {IDENTITY_MAP[activeIdentity].characterName.toUpperCase()} ({IDENTITY_MAP[activeIdentity].identityLabel.toUpperCase()}) • {resolvedTheme.toUpperCase()} MODE
          </footer>
        </div>
      )}

      <IdentitySwitcherDialog
        open={isIdentitySwitcherOpen}
        activeIdentity={activeIdentity}
        onSelectIdentity={(id) => {
          setActiveIdentity(id);
          const spec = IDENTITY_MAP[id];
          appendLog({
            command: `identity ${id}`,
            status: 'ACKNOWLEDGED',
            output: `Global theme switched to ${spec.characterName} — ${spec.identityLabel} (${spec.modeType}).`,
          });
        }}
        onClose={() => setIsIdentitySwitcherOpen(false)}
      />

      <GoogleAuthModal
        isOpen={isAuthModalOpen}
        onClose={() => setIsAuthModalOpen(false)}
        onAuthSuccess={(res) => {
          setAuthSuccessPayload(res);
          setAuthUser(res.user || null);
          setAuthPrefs(res.preferences || null);
        }}
      />
    </>
  );
};

export default App;
