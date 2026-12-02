import { afterEach, describe, expect, it, vi } from 'vitest';
import { createCheckpointPopupScheduler } from './checkpointPopup';

afterEach(() => vi.useRealTimers());

describe('checkpoint popup timing state machine', () => {
  it('opens after 100 ms and closes 2 s after leave', () => {
    vi.useFakeTimers();
    const scheduler = createCheckpointPopupScheduler(100, 2000);
    const opens: string[] = [];
    const closes: string[] = [];

    scheduler.scheduleOpen('A:25', (key) => opens.push(key));
    vi.advanceTimersByTime(99);
    expect(opens).toEqual([]);
    vi.advanceTimersByTime(1);
    expect(opens).toEqual(['A:25']);

    scheduler.scheduleClose('A:25', (key) => closes.push(key));
    vi.advanceTimersByTime(1999);
    expect(closes).toEqual([]);
    vi.advanceTimersByTime(1);
    expect(closes).toEqual(['A:25']);
  });

  it('re-entry cancels a pending close', () => {
    vi.useFakeTimers();
    const scheduler = createCheckpointPopupScheduler(100, 2000);
    const closes: string[] = [];

    scheduler.scheduleClose('A:25', (key) => closes.push(key));
    vi.advanceTimersByTime(500);
    scheduler.clearClose();
    vi.advanceTimersByTime(2000);
    expect(closes).toEqual([]);
  });

  it('pinning keeps a popup open and click close unpins it', () => {
    vi.useFakeTimers();
    const scheduler = createCheckpointPopupScheduler();
    const closes: string[] = [];

    scheduler.pin('A:25');
    scheduler.scheduleClose('A:25', (key) => closes.push(key));
    vi.advanceTimersByTime(3000);
    expect(closes).toEqual([]);

    scheduler.close('A:25', (key) => closes.push(key));
    expect(closes).toEqual(['A:25']);
  });

  it('only one checkpoint is active at a time', () => {
    const scheduler = createCheckpointPopupScheduler();
    scheduler.pin('A:25');
    scheduler.pin('B:50');
    expect(scheduler.getActiveKey()).toBe('B:50');
    expect(scheduler.getPinnedKey()).toBe('B:50');
  });
});
