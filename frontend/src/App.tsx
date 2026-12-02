/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { lazy, Suspense, useEffect } from 'react';
import { useAnalyze } from './hooks/useAnalyze';
import { TripForm } from './components/TripForm';
import { ResultsPanel } from './components/ResultsPanel';
import { getDefaultDeparture } from './utils/format';
import { Truck, Shield } from 'lucide-react';

const RouteMap = lazy(() => import('./components/RouteMap').then((module) => ({ default: module.RouteMap })));

export default function App() {
  const {
    data,
    selectedRouteId,
    setSelectedRouteId,
    isLoading,
    loadingMessage,
    error,
    executeAnalyze,
    heatmapData,
    isHeatmapLoading,
    heatmapError,
    retryHeatmap,
    showHeatmap,
    setShowHeatmap,
    sliderHour,
    setSliderHour,
    isPlaying,
    setIsPlaying,
  } = useAnalyze();

  // Run initial analysis on mount so preview loads immediately with 3 realistic corridors
  useEffect(() => {
    executeAnalyze({
      origin: 'Atlanta, GA',
      destination: 'Chicago, IL',
      departure_time: getDefaultDeparture(),
      load_lb: 40000,
      spacing_miles: 'auto',
    });
  }, [executeAnalyze]);

  return (
    <div className="flex flex-col h-screen w-screen bg-slate-50 text-slate-900 overflow-hidden select-none">
      {/* Top Navigation Bar: Logistics Dashboard Header */}
      <header className="h-14 border-b border-slate-200 bg-white px-4 lg:px-6 flex items-center justify-between gap-4 shrink-0 z-20">
        {/* Zone 1: Brand Wordmark */}
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-slate-900 text-white flex items-center justify-center shrink-0 shadow-xs">
            <Truck className="w-4 h-4 text-blue-400" />
          </div>
          <span className="font-bold text-sm tracking-tight text-slate-900 whitespace-nowrap">
            Weather-Aware Truck Routing
          </span>
        </div>

        {/* Zone 2: Navigation / System Scope */}
        <nav className="hidden md:flex items-center gap-6 text-xs font-medium text-slate-600">
          <span className="text-slate-900 font-semibold flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-blue-600" />
            Corridor Risk Engine
          </span>
          <span className="text-slate-400">|</span>
          <span className="text-slate-500">FMCSA Weather-Load Compliance</span>
        </nav>

        {/* Zone 3: Live backend status */}
        <div className="flex items-center gap-2 shrink-0">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-emerald-200 bg-emerald-50 text-[11px] font-mono font-medium text-emerald-700">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
            Live API
          </span>
        </div>
      </header>

      {/* Main Layout Area
          Desktop: Left sidebar (~420px, scrollable) with form on top, results below; map fills rest.
          Mobile: Stacked, map first.
      */}
      <div className="flex-1 flex flex-col lg:flex-row overflow-hidden relative">
        {/* Left Sidebar: Form & Results */}
        <aside
          className="w-full lg:w-105 lg:shrink-0 flex flex-col h-full bg-white border-t lg:border-t-0 lg:border-r border-slate-200 order-last lg:order-first z-10 overflow-hidden shadow-xs"
          aria-label="Trip Configuration and Corridor Results"
        >
          <div className="flex-1 overflow-y-auto p-4 lg:p-5 space-y-6">
            {/* Form Section */}
            <div>
              <div className="mb-3">
                <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wider font-mono">
                  Trip Parameters
                </h2>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  Route alternatives calculated against forecasted precipitation & crosswinds.
                </p>
              </div>

              <TripForm
                onSubmit={executeAnalyze}
                isLoading={isLoading}
                loadingMessage={loadingMessage}
                initialOrigin={data?.origin?.query || 'Atlanta, GA'}
                initialDestination={data?.destination?.query || 'Chicago, IL'}
                initialLoadLb={data?.load_lb || 40000}
                initialSpacing={data?.spacing_requested || 'auto'}
                resolvedOrigin={data?.origin.resolved_address}
                resolvedDestination={data?.destination.resolved_address}
              />
            </div>

            <div className="h-px bg-slate-200" role="separator" />

            {/* Results Section */}
            <div>
              <div className="mb-3">
                <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wider font-mono">
                  Corridor Analysis
                </h2>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  Ranked by cumulative severe weather exposure along route mileage.
                </p>
              </div>

              <ResultsPanel
                data={data}
                selectedRouteId={selectedRouteId}
                onSelectRoute={setSelectedRouteId}
                error={error}
                isLoading={isLoading}
              />
            </div>
          </div>
        </aside>

        {/* Map Viewport Area: Mobile: First; Desktop: Remaining flex space */}
        <main
          className="flex-1 h-[45vh] lg:h-full relative order-first lg:order-last overflow-hidden"
          aria-label="Interactive Route Map"
        >
          <Suspense fallback={<div className="h-full min-h-95 bg-slate-100" aria-label="Loading map" />}>
            <RouteMap
              origin={data?.origin}
              destination={data?.destination}
              routes={data?.routes || []}
              selectedRouteId={selectedRouteId}
              onSelectRoute={setSelectedRouteId}
              heatmapData={heatmapData}
              isHeatmapLoading={isHeatmapLoading}
              heatmapError={heatmapError}
              showHeatmap={showHeatmap}
              onToggleHeatmap={() => setShowHeatmap(!showHeatmap)}
              sliderHour={sliderHour}
              onHourChange={setSliderHour}
              isPlaying={isPlaying}
              onTogglePlay={() => setIsPlaying(!isPlaying)}
              departureTimeIso={data?.departure_time}
              originTimeZone={data?.origin_tz || 'America/New_York'}
              onRetryHeatmap={retryHeatmap}
            />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
