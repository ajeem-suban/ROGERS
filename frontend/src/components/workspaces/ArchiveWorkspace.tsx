import React from 'react';
import { FolderArchive, ArrowRight, Trash2 } from 'lucide-react';
import { Project, WorkspaceId } from '../../types';
import { GlassPanel, StatusBadge, WorkspaceHeader } from '../ui/CommandPrimitives';

interface ArchiveWorkspaceProps {
  projects: Project[];
  currentProjectId?: string;
  onSelectProject: (project: Project) => void;
  onDeleteProject: (projectId: string) => Promise<void>;
  onNavigateWorkspace: (ws: WorkspaceId) => void;
}

export const ArchiveWorkspace: React.FC<ArchiveWorkspaceProps> = ({
  projects,
  currentProjectId,
  onSelectProject,
  onDeleteProject,
  onNavigateWorkspace,
}) => {
  return (
    <div className="max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      <WorkspaceHeader
        eyebrow="MISSION ARCHIVE // SAVED ENGINEERING PROJECTS"
        title="Mission Archive"
        description="Browse, resume, or manage all engineering missions stored in your ROGERS workspace."
        accentColor="slate"
        actions={
          <button
            type="button"
            onClick={() => onNavigateWorkspace('command')}
            className="px-4 py-2.5 rounded-xl bg-blue-700 hover:bg-blue-800 text-white text-[15px] font-semibold"
          >
            New Mission
          </button>
        }
      />

      {projects.length === 0 ? (
        <GlassPanel className="p-8 text-center space-y-3">
          <FolderArchive className="w-10 h-10 text-slate-500 mx-auto" />
          <h2 className="text-[20px] font-bold text-slate-900">Archive Empty</h2>
          <p className="text-[15px] text-slate-600">
            Launch your first mission from the Command Center to see it recorded here.
          </p>
        </GlassPanel>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {projects.map((p) => (
            <GlassPanel
              key={p.id}
              className={`p-5 flex flex-col justify-between gap-4 ${
                currentProjectId === p.id ? 'ring-2 ring-blue-600' : ''
              }`}
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-[20px] font-bold text-slate-900 truncate">{p.name}</h3>
                  <StatusBadge tone={p.status === 'completed' ? 'green' : 'blue'}>
                    <span>{p.status}</span>
                  </StatusBadge>
                </div>
                <p className="text-[15px] text-slate-600 line-clamp-2">{p.idea}</p>
                <div className="text-[13px] font-mono text-slate-500">
                  Stage: {p.current_stage || 'research'} • Updated {new Date(p.updated_at).toLocaleDateString()}
                </div>
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-slate-200/80">
                <button
                  type="button"
                  onClick={() => onDeleteProject(p.id)}
                  className="px-3 py-1.5 rounded-lg text-red-700 hover:bg-red-50 text-[14px] font-medium inline-flex items-center gap-1.5"
                >
                  <Trash2 className="w-4 h-4" />
                  <span>Delete</span>
                </button>
                <button
                  type="button"
                  onClick={() => onSelectProject(p)}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-[14px] font-semibold inline-flex items-center gap-1.5"
                >
                  <span>Open Mission</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </GlassPanel>
          ))}
        </div>
      )}
    </div>
  );
};
