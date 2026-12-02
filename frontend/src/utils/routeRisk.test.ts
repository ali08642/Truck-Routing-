import { describe, expect, it } from 'vitest';
import { Checkpoint } from '../types';
import { intervalTilingCovered, slicePolylineByCheckpointIntervals } from './routeRisk';

function checkpoint(start: number, end: number, mile: number, risk: Checkpoint['risk']): Checkpoint {
  return {
    lat: 0,
    lon: 0,
    mile,
    start_mile: start,
    end_mile: end,
    segment_miles: end - start,
    eta: '2026-12-03T18:00:00Z',
    tz: 'UTC',
    wind_mph: 10,
    rain_in_hr: 0,
    snow_in_hr: 0,
    risk,
    driver: 'none',
    load_rule_applied: false,
  };
}

describe('route risk slicing', () => {
  it('tiles a straight 100-mile route into edge intervals', () => {
    const geometry: [number, number][] = [[0, 0], [0, 1]];
    const checkpoints = [
      checkpoint(0, 25, 12.5, 'low'),
      checkpoint(25, 75, 50, 'high'),
      checkpoint(75, 100, 87.5, 'severe'),
    ];

    const segments = slicePolylineByCheckpointIntervals(geometry, checkpoints, 100);
    expect(segments.length).toBeGreaterThanOrEqual(2);
    expect(segments[0].points[0]).toEqual([0, 0]);
    expect(segments[segments.length - 1].points.at(-1)?.[1]).toBeCloseTo(1);
    expect(intervalTilingCovered(checkpoints, 100)).toBe(true);
  });

  it('handles tiny edge intervals without gaps', () => {
    const checkpoints = [
      checkpoint(0, 0.01, 0.005, 'low'),
      checkpoint(0.01, 1, 0.505, 'no_travel'),
    ];
    expect(intervalTilingCovered(checkpoints, 1)).toBe(true);
  });

  it('returns no segments for missing geometry or checkpoints', () => {
    expect(slicePolylineByCheckpointIntervals([[0, 0]], [], 10)).toEqual([]);
    expect(slicePolylineByCheckpointIntervals([], [checkpoint(0, 10, 5, 'low')], 10)).toEqual([]);
  });
});
