import React, { useState } from 'react';
import { ArrowRight, Sparkles, Lightbulb } from 'lucide-react';

interface ProjectFormProps {
  onSubmit: (name: string, idea: string) => void;
  isLoading: boolean;
}

const PRESETS = [
  {
    title: 'Tamil AI Document Intelligence',
    idea: 'Build an AI system that allows users to upload Tamil documents, extract text using OCR, search the documents using RAG, and ask questions about the uploaded content.',
  },
  {
    title: 'Fleet Route Optimization Platform',
    idea: 'Real-time GPS routing and battery optimization service for electric delivery vans.',
  },
];

export const ProjectForm: React.FC<ProjectFormProps> = ({ onSubmit, isLoading }) => {
  const [name, setName] = useState('');
  const [idea, setIdea] = useState('');
  const [validationError, setValidationError] = useState('');

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError('');

    if (!name.trim()) {
      setValidationError('Please enter a project name.');
      return;
    }
    if (!idea.trim()) {
      setValidationError('Please describe your project idea.');
      return;
    }

    onSubmit(name.trim(), idea.trim());
  };

  const handleApplyPreset = (presetName: string, presetIdea: string) => {
    setName(presetName);
    setIdea(presetIdea);
    setValidationError('');
  };

  return (
    <div className="max-w-2xl mx-auto my-8 px-4">
      {/* Title & Subtitle */}
      <div className="text-center mb-8">
        <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-blue-600/15 border border-blue-500/30 text-blue-500 text-xs font-mono font-semibold uppercase tracking-wider mb-4">
          <Sparkles className="w-3.5 h-3.5" />
          <span>Strategic Mission Dispatch</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight mb-3">
          Turn your project idea into a technical blueprint.
        </h1>
        <p className="text-[var(--rogers-text-muted)] text-base max-w-lg mx-auto leading-relaxed">
          Provide your high-level concept. ROGERS will execute RECON, architect the system, select the stack, and craft an actionable mission plan.
        </p>
      </div>

      {/* Preset Quick Fill */}
      <div className="mb-6 tactical-panel p-4 rounded-xl border">
        <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-[var(--rogers-text-muted)] mb-2">
          <Lightbulb className="w-3.5 h-3.5 text-red-500" />
          <span>Quick Mission Presets (Click to fill)</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((preset) => (
            <button
              key={preset.title}
              type="button"
              onClick={() => handleApplyPreset(preset.title, preset.idea)}
              className="text-xs text-left px-3 py-1.5 rounded-lg border border-[var(--rogers-border)] bg-[var(--rogers-surface-elevated)]/60 hover:border-blue-500/60 transition-colors font-medium"
            >
              {preset.title}
            </button>
          ))}
        </div>
      </div>

      {/* Main Project Input Form */}
      <form onSubmit={handleSubmit} className="tactical-panel border rounded-2xl p-6 sm:p-8 shadow-xl">
        {validationError && (
          <div className="mb-6 p-3.5 rounded-lg bg-red-600/10 border border-red-500/40 text-red-500 text-sm font-medium">
            {validationError}
          </div>
        )}

        {/* Project Name Input */}
        <div className="mb-6">
          <label htmlFor="projectName" className="block text-sm font-semibold mb-2">
            Mission / Project Name
          </label>
          <input
            id="projectName"
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Tamil AI Document Intelligence"
            disabled={isLoading}
            className="w-full px-4 py-3 rounded-xl bg-[var(--rogers-bg)] border border-[var(--rogers-border)] placeholder:text-[var(--rogers-text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all text-sm font-sans"
          />
        </div>

        {/* Project Idea Input */}
        <div className="mb-8">
          <label htmlFor="projectIdea" className="block text-sm font-semibold mb-2">
            Mission Brief &amp; Objectives
          </label>
          <textarea
            id="projectIdea"
            rows={5}
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            placeholder="Describe what you want to build, target users, key capabilities, or specific constraints..."
            disabled={isLoading}
            className="w-full px-4 py-3 rounded-xl bg-[var(--rogers-bg)] border border-[var(--rogers-border)] placeholder:text-[var(--rogers-text-muted)] focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all text-sm font-sans leading-relaxed resize-y"
          />
        </div>

        {/* Submit Button */}
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={isLoading}
            className="w-full sm:w-auto inline-flex items-center justify-center space-x-2 px-6 py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 active:bg-indigo-700 text-white text-sm font-semibold tracking-wide shadow-lg shadow-indigo-600/25 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
          >
            <span>Start ROGERS</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </form>
    </div>
  );
};
