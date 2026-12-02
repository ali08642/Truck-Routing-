import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from './App';

const mocks = vi.hoisted(() => ({
  executeAnalyze: vi.fn(),
  setSelectedRouteId: vi.fn(),
  retryHeatmap: vi.fn(),
  setShowHeatmap: vi.fn(),
  setSliderHour: vi.fn(),
  setIsPlaying: vi.fn(),
}));

vi.mock('./hooks/useAnalyze', () => ({
  useAnalyze: () => ({
    data: null,
    selectedRouteId: null,
    setSelectedRouteId: mocks.setSelectedRouteId,
    isLoading: false,
    loadingMessage: '',
    error: null,
    executeAnalyze: mocks.executeAnalyze,
    heatmapData: null,
    isHeatmapLoading: false,
    heatmapError: null,
    retryHeatmap: mocks.retryHeatmap,
    showHeatmap: true,
    setShowHeatmap: mocks.setShowHeatmap,
    sliderHour: 0,
    setSliderHour: mocks.setSliderHour,
    isPlaying: false,
    setIsPlaying: mocks.setIsPlaying,
  }),
}));

vi.mock('./components/RouteMap', () => ({ RouteMap: () => null }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('App', () => {
  it('waits for the user to submit before analyzing a route', () => {
    render(<App />);

    expect(mocks.executeAnalyze).not.toHaveBeenCalled();
    expect((screen.getByLabelText('Origin') as HTMLInputElement).disabled).toBe(false);
    expect((screen.getByLabelText('Destination') as HTMLInputElement).disabled).toBe(false);
  });
});
