# ROGERS 2.0 — Design System & UI/UX Architecture

**Date:** 2026-12-24  
**Stack Preserved:** React 18.3 · Vite 6.1 · TypeScript 5.7 · Tailwind CSS 3.4 · `lucide-react` · `clsx` · `tailwind-merge` · Vitest 5  
**Zero new dependencies added.**

---

## 1. External Design Reference Audit

Before modifying any UI, the referenced repositories were evaluated against the existing ROGERS frontend architecture:

| Reference | Stack / Role | Compatibility | Decision |
| --- | --- | --- | --- |
| `Moddingflow/better-design` | Agentic UI/UX guardrails & design direction | Framework-agnostic principles | **Adapted** — Strong visual hierarchy, domain-authentic command aesthetic, zero generic SaaS cards |
| `thakur698/universal-ui-skills` | Responsive layout, accessibility, motion, visual QA rules | Framework-agnostic principles | **Adapted** — Keyboard focus rings, `aria-expanded` / `aria-modal` dialogs, `prefers-reduced-motion`, mobile-first overflow handling |
| `shadcnspace/shadcnspace` | Dashboard layout blocks & navigation composition | React + Tailwind patterns | **Adapted** — Grouped sidebar sections (`Operations` / `Organization`), compact collapsible rail, unified header bar |
| `shadcndashboard/shadcndashboard` | React/Vite dashboard tables & information architecture | Compatible concept (Vite/React) | **Adapted** — Responsive `DataTable` primitive, metric cards driven strictly by real backend data |
| `shadcn-ui/ui` | Accessible primitives & `cn()` class merging | Compatible via `clsx` + `tailwind-merge` | **Adapted** — Added `src/lib/cn.ts` and composable primitives (`Button`, `ConfirmDialog`, `MetricCard`, `ProgressBar`, `EmptyState`, `ErrorState`, `LoadingSkeleton`) without installing Radix/extra packages |
| `arihantcodes/spectrum-ui` | Reusable React component composition | Reference only | **Inspired** — Clean bordered surfaces & pill indicators; skipped heavy deps |
| `Kiranism/next-shadcn-dashboard-starter` | Enterprise dashboard starter (**Next.js**) | **Incompatible** framework (Next.js App Router vs. Vite) | **Reference only** — Borrowed sidebar grouping & operational metric density concepts; did **not** replace Vite |
| `aceternity/ui` | Glass & motion effects | Reference only (heavy framer-motion usage) | **Restrained** — Kept pure CSS backdrop blur & cubic-bezier transitions without adding particle effects or `framer-motion` |
| `itsjwill/motion-primitives-website` | Transition & feedback patterns | Reference only | **Adapted** — Subtle `220ms–240ms` transitions respecting `prefers-reduced-motion` and user toggle |

---

## 2. Typography System

Loaded via Google Fonts in `frontend/index.html` and mapped in `tailwind.config.js`:

- **Command Headings (`font-command`):** `Barlow Condensed` (weights 600, 700, 800) — used for workspace titles, brand wordmark, metric values, and Avenger profile names.
- **Application Content (`font-sans`):** `Plus Jakarta Sans` (weights 400–800) — used for body copy, forms, tables, and descriptions.
- **Technical & Telemetry (`font-mono`):** `JetBrains Mono` (weights 400–700) — used for file paths, logs, stage codes, provider/model indicators, and eyebrows.
- **Accessibility Scaling:** Controlled by `--rogers-font-scale` (`standard: 0.95`, `comfortable: 1.0`, `large: 1.08`).

---

## 3. Centralized 12-Identity Global Theme Engine

Defined in `frontend/src/index.css` using `:root[data-identity="..."]` and `html.dark[data-identity="..."]` paired with typed metadata in `frontend/src/design/tokens.ts` (`ROGERS_IDENTITIES`, `IDENTITY_MAP`, `AVENGER_ALTERNATE_IDENTITY`).

Every identity updates global semantic tokens:
- `--rogers-accent` / `--rogers-accent-hover`
- `--rogers-accent-soft` / `--rogers-accent-border` / `--rogers-accent-text`
- `--rogers-accent-secondary`
- `--rogers-grid`

| # | Avenger | Primary Identity (`data-identity`) | Alternate Operational Mode (`data-identity`) |
| --- | --- | --- | --- |
| 1 | Steve Rogers | **Captain America** (`steve_rogers`) — `#1D4ED8` / `#DC2626` | **Stealth Command** (`steve_rogers_stealth`) — `#1E293B` / `#B91C1C` |
| 2 | Tony Stark | **Iron Man** (`tony_stark`) — `#B91C1C` / `#D97706` | **Arc Systems** (`tony_stark_arc`) — `#0369A1` / `#D97706` |
| 3 | Bruce Banner | **Core Engineering** (`bruce_banner`) — `#15803D` / `#0F766E` | **Hulk Smash Mode** (`hulk_smash`) — `#B91C1C` / `#15803D` |
| 4 | Natasha Romanoff | **Black Widow** (`natasha_romanoff`) — `#C2410C` / `#18181B` | **Red Room Ops** (`natasha_red_room`) — `#9F1239` / `#27272A` |
| 5 | Clint Barton | **Hawkeye** (`clint_barton`) — `#7E22CE` / `#1E293B` | **Ronin Precision** (`clint_ronin`) — `#5B21B6` / `#CA8A04` |
| 6 | Thor | **God of Thunder** (`thor`) — `#A16207` / `#1D4ED8` | **Stormbreaker** (`thor_stormbreaker`) — `#0F766E` / `#1D4ED8` |

> **Design rule:** An alternate identity represents a change in **operational mode and theme** for that Avenger — never the creation of another agent. Switching identities from the Header or Avengers Command Center always prompts for confirmation via `ConfirmDialog`.

---

## 4. Shared Application Shell & UI Primitives

- **`CommandPrimitives.tsx`**: `GlassPanel`, `Button`, `StatusBadge`, `WorkspaceHeader`, `MetricCard`, `ProgressBar`, `EmptyState`, `LoadingSkeleton`, `ErrorState`, `ConfirmDialog`, `DataTable`.
- **`Header.tsx`**: Identity-aware top accent bar, active mission pill, operating mode indicator, global Active Identity switcher button, actionable Notification Center popover (backed by real `issues`, `waiting_approval` stages, and `operationLogs`), Light/Dark toggle, Archive, Settings, Operator profile, New Mission.
- **`CommandNavigation.tsx`**: Smooth collapsible left rail (`256px` ↔ `72px`) with `Operations` and `Organization` groups, persisted state (`rogers_sidebar_collapsed`), accessible `aria-expanded` toggle, and mobile horizontal scroll bar.
- **`IdentitySwitcherDialog.tsx`**: Modal displaying all 12 identities grouped by the 6 Avengers with primary/alternate side-by-side selection and confirmation step.
- **`AvengersCommandCenter.tsx`**: Unified 6-Avenger profile grid showing department, provider/model, status badge, progress bar, current task, output analysis, and primary/alternate identity switch triggers with confirmation.
