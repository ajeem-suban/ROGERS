import React, { useState } from 'react';
import { Compass, Layers, CheckCircle2, FileText, ArrowRight } from 'lucide-react';
import { Project, StageData, WorkspaceId } from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';
import { StageStepper } from '../StageStepper';
import { StageInspector } from '../StageInspector';

interface DesignWorkspaceProps {
  project: Project | null;
  departmentName: string;
  selectedStageName: string;
  onSelectStage: (stageName: string) => void;
  onRunStage: (stageName: string, guidance?: string) => Promise<void>;
  onApproveStage: (stageName: string) => Promise<void>;
  onModifyStage: (stageName: string, modifications: Record<string, any>) => Promise<void>;
  onRunAllStages: () => Promise<void>;
  isLoadingStage: boolean;
  isRunningAll: boolean;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
}

export const DesignWorkspace: React.FC<DesignWorkspaceProps> = ({
  project,
  departmentName,
  selectedStageName,
  onSelectStage,
  onRunStage,
  onApproveStage,
  onModifyStage,
  onRunAllStages,
  isLoadingStage,
  isRunningAll,
  onNavigateWorkspace,
}) => {
  const [subTab, setSubTab] = useState<'stages' | 'specifications'>('stages');

  if (!project) {
    return (
      <div className="max-w-6xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <WorkspaceHeader
          eyebrow={`DESIGN & ARCHITECTURE // ${departmentName.toUpperCase()}`}
          title="Design & Architecture Studio"
          description="Select or launch a mission in the Command Center to begin requirements engineering, system design, and architecture planning."
          accentColor="slate"
        />
        <GlassPanel variant="design" className="p-8 text-center space-y-4">
          <Compass className="w-10 h-10 text-slate-600 mx-auto" />
          <h2 className="text-[22px] font-bold text-slate-900">No Active Mission Selected</h2>
          <p className="text-[15px] text-slate-600 max-w-lg mx-auto">
            Create a new project or load one from the Mission Archive to inspect and approve architecture stages.
          </p>
          <button
            type="button"
            onClick={() => onNavigateWorkspace('command')}
            className="px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-[15px] font-semibold inline-flex items-center gap-2"
          >
            <span>Go to Command Center</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </GlassPanel>
      </div>
    );
  }

  const stages = project.stages || {};
  const activeStageData: StageData = stages[selectedStageName] || {
    name: selectedStageName,
    label: selectedStageName,
    status: 'pending',
    updated_at: new Date().toISOString(),
  };

  const blueprint = project.blueprint;

  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow={`DESIGN & ARCHITECTURE // ${departmentName.toUpperCase()}`}
        title={project.name}
        description="White-studio engineering workspace for research, requirements, architecture diagrams, technology selection, and operator approvals."
        accentColor="slate"
        badge={
          <StatusBadge tone={blueprint ? 'green' : 'neutral'}>
            <CheckCircle2 className="w-3.5 h-3.5" />
            <span>{blueprint ? 'Blueprint Ready' : 'In Planning'}</span>
          </StatusBadge>
        }
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSubTab('stages')}
              className={`px-4 py-2 rounded-xl text-[14px] font-semibold transition-colors ${
                subTab === 'stages'
                  ? 'bg-slate-800 text-white'
                  : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50'
              }`}
            >
              Mission Stages
            </button>
            <button
              type="button"
              onClick={() => setSubTab('specifications')}
              className={`px-4 py-2 rounded-xl text-[14px] font-semibold transition-colors ${
                subTab === 'specifications'
                  ? 'bg-slate-800 text-white'
                  : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50'
              }`}
            >
              Technical Specs
            </button>
          </div>
        }
      />

      {subTab === 'stages' && (
        <div className="space-y-5">
          <GlassPanel variant="design" className="p-5">
            <StageStepper
              stages={stages}
              currentStageName={selectedStageName}
              onSelectStage={onSelectStage}
              onRunAll={onRunAllStages}
              isRunningAll={isRunningAll}
            />
          </GlassPanel>

          <GlassPanel variant="design" className="p-5">
            <StageInspector
              stage={activeStageData}
              onRun={(guidance) => onRunStage(selectedStageName, guidance)}
              onApprove={() => onApproveStage(selectedStageName)}
              onModify={(mods) => onModifyStage(selectedStageName, mods)}
              isLoading={isLoadingStage || isRunningAll}
            />
          </GlassPanel>
        </div>
      )}

      {subTab === 'specifications' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <GlassPanel variant="design" className="p-6 space-y-4">
            <div className="flex items-center gap-2.5">
              <FileText className="w-5 h-5 text-slate-700" />
              <h2 className="text-[20px] font-bold text-slate-900">Requirements & Summary</h2>
            </div>
            {blueprint ? (
              <div className="space-y-4 text-[15px] text-slate-700">
                <p className="leading-relaxed">{blueprint.summary}</p>
                <div className="space-y-2">
                  <h3 className="text-sm font-mono font-semibold text-slate-500">CORE REQUIREMENTS</h3>
                  <ul className="space-y-1.5 list-disc pl-5">
                    {blueprint.requirements.map((req, idx) => (
                      <li key={idx}>{req}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <p className="text-[15px] text-slate-600">
                Approve the pipeline stages or run all stages to generate the complete technical specification.
              </p>
            )}
          </GlassPanel>

          <GlassPanel variant="design" className="p-6 space-y-4">
            <div className="flex items-center gap-2.5">
              <Layers className="w-5 h-5 text-slate-700" />
              <h2 className="text-[20px] font-bold text-slate-900">Architecture & Tech Stack</h2>
            </div>
            {blueprint ? (
              <div className="space-y-4 text-[15px] text-slate-700">
                <p className="leading-relaxed">{blueprint.architecture.description}</p>
                <div className="grid grid-cols-2 gap-3 text-[14px]">
                  <div className="p-3 rounded-xl bg-stone-50 border border-stone-200">
                    <div className="text-xs font-mono text-slate-500">FRONTEND</div>
                    <div className="font-semibold text-slate-900 mt-0.5">{blueprint.tech_stack.frontend}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-stone-50 border border-stone-200">
                    <div className="text-xs font-mono text-slate-500">BACKEND</div>
                    <div className="font-semibold text-slate-900 mt-0.5">{blueprint.tech_stack.backend}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-stone-50 border border-stone-200">
                    <div className="text-xs font-mono text-slate-500">DATABASE</div>
                    <div className="font-semibold text-slate-900 mt-0.5">{blueprint.tech_stack.database}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-stone-50 border border-stone-200">
                    <div className="text-xs font-mono text-slate-500">AI ENGINE</div>
                    <div className="font-semibold text-slate-900 mt-0.5">{blueprint.tech_stack.ai}</div>
                  </div>
                </div>
                <div>
                  <h3 className="text-sm font-mono font-semibold text-slate-500 mb-2">SYSTEM COMPONENTS</h3>
                  <div className="flex flex-wrap gap-2">
                    {blueprint.architecture.components.map((comp, i) => (
                      <span
                        key={i}
                        className="px-3 py-1 rounded-full bg-slate-100 border border-slate-200 text-sm text-slate-800 font-medium"
                      >
                        {comp}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-[15px] text-slate-600">
                Architecture details will appear here once the blueprint is synthesized.
              </p>
            )}
          </GlassPanel>
        </div>
      )}
    </div>
  );
};
