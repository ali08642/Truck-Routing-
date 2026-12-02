import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import { AlertCircle, Check, CloudRain, Info, Snowflake, Wind, X } from 'lucide-react';
import { Checkpoint, HeatmapResponse, Place, Risk, RouteResult } from '../types';
import { RISK_COLORS, RISK_LABELS, RISK_ORDER, getDriverLabel, getRiskBadgeStyle } from '../utils/risk';
import { formatViewerEta, formatZonedEta, getRouteLetter } from '../utils/format';
import { slicePolylineByCheckpointIntervals } from '../utils/routeRisk';
import { WeatherHeatmapLayer } from './WeatherHeatmapLayer';
import { TimeSliderBar } from './TimeSliderBar';

interface RouteMapProps {
  origin?: Place;
  destination?: Place;
  routes: RouteResult[];
  selectedRouteId: string | null;
  onSelectRoute: (id: string) => void;
  heatmapData: HeatmapResponse | null;
  isHeatmapLoading: boolean;
  heatmapError: string | null;
  showHeatmap: boolean;
  onToggleHeatmap: () => void;
  sliderHour: number;
  onHourChange: (hour: number) => void;
  isPlaying: boolean;
  onTogglePlay: () => void;
  departureTimeIso?: string;
  originTimeZone: string;
  onRetryHeatmap: () => void;
}

interface SegmentWithRisk {
  points: [number, number][];
  risk: Risk;
}

interface ColoredRoute {
  route: RouteResult;
  segments: SegmentWithRisk[];
}

function haversineMiles(a: [number, number], b: [number, number]): number {
  const toRad = (value: number) => (value * Math.PI) / 180;
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const dLat = lat2 - lat1;
  const dLon = toRad(b[1] - a[1]);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * 3958.8 * Math.asin(Math.sqrt(h));
}


const BoundsFitter: React.FC<{ routes: RouteResult[] }> = ({ routes }) => {
  const map = useMap();
  useEffect(() => {
    const points = routes.flatMap((route) => route.geometry);
    if (points.length) map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 11, animate: true });
  }, [map, routes]);
  return null;
};

const MapInvalidator: React.FC = () => {
  const map = useMap();
  useEffect(() => {
    const timer = setTimeout(() => map.invalidateSize(), 150);
    return () => clearTimeout(timer);
  }, [map]);
  return null;
};

const originIcon = L.divIcon({
  className: 'custom-map-icon',
  html: '<div style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;background:#10b981;border:2px solid #fff;border-radius:50%;color:#fff;font-size:12px;font-weight:700">A</div>',
  iconSize: [28, 28],
  iconAnchor: [14, 14],
});

const destinationIcon = L.divIcon({
  className: 'custom-map-icon',
  html: '<div style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;background:#1e293b;border:2px solid #fff;border-radius:50%;color:#fff;font-size:12px;font-weight:700">B</div>',
  iconSize: [28, 28],
  iconAnchor: [14, 14],
});

interface RiskLinesProps {
  coloredRoutes: ColoredRoute[];
  selectedRouteId: string | null;
  onSelectRoute: (id: string) => void;
}

const RiskLines = React.memo<RiskLinesProps>(({ coloredRoutes, selectedRouteId, onSelectRoute }) => (
  <>
    {coloredRoutes.map(({ route, segments }) => (
      <React.Fragment key={route.id}>
        {segments.map((segment, index) => (
          <Polyline
            key={`${route.id}-risk-${index}`}
            positions={segment.points}
            pathOptions={{
              color: RISK_COLORS[segment.risk],
              weight: route.id === selectedRouteId ? 7 : 4,
              opacity: route.id === selectedRouteId ? 0.95 : 0.7,
              lineCap: 'round',
              lineJoin: 'round',
            }}
            eventHandlers={{ click: () => onSelectRoute(route.id) }}
          />
        ))}
      </React.Fragment>
    ))}
  </>
));

interface CheckpointMarkersProps {
  routes: RouteResult[];
  selectedRouteId: string | null;
  pinnedCheckpointKey: string | null;
  onSelectRoute: (id: string) => void;
  registerMarker: (key: string, marker: L.CircleMarker | null) => void;
  scheduleOpen: (key: string, marker: L.CircleMarker) => void;
  scheduleClose: (key: string) => void;
  openCheckpoint: (key: string, marker: L.CircleMarker, pin: boolean) => void;
  closeCheckpoint: (key: string) => void;
  clearCloseTimer: () => void;
}

