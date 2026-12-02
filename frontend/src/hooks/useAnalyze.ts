import { useState, useCallback, useRef, useEffect } from 'react';
import { AnalyzeRequest, AnalyzeResponse, HeatmapResponse, RouteResult } from '../types';
import { analyzeRoutes, fetchWeatherHeatmap, RouteAnalysisError } from '../api/client';

const PROGRESS_STAGES = [
  'Querying highway corridor alternatives...',
  'Sampling high-resolution surface weather...',
  'Evaluating crosswinds against load weight profile...',
  'Aggregating segment risk exposure scores...',
  'Finalizing safety recommendations...',
];

export function useAnalyze() {
  const [data, setData] = useState<AnalyzeResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [loadingMessage, setLoadingMessage] = useState<string>('');
  const [error, setError] = useState<string | null>(null);


  // Heatmap State
  const [heatmapData, setHeatmapData] = useState<HeatmapResponse | null>(null);
  const [isHeatmapLoading, setIsHeatmapLoading] = useState<boolean>(false);
  const [heatmapError, setHeatmapError] = useState<string | null>(null);
  const [showHeatmap, setShowHeatmap] = useState<boolean>(true);
  const [sliderHour, setSliderHour] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);

  const timerRef = useRef<NodeJS.Timeout | null>(null);
  const playTimerRef = useRef<NodeJS.Timeout | null>(null);
  const analyzeControllerRef = useRef<AbortController | null>(null);
  const heatmapControllerRef = useRef<AbortController | null>(null);
  const lastHeatmapRequestRef = useRef<{ result: AnalyzeResponse } | null>(null);

  const clearProgressTimer = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const startProgressCycle = () => {
    clearProgressTimer();
    let index = 0;
    setLoadingMessage(PROGRESS_STAGES[0]);

    const intervalMs = 1000;

    timerRef.current = setInterval(() => {
      index++;
      if (index < PROGRESS_STAGES.length) {
        setLoadingMessage(PROGRESS_STAGES[index]);
      }
    }, intervalMs);
  };

  // Background fetch for the weather heatmap after a successful analyze response
  const triggerHeatmapFetch = useCallback(
    async (analyzeResult: AnalyzeResponse) => {
      heatmapControllerRef.current?.abort();
      const controller = new AbortController();
      heatmapControllerRef.current = controller;
      setIsHeatmapLoading(true);
      setHeatmapError(null);

      try {
        const heatmap = await fetchWeatherHeatmap(
          {
            routes: analyzeResult.routes.map((route) => route.geometry),
            departure_time: analyzeResult.departure_time,
            load_lb: analyzeResult.load_lb,
          },
          controller.signal
        );
        if (controller.signal.aborted) return;
        setHeatmapData(heatmap);
        setSliderHour(0);
      } catch (err: unknown) {
        if (controller.signal.aborted) return;
        setHeatmapError(err instanceof Error ? err.message : 'Weather heatmap could not be loaded.');
      } finally {
        if (!controller.signal.aborted) setIsHeatmapLoading(false);
      }
    },
    []
  );

  const retryHeatmap = useCallback(() => {
    const last = lastHeatmapRequestRef.current;
    if (last) void triggerHeatmapFetch(last.result);
  }, [triggerHeatmapFetch]);

  const executeAnalyze = useCallback(
    async (request: AnalyzeRequest) => {
      analyzeControllerRef.current?.abort();
      heatmapControllerRef.current?.abort();
      const controller = new AbortController();
      analyzeControllerRef.current = controller;
      setIsLoading(true);
      setError(null);
      setIsPlaying(false);
      setHeatmapData(null);
      setHeatmapError(null);
      setIsHeatmapLoading(false);
      startProgressCycle();

      try {
        const result = await analyzeRoutes(request, controller.signal);
        if (controller.signal.aborted) return;
        setData(result);
        setSelectedRouteId(result.recommended_route_id || result.routes[0]?.id || null);

        lastHeatmapRequestRef.current = { result };
        void triggerHeatmapFetch(result);
      } catch (err: unknown) {
        if (controller.signal.aborted) return;
        if (err instanceof RouteAnalysisError) {
          setError(err.message);
        } else if (err instanceof Error) {
          setError(err.message);
        } else {
          setError('An unexpected error occurred while analyzing routes.');
        }
      } finally {
        if (!controller.signal.aborted) {
          clearProgressTimer();
          setIsLoading(false);
          setLoadingMessage('');
        }
      }
    },
    [triggerHeatmapFetch]
  );

  // Play/Pause timer: advances 1 hour every 400 ms, loop at the end
  useEffect(() => {
    if (!isPlaying) {
      if (playTimerRef.current) {
        clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
      return;
    }

    const maxHours = heatmapData?.hours ?? 48;
    playTimerRef.current = setInterval(() => {
      setSliderHour((prev) => (prev >= maxHours ? 0 : prev + 1));
    }, 400);

    return () => {
      if (playTimerRef.current) {
        clearInterval(playTimerRef.current);
        playTimerRef.current = null;
      }
    };
  }, [isPlaying, heatmapData?.hours]);

  useEffect(() => {
    return () => {
      clearProgressTimer();
      analyzeControllerRef.current?.abort();
      heatmapControllerRef.current?.abort();
      if (playTimerRef.current) {
        clearInterval(playTimerRef.current);
      }
    };
  }, []);

  const selectedRoute: RouteResult | null =
    data?.routes.find((r) => r.id === selectedRouteId) ||
    data?.routes.find((r) => r.is_recommended) ||
    data?.routes[0] ||
    null;

  return {
    data,
    selectedRoute,
    selectedRouteId,
    setSelectedRouteId,
    isLoading,
    loadingMessage,
    error,
    setError,
    executeAnalyze,
    retryHeatmap,
    // Heatmap & Time Slider State
    heatmapData,
    isHeatmapLoading,
    heatmapError,
    showHeatmap,
    setShowHeatmap,
    sliderHour,
    setSliderHour,
    isPlaying,
    setIsPlaying,
  };
}
