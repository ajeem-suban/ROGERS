import React, { useState } from 'react';
import { Terminal, Activity, Cpu, Shield, ChevronRight } from 'lucide-react';
import { createProject, getSystemHealth, listProjects } from '../api/rogers';
import { Project } from '../types';

export interface OperationLogItem {
  id: string;
  timestamp: string;
  command: string;
  status: 'ACKNOWLEDGED' | 'AFFIRMATIVE' | 'NEGATIVE' | 'STANDBY';
  output: string;
}

interface CommandTerminalProps {
  activeProject: Project | null;
  systemHealth: { status: string; active_provider: string } | null;
  onSelectProject: (project: Project) => void;
  onRefreshHealth: (health: { status: string; active_provider: string }) => void;
  logs: OperationLogItem[];
  onAppendLog: (entry: Omit<OperationLogItem, 'id' | 'timestamp'>) => void;
  onClearLogs: () => void;
}

export const CommandTerminal: React.FC<CommandTerminalProps> = ({
  activeProject,
  systemHealth,
  onSelectProject,
  onRefreshHealth,
  logs,
  onAppendLog,
  onClearLogs,
}) => {
  const [input, setInput] = useState('');
  const [isExecuting, setIsExecuting] = useState(false);

  const handleCommand = async (e: React.FormEvent) => {
    e.preventDefault();
    const raw = input.trim();
    if (!raw || isExecuting) return;
    setInput('');

    const [cmdWord, ...rest] = raw.split(/\s+/);
    const cmd = cmdWord.toLowerCase();
    const argStr = rest.join(' ').trim();

    if (cmd === 'clear') {
      onClearLogs();
      return;
    }

    if (cmd === 'help') {
      onAppendLog({
        command: raw,
        status: 'ACKNOWLEDGED',
        output:
          'Directives: status | projects | recon <project_id> | dispatch <name> | <idea> | clear',
      });
      return;
    }

    setIsExecuting(true);
    try {
      if (cmd === 'status') {
        const h = await getSystemHealth();
        onRefreshHealth({ status: h.status, active_provider: h.active_provider });
        onAppendLog({
          command: raw,
          status: 'AFFIRMATIVE',
          output: `SYSTEM=${h.status.toUpperCase()} | PROVIDER=${h.active_provider.toUpperCase()} | VERSION=${h.version}`,
        });
      } else if (cmd === 'projects') {
        const list = await listProjects();
        const preview = list
          .slice(0, 5)
          .map((p) => `${p.name} [${p.id.slice(0, 8)}]`)
          .join(' • ');
        onAppendLog({
          command: raw,
          status: 'AFFIRMATIVE',
          output: `MISSION ARCHIVE: ${list.length} project(s). ${preview || 'None found.'}`,
        });
      } else if (cmd === 'recon') {
        if (!argStr) {
          onAppendLog({
            command: raw,
            status: 'NEGATIVE',
            output: 'Specify a project ID or prefix: recon <project_id>',
          });
        } else {
          const list = await listProjects();
          const match = list.find(
            (p) => p.id === argStr || p.id.startsWith(argStr) || p.name.toLowerCase() === argStr.toLowerCase()
          );
          if (!match) {
            onAppendLog({
              command: raw,
              status: 'NEGATIVE',
              output: `Mission '${argStr}' not found in accessible archive.`,
            });
          } else {
            onSelectProject(match);
            onAppendLog({
              command: raw,
              status: 'AFFIRMATIVE',
              output: `Loaded mission '${match.name}' (${match.status.toUpperCase()}) into workspace.`,
            });
          }
        }
      } else if (cmd === 'dispatch') {
        const parts = argStr.split('|').map((s) => s.trim());
        if (parts.length < 2 || !parts[0] || !parts[1]) {
          onAppendLog({
            command: raw,
            status: 'NEGATIVE',
            output: 'Format: dispatch <Project Name> | <Project Idea>',
          });
        } else {
          const created = await createProject({ name: parts[0], idea: parts[1] });
          onSelectProject(created);
          onAppendLog({
            command: raw,
            status: 'AFFIRMATIVE',
            output: `Mission '${created.name}' initialized (ID: ${created.id.slice(0, 8)}).`,
          });
        }
      } else {
        onAppendLog({
          command: raw,
          status: 'NEGATIVE',
          output: `Unknown directive '${cmdWord}'. Type 'help' for real ROGERS commands.`,
        });
      }
    } catch (err: any) {
      onAppendLog({
        command: raw,
        status: 'NEGATIVE',
        output: err?.message || 'Operation failed.',
      });
    } finally {
      setIsExecuting(false);
    }
  };

  return (
    <section
      aria-label="Strategic Command Terminal and System Intelligence"
      className="max-w-6xl mx-auto w-full px-4 sm:px-6 mt-5"
    >
      {/* Tactical Status Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-3">
        <div className="tactical-panel border rounded-xl px-4 py-2.5 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Activity className="w-4 h-4 text-blue-500" />
            <div>
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--rogers-text-muted)]">
                SYSTEM STATUS
              </div>
              <div className="text-xs font-bold font-mono">
                {systemHealth?.status === 'healthy' ? 'ONLINE // NOMINAL' : 'STANDBY'}
              </div>
            </div>
          </div>
          <span className="w-2.5 h-2.5 rounded-full bg-blue-500 shadow-[0_0_8px_rgba(37,99,235,0.8)]" />
        </div>

        <div className="tactical-panel border rounded-xl px-4 py-2.5 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Cpu className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
            <div>
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--rogers-text-muted)]">
                AI PROVIDER READINESS
              </div>
              <div className="text-xs font-bold font-mono uppercase">
                {systemHealth?.active_provider || 'builtin-expert'}
              </div>
            </div>
          </div>
          <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded bg-emerald-600/15 text-emerald-700 dark:text-emerald-400 border border-emerald-600/30">
            READY
          </span>
        </div>

        <div className="tactical-panel border rounded-xl px-4 py-2.5 flex items-center justify-between">
          <div className="flex items-center gap-2.5 min-w-0">
            <Shield className="w-4 h-4 text-blue-500 shrink-0" />
            <div className="min-w-0">
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--rogers-text-muted)]">
                MISSION STATUS
              </div>
              <div className="text-xs font-bold font-mono truncate">
                {activeProject ? `${activeProject.name} (${activeProject.status.toUpperCase()})` : 'STANDBY — AWAITING DISPATCH'}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Live Command Terminal & Operation Logs */}
      <div className="tactical-panel border rounded-xl overflow-hidden shadow-md">
        <div className="px-4 py-2 border-b border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/60 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs font-mono font-semibold tracking-wider">
            <Terminal className="w-3.5 h-3.5 text-blue-500" />
            <span>COMMAND TERMINAL &amp; OPERATION LOGS</span>
          </div>
          <span className="text-[10px] font-mono text-[var(--rogers-text-muted)]">
            Type &apos;help&apos; • &apos;status&apos; • &apos;projects&apos;
          </span>
        </div>

        <div className="max-h-32 overflow-y-auto px-4 py-2.5 space-y-1.5 font-mono text-xs">
          {logs.length === 0 ? (
            <div className="text-[var(--rogers-text-muted)]">
              [STANDBY] Command terminal ready. All directives execute against live ROGERS APIs.
            </div>
          ) : (
            logs.map((entry) => (
              <div key={entry.id} className="flex flex-col sm:flex-row sm:items-baseline gap-1 sm:gap-2">
                <span className="text-[10px] text-[var(--rogers-text-muted)] shrink-0">
                  [{entry.timestamp}]
                </span>
                <span
                  className={`text-[10px] font-bold px-1.5 py-0.5 rounded shrink-0 w-fit ${
                    entry.status === 'NEGATIVE'
                      ? 'bg-red-600/15 text-red-500'
                      : 'bg-blue-600/15 text-blue-500'
                  }`}
                >
                  {entry.status}
                </span>
                <span className="font-semibold shrink-0">&gt; {entry.command}</span>
                <span className="text-[var(--rogers-text-muted)] break-words">{entry.output}</span>
              </div>
            ))
          )}
        </div>

        <form
          onSubmit={handleCommand}
          className="flex items-center gap-2 border-t border-[var(--rogers-border)] px-3 py-2 bg-[var(--rogers-bg)]/40"
        >
          <ChevronRight className="w-4 h-4 identity-accent-text shrink-0" />
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={isExecuting}
            placeholder="Enter directive (e.g. status, projects, help)..."
            aria-label="ROGERS command terminal input"
            className="flex-1 min-w-0 bg-transparent text-xs font-mono focus:outline-none placeholder:text-[var(--rogers-text-muted)]"
          />
          <button
            type="submit"
            disabled={isExecuting || !input.trim()}
            className="shrink-0 px-3 py-1 rounded-md identity-accent-bg text-[11px] font-mono font-semibold uppercase disabled:opacity-40 transition-colors"
          >
            {isExecuting ? 'EXEC...' : 'EXECUTE'}
          </button>
        </form>
      </div>
    </section>
  );
};
