import { describe, it, expect, afterEach } from 'vitest';
import '@testing-library/jest-dom/vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { DeliveryPanel } from '../DeliveryPanel';

describe('DeliveryPanel Avengers-v2 eligibility', () => {
  afterEach(() => cleanup());

  it('enables Create Delivery Package when avengers_v2 is COMPLETED and APPROVED', () => {
    const project = {
      id: 'proj-av-ok',
      name: 'AvengersVerified',
      idea: 'Build calculator',
      status: 'completed',
      created_at: '2026-12-24T00:00:00Z',
      updated_at: '2026-12-24T00:00:00Z',
      stages: {},
      mission_state: {
        avengers_v2: {
          status: 'COMPLETED',
          final_verdict: 'APPROVED',
        },
      },
    };

    render(<DeliveryPanel project={project as any} />);
    const btn = screen.getByRole('button', { name: /Create Delivery Package/i });
    expect(btn).toBeEnabled();
    expect(screen.getByText(/Avengers v2 workflow completed and approved by Steve Rogers/i)).toBeInTheDocument();
  });

  it('keeps Create Delivery Package disabled when neither blueprint tasks nor avengers_v2 passed', () => {
    const project = {
      id: 'proj-av-pending',
      name: 'PendingProj',
      idea: 'Build app',
      status: 'created',
      created_at: '2026-12-24T00:00:00Z',
      updated_at: '2026-12-24T00:00:00Z',
      stages: {},
      mission_state: {
        avengers_v2: {
          status: 'BLOCKED',
          final_verdict: 'REJECTED',
        },
      },
    };

    render(<DeliveryPanel project={project as any} />);
    const btn = screen.getByRole('button', { name: /Create Delivery Package/i });
    expect(btn).toBeDisabled();
  });
});