const CheckpointMarkers = React.memo<CheckpointMarkersProps>((props) => (
  <>
    {props.routes.flatMap((route) => route.checkpoints.map((checkpoint, index) => {
      const key = `${route.id}:${checkpoint.mile}`;
      const selected = route.id === props.selectedRouteId;
      const badge = getRiskBadgeStyle(checkpoint.risk);
      return (
        <CircleMarker
          key={`${key}:${index}`}
          ref={(marker) => props.registerMarker(key, marker)}
          center={[checkpoint.lat, checkpoint.lon]}
          radius={selected ? 6 : 4}
          pathOptions={{
            fillColor: RISK_COLORS[checkpoint.risk],
            fillOpacity: 1,
            color: '#ffffff',
            weight: selected ? 2 : 1,
          }}
          eventHandlers={{
            mouseover: (event) => props.scheduleOpen(key, event.target as L.CircleMarker),
            mouseout: () => props.scheduleClose(key),
            click: (event) => {
              props.onSelectRoute(route.id);
              props.openCheckpoint(key, event.target as L.CircleMarker, true);
            },
            keydown: (event) => {
              if (event.originalEvent.key === 'Enter' || event.originalEvent.key === ' ') {
                event.originalEvent.preventDefault();
                props.onSelectRoute(route.id);
                props.openCheckpoint(key, event.target as L.CircleMarker, true);
              }
            },
          }}
        >
          <Popup
            className="checkpoint-popup"
            closeButton={false}
            autoClose={false}
            closeOnClick={false}
            autoPan={false}
            eventHandlers={{
              add: (event) => {
                const element = (event.target as L.Popup).getElement();
                element?.addEventListener('mouseenter', props.clearCloseTimer);
                element?.addEventListener('mouseleave', () => props.scheduleClose(key));
              },
            }}
          >
            <div className="p-3 max-w-62.5 text-xs">
              <div className="flex items-start justify-between gap-3 pb-2 border-b border-slate-100">
                <div>
                  <div className="font-semibold text-slate-900">Route {getRouteLetter(route.rank)} · mile {checkpoint.mile}</div>
                  <div className="text-[10px] text-slate-500">{checkpoint.start_mile}–{checkpoint.end_mile} mi risk segment</div>
                </div>
                <button
                  type="button"
                  aria-label="Close checkpoint details"
                  className="p-1 text-slate-500 hover:text-slate-900"
                  onClick={() => props.closeCheckpoint(key)}
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
              <div className="flex items-center justify-between gap-2 pt-2">
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold uppercase border" style={{ backgroundColor: badge.background, color: badge.color, borderColor: badge.border }}>
                  {RISK_LABELS[checkpoint.risk]}
                </span>
                <span className="text-[10px] text-slate-500">
                  {getDriverLabel(checkpoint.driver)}
                </span>
              </div>
              <div className="pt-2 text-[11px] text-slate-700">
                <div>{formatZonedEta(checkpoint.eta, checkpoint.tz)}</div>
                {checkpoint.tz !== Intl.DateTimeFormat().resolvedOptions().timeZone && (
                  <div className="text-[10px] text-slate-400">Your time: {formatViewerEta(checkpoint.eta)}</div>
                )}
              </div>
              {checkpoint.load_rule_applied && (
                <div className="mt-2 p-1.5 bg-amber-50 border border-amber-200 rounded text-[10px] text-amber-900 flex items-center gap-1">
                  <AlertCircle className="w-3 h-3 shrink-0" /> Raised by load rule
                </div>
              )}
              <div className="grid grid-cols-3 gap-1 pt-2 mt-2 border-t border-slate-100 text-[10px] text-center font-mono">
                <div><Wind className="w-3 h-3 mx-auto" /><span>{checkpoint.wind_mph} mph</span></div>
                <div><CloudRain className="w-3 h-3 mx-auto" /><span>{checkpoint.rain_in_hr} in/h</span></div>
                <div><Snowflake className="w-3 h-3 mx-auto" /><span>{checkpoint.snow_in_hr} in/h</span></div>
              </div>
              {props.pinnedCheckpointKey === key && (
                <div className="flex items-center gap-1 mt-2 text-[10px] text-blue-700"><Check className="w-3 h-3" /> Pinned</div>
              )}
            </div>
          </Popup>
        </CircleMarker>
      );
    }))}
  </>
));

interface CheckpointFocusControlsProps {
  routes: RouteResult[];
  getMarker: (key: string) => L.CircleMarker | undefined;
  openCheckpoint: (key: string, marker: L.CircleMarker, pin: boolean) => void;
  scheduleClose: (key: string) => void;
}

