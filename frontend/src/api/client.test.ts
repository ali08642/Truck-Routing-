import { afterEach, describe, expect, it, vi } from 'vitest';
import { analyzeRoutes, fetchWeatherHeatmap } from './client';
import { AnalyzeResponse, HeatmapResponse } from '../types';

const analyzeResponse = {} as AnalyzeResponse;
const heatmapResponse = {} as HeatmapResponse;

afterEach(() => vi.unstubAllGlobals());

describe('API request contract', () => {
  it('sends local departure input and global spacing to analysis', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => analyzeResponse });
    vi.stubGlobal('fetch', fetchMock);
    const request = {
      origin: 'Atlanta, GA',
      destination: 'Chicago, IL',
      departure_time: '2026-12-03T08:30',
      load_lb: 40000,
      spacing_miles: 25 as const,
    };

    await analyzeRoutes(request);

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    const payload = JSON.parse(init.body as string);
    expect(payload.departure_time).toBe(request.departure_time);
    expect(payload.spacing_miles).toBe(25);
  });

  it('sends route geometries to heatmap analysis', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => heatmapResponse });
    vi.stubGlobal('fetch', fetchMock);
    const request = {
      routes: [[[33.75, -84.39], [41.88, -87.63]]] as [number, number][][],
      departure_time: '2026-12-03T13:30:00Z',
      load_lb: 40000,
    };

    await fetchWeatherHeatmap(request);

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    const payload = JSON.parse(init.body as string);
    expect(payload.routes).toEqual(request.routes);
    expect(payload.departure_time).toBe(request.departure_time);
  });

  it('does not expose raw fetch errors to users', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('secret endpoint response')));
    await expect(
      analyzeRoutes({
        origin: 'A',
        destination: 'B',
        departure_time: '2026-12-03T08:30',
        load_lb: 40000,
        spacing_miles: 'auto',
      })
    ).rejects.toThrow('Could not reach the route analysis service.');
  });
});
