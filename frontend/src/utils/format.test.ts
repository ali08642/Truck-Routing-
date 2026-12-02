import { describe, expect, it } from 'vitest';
import { formatSliderTime, formatZonedEta, getDefaultDeparture } from './format';

describe('timezone formatting', () => {
  it('creates the default departure in the origin timezone', () => {
    expect(
      getDefaultDeparture('America/New_York', new Date('2026-12-03T17:20:00Z'))
    ).toBe('2026-12-03T13:00');
  });

  it('formats checkpoint arrival in the checkpoint timezone with date and abbreviation', () => {
    const label = formatZonedEta('2026-12-03T18:00:00Z', 'America/Chicago');
    expect(label).toContain('Dec 3');
    expect(label).toContain('12:00 PM');
    expect(label).toContain('CST');
  });

  it('formats the forecast timeline in the origin timezone', () => {
    const label = formatSliderTime('2026-12-03T18:00:00Z', 1, 'America/Chicago');
    expect(label).toContain('1:00 PM');
    expect(label).toContain('+1 h');
  });
});
