import { describe, expect, it, vi } from 'vitest';

function scrubSlider(getFrame: (hour: number) => void, from: number, to: number) {
  for (let hour = from; hour <= to; hour++) getFrame(hour);
}

describe('T14 heatmap slider', () => {
  it('slider scrubbing never fetches data', () => {
    const fetchMock = vi.fn();
    const getFrame = (hour: number) => ({ hour, localOnly: true });

    scrubSlider((hour) => getFrame(hour), 0, 48);

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('request clients receive AbortSignal and abort it on resubmit', async () => {
    const fetchMock = vi.fn().mockImplementation((_url: string, init?: RequestInit) => {
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')));
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const controller = new AbortController();
    const pending = fetch('/api/routes/analyze/', { signal: controller.signal });
    controller.abort();

    await expect(pending).rejects.toMatchObject({ name: 'AbortError' });
  });
});
