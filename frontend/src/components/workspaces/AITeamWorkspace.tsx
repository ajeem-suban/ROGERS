import React from 'react';
import { CheckCircle2, Users } from 'lucide-react';
import { DEPARTMENT_NAMING_PROPOSALS, RogersAppPreferences } from '../../design/tokens';
import { UserProfilePublic, WorkspaceId } from '../../types';
import { GlassPanel, WorkspaceHeader } from '../ui/CommandPrimitives';
import { AITeamConfigPanel } from '../AITeamConfigPanel';

interface AITeamWorkspaceProps {
  preferences: RogersAppPreferences;
  onUpdatePreferences: (partial: Partial<RogersAppPreferences>) => void;
  user?: UserProfilePublic | null;
  onOpenGoogleAuth?: () => void;
  onNavigateWorkspace?: (ws: WorkspaceId) => void;
}

export const AITeamWorkspace: React.FC<AITeamWorkspaceProps> = ({
  preferences,
  onUpdatePreferences,
  user,
  onOpenGoogleAuth,
  onNavigateWorkspace,
}) => {
  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="AI TEAM & DIVISIONS // MULTI-MODEL ORCHESTRATION"
        title="AI Team & Department Identity"
        description="Configure your local, online, or hybrid AI engineering team and review Avengers-inspired department naming proposals."
        accentColor="blue"
      />

      {/* Department Naming Proposals (for user selection/approval) */}
      <GlassPanel className="p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2.5">
          <Users className="w-5 h-5 text-blue-700 dark:text-blue-400" />
          <div>
            <h2 className="text-[20px] font-bold text-slate-900 dark:text-slate-100">
              Avengers Department Naming Proposals
            </h2>
            <p className="text-[14px] text-slate-600 dark:text-slate-300">
              Choose how each engineering division is labeled across ROGERS workspaces. Functional role titles always remain clear.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {DEPARTMENT_NAMING_PROPOSALS.map((dept) => {
            const currentChoice = preferences.selectedDepartmentNames[dept.roleKey];
            return (
              <div
                key={dept.roleKey}
                className="p-4 rounded-xl bg-white/95 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-700 space-y-3"
              >
                <div className="text-xs font-mono font-semibold text-blue-700 dark:text-blue-400">
                  FUNCTIONAL ROLE: {dept.functionalTitle.toUpperCase()}
                </div>
                <div className="space-y-2">
                  {dept.options.map((opt) => {
                    const selected = currentChoice === opt.divisionName;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() =>
                          onUpdatePreferences({
                            selectedDepartmentNames: {
                              ...preferences.selectedDepartmentNames,
                              [dept.roleKey]: opt.divisionName,
                            },
                          })
                        }
                        className={`w-full text-left p-3 rounded-xl border transition-colors ${
                          selected
                            ? 'bg-blue-50 dark:bg-blue-950/60 border-blue-400 dark:border-blue-500'
                            : 'bg-slate-50/90 dark:bg-slate-800/80 border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[14px] font-bold text-slate-900 dark:text-slate-100">
                            {opt.divisionName}
                          </span>
                          {selected && <CheckCircle2 className="w-4 h-4 text-blue-700 dark:text-blue-400 shrink-0" />}
                        </div>
                        <div className="text-[12px] font-mono text-slate-600 dark:text-slate-400 mt-0.5">
                          Inspiration: {opt.inspiration}
                        </div>
                        <p className="text-[13px] text-slate-700 dark:text-slate-300 mt-1">{opt.rationale}</p>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </GlassPanel>

      {/* Existing AI Team Configuration */}
      <GlassPanel className="p-5 sm:p-6">
        <AITeamConfigPanel
          user={user}
          onOpenGoogleAuth={onOpenGoogleAuth}
          onNavigateWorkspace={onNavigateWorkspace}
        />
      </GlassPanel>
    </div>
  );
};
