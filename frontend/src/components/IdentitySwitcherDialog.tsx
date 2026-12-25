import React, { useEffect, useState } from 'react';
import { Check, Shield, X } from 'lucide-react';
import {
  IDENTITY_MAP,
  IdentityId,
  IdentityPaletteSpec,
  ROGERS_IDENTITIES,
} from '../design/tokens';
import { AvengerId } from '../types';
import { Button, ConfirmDialog } from './ui/CommandPrimitives';

interface IdentitySwitcherDialogProps {
  open: boolean;
  activeIdentity: IdentityId;
  onSelectIdentity: (id: IdentityId) => void;
  onClose: () => void;
}

const AVENGER_ORDER: AvengerId[] = [
  'steve_rogers',
  'tony_stark',
  'bruce_banner',
  'natasha_romanoff',
  'clint_barton',
  'thor',
];

export const IdentitySwitcherDialog: React.FC<IdentitySwitcherDialogProps> = ({
  open,
  activeIdentity,
  onSelectIdentity,
  onClose,
}) => {
  const [pendingIdentity, setPendingIdentity] = useState<IdentityId | null>(null);

  useEffect(() => {
    if (!open || pendingIdentity) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, pendingIdentity, onClose]);

  if (!open) return null;

  const grouped = AVENGER_ORDER.map((avengerId) => {
    const items = ROGERS_IDENTITIES.filter((i) => i.avengerId === avengerId);
    return {
      avengerId,
      characterName: items[0].characterName,
      department: items[0].department,
      primary: items.find((i) => i.modeType === 'primary')!,
      alternate: items.find((i) => i.modeType === 'alternate')!,
    };
  });

  const pendingSpec: IdentityPaletteSpec | null = pendingIdentity
    ? IDENTITY_MAP[pendingIdentity]
    : null;

  const handleConfirm = () => {
    if (pendingIdentity) {
      onSelectIdentity(pendingIdentity);
      setPendingIdentity(null);
      onClose();
    }
  };

  return (
    <>
      <div
        className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-sm"
        role="presentation"
        onClick={onClose}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="identity-switcher-title"
          className="w-full max-w-4xl max-h-[90vh] overflow-y-auto rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-2xl p-4 sm:p-5 space-y-3.5"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="flex items-start justify-between gap-4 pb-3 border-b border-slate-200 dark:border-slate-800">
            <div className="space-y-1">
              <div className="flex items-center gap-2 text-xs font-mono font-semibold uppercase tracking-wider identity-accent-text">
                <Shield className="w-4 h-4" />
                <span>Global Identity Theme Engine • 12 Operational Modes</span>
              </div>
              <h2
                id="identity-switcher-title"
                className="text-2xl font-command font-bold tracking-wide text-slate-900 dark:text-slate-100"
              >
                Select Operational Identity
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-300">
                Alternate identities change the operational mode and global color system for that Avenger — they do not create additional agents.
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close identity switcher"
              className="p-2 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {grouped.map((group) => (
              <div
                key={group.avengerId}
                className="p-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/50 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="text-base font-command font-bold tracking-wide text-slate-900 dark:text-slate-100">
                      {group.characterName}
                    </div>
                    <div className="text-[11px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      {group.department}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  {[group.primary, group.alternate].map((spec) => {
                    const isActive = activeIdentity === spec.id;
                    return (
                      <button
                        key={spec.id}
                        type="button"
                        onClick={() => {
                          if (!isActive) setPendingIdentity(spec.id);
                        }}
                        className={`text-left p-3 rounded-xl border transition-all space-y-1.5 ${
                          isActive
                            ? 'border-2 identity-accent-border bg-white dark:bg-slate-900 shadow-sm'
                            : 'border-slate-200 dark:border-slate-700 bg-white/80 dark:bg-slate-900/70 hover:border-slate-400 dark:hover:border-slate-500'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1.5">
                          <div className="flex items-center gap-1.5">
                            <span
                              className="w-3 h-3 rounded-full shrink-0"
                              style={{ backgroundColor: spec.primaryHex }}
                            />
                            <span
                              className="w-2 h-2 rounded-full shrink-0 opacity-80"
                              style={{ backgroundColor: spec.secondaryHex }}
                            />
                          </div>
                          {isActive ? (
                            <Check className="w-3.5 h-3.5 identity-accent-text shrink-0" />
                          ) : (
                            <span className="text-[10px] font-mono uppercase text-slate-400">
                              {spec.modeType === 'alternate' ? 'ALT' : 'PRI'}
                            </span>
                          )}
                        </div>
                        <div className="text-xs font-bold text-slate-900 dark:text-slate-100 leading-snug">
                          {spec.identityLabel}
                        </div>
                        <div className="text-[11px] text-slate-500 dark:text-slate-400 line-clamp-2 leading-tight">
                          {spec.description}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>

          <div className="flex justify-end pt-2 border-t border-slate-200 dark:border-slate-800">
            <Button variant="secondary" size="sm" onClick={onClose}>
              Done
            </Button>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(pendingSpec)}
        title={pendingSpec ? `Switch to ${pendingSpec.identityLabel}?` : ''}
        description={
          pendingSpec
            ? `This switches the global ROGERS theme to ${pendingSpec.characterName}'s ${
                pendingSpec.modeType === 'alternate' ? 'alternate operational mode' : 'primary identity'
              } (${pendingSpec.identityLabel}). It does not create or remove any agent.`
            : ''
        }
        confirmLabel="Apply Identity Theme"
        onConfirm={handleConfirm}
        onCancel={() => setPendingIdentity(null)}
      />
    </>
  );
};
