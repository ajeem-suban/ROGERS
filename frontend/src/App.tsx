import React, { useEffect, useState } from 'react';
import { Header } from './components/Header';
import { ProjectForm } from './components/ProjectForm';
import { StageStepper } from './components/StageStepper';
import { StageInspector } from './components/StageInspector';
import { BlueprintView } from './components/BlueprintView';
import { ProjectsDrawer } from './components/ProjectsDrawer';
import { ErrorAlert } from './components/ErrorAlert';
import { GoogleAuthModal } from './components/GoogleAuthModal';
import { AccountSettingsModal } from './components/AccountSettingsModal';
import { StartupSequence } from './components/StartupSequence';
import { CommandTerminal, OperationLogItem } from './components/CommandTerminal';
import {
  createProject,
  getProject,
  runStage,
  approveStage,
  modifyStage,
  runAllStages,
} from './api/rogers';
import { AuthMeResponse, Project, StageData, UserPreferences, UserProfilePublic } from './types';

type ViewMode = 'form' | 'pipeline' | 'blueprint' | 'error';

function loadInitialTheme(): 'dark' | 'light' {
  try {
    const saved = window.localStorage.getItem('rogers_theme');
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // ignore storage errors
  }
  return 'dark';
}

export const App: React.FC = () => {
  const [startupDone, setStartupDone] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>(loadInitialTheme);
  const [viewMode, setViewMode] = useState<ViewMode>('form');
  const [currentProject, setCurrentProject] = useState<Project | null>(null);
  const [selectedStageName, setSelectedStageName] = useState<string>('research');
  const [isLoadingStage, setIsLoadingStage] = useState(false);
  const [isRunningAll, setIsRunningAll] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  const [authUser, setAuthUser] = useState<UserProfilePublic | null>(null);
  const [authPrefs, setAuthPrefs] = useState<UserPreferences | null>(null);
  const [authSuccessPayload, setAuthSuccessPayload] = useState<AuthMeResponse | null>(null);
  const [systemHealth, setSystemHealth] = useState<{ status: string; active_provider: string } | null>(null);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    try {
      window.localStorage.setItem('rogers_theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const appendLog = (entry: Omit<OperationLogItem, 'id' | 'timestamp'>) => {
    const now = new Date().toLocaleTimeString([], { hour12: false });
    setOperationLogs((prev) => [
      ...prev.slice(-49),
      { ...entry, id: `${Date.now()}-${Math.random()}`, timestamp: now },
    ]);
  };

  // 1. Start a New Project (Dispatch)
  const handleStartProject = async (name: string, idea: string) => {
    setErrorMessage('');
    try {
      const created = await createProject({ name, idea });
      setCurrentProject(created);
      setSelectedStageName('research');
      setViewMode('pipeline');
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
      appendLog({
        command: 'recon research',
        status: 'AFFIRMATIVE',
        output: 'RECON analysis complete. Awaiting operator review.',
      });
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to initialize project.');
      setViewMode('error');
      appendLog({
        command: `dispatch ${name}`,
        status: 'NEGATIVE',
        output: err.message || 'Mission initialization failed.',
      });
    } finally {
      setIsLoadingStage(false);
    }
  };

  // 2. Select a stage to inspect
  const handleSelectStage = (stageName: string) => {
    setSelectedStageName(stageName);
  };

  // 3. Run or Regenerate a Stage
  const handleRunStage = async (stageName: string, guidance?: string) => {
    if (!currentProject) return;
    setIsLoadingStage(true);
    setErrorMessage('');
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
      if (freshProject.blueprint && stageName === 'development') {
        setViewMode('blueprint');
      }
    } catch (err: any) {
      setErrorMessage(err.message || `Failed to run stage '${stageName}'.`);
      appendLog({
        command: `execute ${stageName}`,
        status: 'NEGATIVE',
        output: err.message || 'Stage execution failed.',
      });
    } finally {
      setIsLoadingStage(false);
    }
  };

  // 4. Approve a Stage and advance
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
        await runStage(currentProject.id, nextStageName);
        const refetched = await getProject(currentProject.id);
        setCurrentProject(refetched);
        appendLog({
          command: `advance ${stageName} -> ${nextStageName}`,
          status: 'AFFIRMATIVE',
          output: `Approved '${stageName}' and advanced to '${nextStageName}'.`,
        });
      } else {
        setViewMode('blueprint');
        appendLog({
          command: `advance ${stageName}`,
          status: 'AFFIRMATIVE',
          output: 'MISSION COMPLETE: All stages approved. Engineering blueprint ready.',
        });
      }
    } catch (err: any) {
      setErrorMessage(err.message || `Failed to approve stage '${stageName}'.`);
    } finally {
      setIsLoadingStage(false);
    }
  };

  // 5. Modify a Stage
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

  // 6. Run all stages automatically
  const handleRunAllStages = async () => {
    if (!currentProject) return;
    setIsRunningAll(true);
    setErrorMessage('');
    try {
      const completed = await runAllStages(currentProject.id);
      setCurrentProject(completed);
      setViewMode('blueprint');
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

  // Switch to project selected from drawer or terminal
  const handleSelectProject = (p: Project) => {
    setCurrentProject(p);
    if (p.blueprint || p.status === 'completed') {
      setViewMode('blueprint');
    } else {
      setViewMode('pipeline');
      setSelectedStageName(p.current_stage || 'research');
    }
  };

  const handleResetToNew = () => {
    setCurrentProject(null);
    setErrorMessage('');
    setViewMode('form');
  };

  const currentStages = currentProject?.stages || {};
  const activeStageData: StageData = currentStages[selectedStageName] || {
    name: selectedStageName,
    label: selectedStageName,
    status: 'pending',
    updated_at: new Date().toISOString(),
  };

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
              if (auth.preferences?.theme === 'light' || auth.preferences?.theme === 'dark') {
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
        <div className="min-h-screen war-room-grid bg-[var(--rogers-bg)] text-[var(--rogers-text)] flex flex-col">
          <Header
            onNewProject={handleResetToNew}
            onOpenProjectsDrawer={() => setIsDrawerOpen(true)}
            onOpenAuth={() => setIsAuthModalOpen(true)}
            onOpenSettings={() => setIsSettingsOpen(true)}
            authenticatedUser={authUser}
            activeProjectName={currentProject?.name}
            theme={theme}
            onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
          />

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

          <main className="flex-1 flex flex-col justify-start">
            {viewMode === 'form' && (
              <ProjectForm onSubmit={handleStartProject} isLoading={isLoadingStage} />
            )}

            {viewMode === 'pipeline' && currentProject && (
              <div className="max-w-5xl mx-auto w-full my-8 px-4 sm:px-6">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <span className="text-xs font-mono text-blue-500 font-semibold uppercase">
                      ACTIVE MISSION CONTROL
                    </span>
                    <h1 className="text-2xl font-bold tracking-tight">
                      {currentProject.name}
                    </h1>
                  </div>
                  <button
                    onClick={() => setViewMode('blueprint')}
                    disabled={!currentProject.blueprint}
                    className="text-xs font-semibold px-3.5 py-1.5 rounded-lg border border-[var(--rogers-border)] bg-[var(--rogers-surface)] hover:bg-[var(--rogers-surface-elevated)] disabled:opacity-40 transition-colors"
                  >
                    View Full Blueprint
                  </button>
                </div>

                <StageStepper
                  stages={currentStages}
                  currentStageName={selectedStageName}
                  onSelectStage={handleSelectStage}
                  onRunAll={handleRunAllStages}
                  isRunningAll={isRunningAll}
                />

                <StageInspector
                  stage={activeStageData}
                  onRun={(guidance) => handleRunStage(selectedStageName, guidance)}
                  onApprove={() => handleApproveStage(selectedStageName)}
                  onModify={(mods) => handleModifyStage(selectedStageName, mods)}
                  isLoading={isLoadingStage || isRunningAll}
                />
              </div>
            )}

            {viewMode === 'blueprint' && currentProject && (
              <BlueprintView
                project={currentProject}
                onNewProject={handleResetToNew}
                onRunStage={handleRunStage}
                onApproveStage={handleApproveStage}
                onModifyStage={handleModifyStage}
                isLoadingStage={isLoadingStage}
                onRefreshProject={async () => {
                  if (currentProject) {
                    const fresh = await getProject(currentProject.id);
                    setCurrentProject(fresh);
                  }
                }}
              />
            )}

            {viewMode === 'error' && (
              <ErrorAlert message={errorMessage} onRetry={handleResetToNew} />
            )}
          </main>

          <footer className="border-t border-[var(--rogers-border)] bg-[var(--rogers-surface)]/80 py-5 text-center text-xs text-[var(--rogers-text-muted)] font-mono">
            ROGERS STRATEGIC COMMAND PLATFORM • BLUE / RED / WHITE TACTICAL INTERFACE • FREE &amp; OPEN-SOURCE
          </footer>
        </div>
      )}

      <GoogleAuthModal
        isOpen={isAuthModalOpen}
        onClose={() => setIsAuthModalOpen(false)}
        onAuthSuccess={(res) => {
          setAuthSuccessPayload(res);
          setAuthUser(res.user || null);
          setAuthPrefs(res.preferences || null);
          setCurrentProject(null);
          setViewMode('form');
        }}
      />

      <AccountSettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        user={authUser}
        preferences={authPrefs}
        theme={theme}
        onChangeTheme={(next) => setTheme(next)}
        onOpenGoogleAuth={() => setIsAuthModalOpen(true)}
        onUserUpdated={(u) => setAuthUser(u)}
        onPreferencesUpdated={(p) => setAuthPrefs(p)}
        onSignedOut={() => {
          setAuthUser(null);
          setAuthPrefs(null);
          setAuthSuccessPayload(null);
          setCurrentProject(null);
          setViewMode('form');
        }}
      />
    </>
  );
};

export default App;
