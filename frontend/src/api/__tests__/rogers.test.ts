import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  deleteProject,
  generateBlueprint,
  getProject,
  logoutSession,
  setCsrfToken,
} from '../rogers';

const mockFetch = vi.fn();

function jsonResponse(data: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 200 ? 'OK' : 'Error',
    json: vi.fn().mockResolvedValue(data),
  } as unknown as Response;
}

describe('ROGERS API request layer', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', mockFetch);
    mockFetch.mockReset();
    setCsrfToken(null);
    document.cookie = 'rogers_csrf=; Max-Age=0; path=/';
  });

  afterEach(() => {
    setCsrfToken(null);
    document.cookie = 'rogers_csrf=; Max-Age=0; path=/';
    vi.unstubAllGlobals();
  });

  it('sends GET requests with credentials included', async () => {
    const project = { id: 'project-1', name: 'Test Project' };
    mockFetch.mockResolvedValue(jsonResponse(project));

    await expect(getProject('project-1')).resolves.toEqual(project);

    expect(mockFetch).toHaveBeenCalledWith(
      '/api/projects/project-1',
      expect.objectContaining({
        credentials: 'include',
      })
    );
  });

  it('attaches the in-memory CSRF token to POST requests', async () => {
    setCsrfToken('memory-token');
    mockFetch.mockResolvedValue(jsonResponse({}));

    await generateBlueprint('project-1');

    expect(mockFetch).toHaveBeenCalledWith(
      '/api/projects/project-1/blueprint',
      expect.objectContaining({
        method: 'POST',
        headers: expect.objectContaining({
          'X-CSRF-Token': 'memory-token',
        }),
      })
    );
  });

  it('falls back to the CSRF cookie when no in-memory token exists', async () => {
    document.cookie = 'rogers_csrf=cookie-token; path=/';
    mockFetch.mockResolvedValue(jsonResponse({}));

    await generateBlueprint('project-1');

    expect(mockFetch).toHaveBeenCalledWith(
      '/api/projects/project-1/blueprint',
      expect.objectContaining({
        headers: expect.objectContaining({
          'X-CSRF-Token': 'cookie-token',
        }),
      })
    );
  });

  it('converts network failures into RogersApiError with status zero', async () => {
    mockFetch.mockRejectedValue(new Error('Network unavailable'));

    await expect(getProject('project-1')).rejects.toMatchObject({
      name: 'RogersApiError',
      status: 0,
      message: expect.stringContaining('Unable to connect'),
    });
  });

  it('extracts string details from backend errors', async () => {
    mockFetch.mockResolvedValue(
      jsonResponse({ detail: 'Project not found' }, 404)
    );

    await expect(getProject('missing')).rejects.toMatchObject({
      name: 'RogersApiError',
      message: 'Project not found',
      status: 404,
    });
  });

  it('formats validation details returned as an array', async () => {
    mockFetch.mockResolvedValue(
      jsonResponse(
        {
          detail: [
            { msg: 'Name is required' },
            { msg: 'Idea is required' },
          ],
        },
        422
      )
    );

    await expect(getProject('invalid')).rejects.toMatchObject({
      name: 'RogersApiError',
      message: 'Name is required; Idea is required',
      status: 422,
    });
  });

  it('handles HTTP 204 responses without parsing JSON', async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 204,
      statusText: 'No Content',
      json: vi.fn(),
    });

    await expect(deleteProject('project-1')).resolves.toBeUndefined();
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it('clears the CSRF token after successful logout', async () => {
    setCsrfToken('session-token');
    mockFetch.mockResolvedValue(jsonResponse({ status: 'logged_out' }));

    await logoutSession();

    expect(mockFetch.mock.calls[0][1]).toEqual(
      expect.objectContaining({
        headers: expect.objectContaining({
          'X-CSRF-Token': 'session-token',
        }),
      })
    );

    mockFetch.mockResolvedValue(jsonResponse({}));
    await generateBlueprint('project-1');

    expect(mockFetch.mock.calls[1][1]).toEqual(
      expect.objectContaining({
        headers: expect.not.objectContaining({
          'X-CSRF-Token': expect.any(String),
        }),
      })
    );
  });
});