const CheckpointFocusControls = React.memo<CheckpointFocusControlsProps>((props) => (
  <div className="sr-only" role="group" aria-label="Route checkpoints">
    {props.routes.flatMap((route) => route.checkpoints.map((checkpoint) => {
      const key = `${route.id}:${checkpoint.mile}`;
      return (
        <button
          key={`checkpoint-focus-${key}`}
          type="button"
          aria-label={`Route ${getRouteLetter(route.rank)}, mile ${checkpoint.mile}, ${RISK_LABELS[checkpoint.risk]} risk`}
          onFocus={() => {
            const marker = props.getMarker(key);
            if (marker) props.openCheckpoint(key, marker, false);
          }}
          onBlur={() => props.scheduleClose(key)}
        >
          Checkpoint {checkpoint.mile}
        </button>
      );
    }))}
  </div>
));

export const RouteMap: React.FC<RouteMapProps> = ({
  origin,
  destination,
  routes,
  selectedRouteId,
  onSelectRoute,
  heatmapData,
  isHeatmapLoading,
  heatmapError,
  showHeatmap,
  onToggleHeatmap,
  sliderHour,
  onHourChange,
  isPlaying,
  onTogglePlay,
  departureTimeIso,
  originTimeZone,
  onRetryHeatmap,
}) => {
  const selectedRoute = useMemo(
    () => routes.find((route) => route.id === selectedRouteId) || routes[0] || null,
    [routes, selectedRouteId]
  );
  const coloredRoutes = useMemo<ColoredRoute[]>(
    () => routes.map((route) => ({
      route,
      segments: slicePolylineByCheckpointIntervals(route.geometry, route.checkpoints, route.distance_miles),
    })),
    [routes]
  );
  const [pinnedCheckpointKey, setPinnedCheckpointKey] = useState<string | null>(null);
  const activeLayerRef = useRef<L.CircleMarker | null>(null);
  const activeKeyRef = useRef<string | null>(null);
  const pinnedKeyRef = useRef<string | null>(null);
  const markerByKeyRef = useRef(new Map<string, L.CircleMarker>());
  const openTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const registerMarker = useCallback((key: string, marker: L.CircleMarker | null) => {
    if (marker) markerByKeyRef.current.set(key, marker);
    else markerByKeyRef.current.delete(key);
  }, []);
  const getMarker = useCallback((key: string) => markerByKeyRef.current.get(key), []);

  useEffect(() => {
    pinnedKeyRef.current = pinnedCheckpointKey;
  }, [pinnedCheckpointKey]);

  const clearOpenTimer = useCallback(() => {
    if (openTimerRef.current) clearTimeout(openTimerRef.current);
    openTimerRef.current = null;
  }, []);
  const clearCloseTimer = useCallback(() => {
    if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
    closeTimerRef.current = null;
  }, []);
  const openCheckpoint = useCallback((key: string, marker: L.CircleMarker, pin: boolean) => {
    clearOpenTimer();
    clearCloseTimer();
    if (activeLayerRef.current && activeLayerRef.current !== marker) activeLayerRef.current.closePopup();
    activeLayerRef.current = marker;
    activeKeyRef.current = key;
    if (pin) {
      pinnedKeyRef.current = key;
      setPinnedCheckpointKey(key);
    }
    marker.openPopup();
  }, [clearCloseTimer, clearOpenTimer]);
  const closeCheckpoint = useCallback((key: string) => {
    if (pinnedKeyRef.current === key) {
      pinnedKeyRef.current = null;
      setPinnedCheckpointKey(null);
    }
    if (activeKeyRef.current === key) {
      activeLayerRef.current?.closePopup();
      activeLayerRef.current = null;
      activeKeyRef.current = null;
    }
  }, []);
  const scheduleClose = useCallback((key: string) => {
    clearCloseTimer();
    closeTimerRef.current = setTimeout(() => {
      if (pinnedKeyRef.current !== key) closeCheckpoint(key);
    }, 2000);
  }, [clearCloseTimer, closeCheckpoint]);
  const scheduleOpen = useCallback((key: string, marker: L.CircleMarker) => {
    clearOpenTimer();
    clearCloseTimer();
    openTimerRef.current = setTimeout(() => {
      if (!pinnedKeyRef.current) openCheckpoint(key, marker, false);
    }, 100);
  }, [clearCloseTimer, clearOpenTimer, openCheckpoint]);

  useEffect(() => () => {
    clearOpenTimer();
    clearCloseTimer();
  }, [clearCloseTimer, clearOpenTimer]);

  const defaultCenter: [number, number] = useMemo(() => {
    if (origin && Number.isFinite(origin.lat) && Number.isFinite(origin.lon)) return [origin.lat, origin.lon];
    if (routes[0]?.geometry[0]) return routes[0].geometry[0];
    return [37.7749, -86.4194];
  }, [origin, routes]);

  return (
    <div className="relative w-full h-full min-h-95 bg-slate-100 overflow-hidden">
      <MapContainer center={defaultCenter} zoom={6} preferCanvas className="w-full h-full z-0" zoomControl={false}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={18}
        />
        <WeatherHeatmapLayer heatmapData={heatmapData} sliderHour={sliderHour} showHeatmap={showHeatmap} />
        <BoundsFitter routes={routes} />
        <MapInvalidator />
        <RiskLines coloredRoutes={coloredRoutes} selectedRouteId={selectedRoute?.id ?? null} onSelectRoute={onSelectRoute} />
        <CheckpointMarkers
          routes={routes}
          selectedRouteId={selectedRoute?.id ?? null}
          pinnedCheckpointKey={pinnedCheckpointKey}
          onSelectRoute={onSelectRoute}
          registerMarker={registerMarker}
          scheduleOpen={scheduleOpen}
          scheduleClose={scheduleClose}
          openCheckpoint={openCheckpoint}
          closeCheckpoint={closeCheckpoint}
          clearCloseTimer={clearCloseTimer}
        />
        {origin && Number.isFinite(origin.lat) && Number.isFinite(origin.lon) && (
          <Marker position={[origin.lat, origin.lon]} icon={originIcon}>
            <Popup><div className="p-2 text-xs"><strong>Origin</strong><div>{origin.resolved_address}</div></div></Popup>
          </Marker>
        )}
        {destination && Number.isFinite(destination.lat) && Number.isFinite(destination.lon) && (
          <Marker position={[destination.lat, destination.lon]} icon={destinationIcon}>
            <Popup><div className="p-2 text-xs"><strong>Destination</strong><div>{destination.resolved_address}</div></div></Popup>
          </Marker>
        )}
      </MapContainer>

      <CheckpointFocusControls routes={routes} getMarker={getMarker} openCheckpoint={openCheckpoint} scheduleClose={scheduleClose} />

      <div className="absolute top-3 left-3 z-10 flex max-w-[min(60%,420px)] flex-wrap gap-1.5" aria-label="Route alternatives">
        {routes.map((route) => (
          <button
            key={`map-chip-${route.id}`}
            type="button"
            onClick={() => onSelectRoute(route.id)}
            aria-pressed={route.id === selectedRoute?.id}
            aria-label={`Route ${route.id}, ${Math.round(route.distance_miles)} miles, ${route.duration_hours.toFixed(1)} hours, worst risk ${RISK_LABELS[route.summary.worst_risk]}`}
            title={route.id}
            className={`flex items-center gap-1.5 border px-2 py-1 text-[10px] font-mono shadow-sm ${route.id === selectedRoute?.id ? 'border-slate-800 bg-white text-slate-900' : 'border-slate-300 bg-white/90 text-slate-600'}`}
          >
            <span className="font-bold">{getRouteLetter(route.rank)}</span>
            <span>{Math.round(route.distance_miles)} mi</span>
            <span>{route.duration_hours.toFixed(1)} h</span>
            <span className="font-semibold" style={{ color: RISK_COLORS[route.summary.worst_risk] }}>{RISK_LABELS[route.summary.worst_risk]}</span>
          </button>
        ))}
      </div>

      <div className="absolute top-3 right-3 sm:top-4 sm:right-4 z-10 bg-white/95 border border-slate-200/80 shadow-lg p-2.5 sm:p-3 max-w-52.5">
        <div className="text-[11px] font-semibold text-slate-800 mb-1.5 flex items-center justify-between">
          <span>Weather Risk Key</span><Info className="w-3.5 h-3.5 text-slate-400" />
        </div>
        <div className="space-y-1">
          {RISK_ORDER.map((risk) => (
            <div key={risk} className="flex items-center justify-between gap-3 text-[11px]">
              <span className="flex items-center gap-2"><span className="w-2.5 h-2.5 shrink-0" style={{ backgroundColor: RISK_COLORS[risk] }} />{RISK_LABELS[risk]}</span>
              {risk === 'no_travel' && <span className="text-[10px] text-slate-400">Hazardous</span>}
            </div>
          ))}
        </div>
      </div>

      <div className="absolute bottom-3 left-3 right-3 sm:left-4 sm:right-4 z-10">
        <TimeSliderBar
          startTimeIso={heatmapData?.start_time || departureTimeIso || ''}
          hours={heatmapData?.hours ?? 48}
          sliderHour={sliderHour}
          onHourChange={onHourChange}
          isPlaying={isPlaying}
          onTogglePlay={onTogglePlay}
          showHeatmap={showHeatmap}
          onToggleHeatmap={onToggleHeatmap}
          isLoading={isHeatmapLoading}
          error={heatmapError}
          originTimeZone={originTimeZone}
          onRetry={onRetryHeatmap}
        />
      </div>
    </div>
  );
};