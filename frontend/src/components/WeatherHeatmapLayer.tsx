import React, { useEffect, useRef } from 'react';
import { useMap } from 'react-leaflet';
import L from 'leaflet';
import { HeatmapResponse } from '../types';
import { RISK_COLORS, getRiskFromCode } from '../utils/risk';

interface WeatherHeatmapLayerProps {
  heatmapData: HeatmapResponse | null;
  sliderHour: number;
  showHeatmap: boolean;
}

class RiskCanvasLayer extends L.Layer {
  private mapRef: L.Map | null = null;
  private canvas: HTMLCanvasElement | null = null;
  private data: HeatmapResponse | null = null;
  private hour = 0;
  private visible = true;

  onAdd(map: L.Map): this {
    this.mapRef = map;
    const pane = map.getPane('heatmapPane') ?? map.createPane('heatmapPane');
    pane.style.zIndex = '350';
    this.canvas = L.DomUtil.create('canvas', 'route-risk-heatmap') as HTMLCanvasElement;
    this.canvas.style.position = 'absolute';
    this.canvas.style.pointerEvents = 'none';
    pane.appendChild(this.canvas);
    map.on('moveend zoomend resize', this.redraw);
    this.redraw();
    return this;
  }

  onRemove(map: L.Map): this {
    map.off('moveend zoomend resize', this.redraw);
    this.canvas?.remove();
    this.canvas = null;
    this.mapRef = null;
    return this;
  }

  setFrame(data: HeatmapResponse | null, hour: number, visible: boolean): void {
    this.data = data;
    this.hour = hour;
    this.visible = visible;
    this.redraw();
  }

  private redraw = (): void => {
    const map = this.mapRef;
    const canvas = this.canvas;
    if (!map || !canvas) return;

    const size = map.getSize();
    const pixelRatio = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(size.x * pixelRatio));
    canvas.height = Math.max(1, Math.round(size.y * pixelRatio));
    canvas.style.width = `${size.x}px`;
    canvas.style.height = `${size.y}px`;
    const layerOrigin = map.containerPointToLayerPoint([0, 0]);
    L.DomUtil.setPosition(canvas, layerOrigin);

    const context = canvas.getContext('2d');
    if (!context) return;
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    context.clearRect(0, 0, size.x, size.y);
    if (!this.visible || !this.data) return;

    const frame = this.data.risk[Math.max(0, Math.min(this.hour, this.data.hours))] ?? [];
    const halfLat = this.data.cell_size.lat / 2;
    const halfLon = this.data.cell_size.lon / 2;
    for (let index = 0; index < this.data.cells.length; index++) {
      const code = frame[index] ?? 0;
      const [lat, lon] = this.data.cells[index];
      const northWest = map.latLngToLayerPoint([lat + halfLat, lon - halfLon]);
      const southEast = map.latLngToLayerPoint([lat - halfLat, lon + halfLon]);
      context.globalAlpha = code === 0 ? 0.1 : 0.45;
      context.fillStyle = RISK_COLORS[getRiskFromCode(code)];
      context.fillRect(
        northWest.x - layerOrigin.x,
        northWest.y - layerOrigin.y,
        southEast.x - northWest.x,
        southEast.y - northWest.y
      );
    }
    context.globalAlpha = 1;
  };
}

export const WeatherHeatmapLayer: React.FC<WeatherHeatmapLayerProps> = ({
  heatmapData,
  sliderHour,
  showHeatmap,
}) => {
  const map = useMap();
  const layerRef = useRef<RiskCanvasLayer | null>(null);

  useEffect(() => {
    const layer = new RiskCanvasLayer();
    layer.addTo(map);
    layerRef.current = layer;
    return () => {
      map.removeLayer(layer);
      layerRef.current = null;
    };
  }, [map]);

  useEffect(() => {
    const layer = layerRef.current;
    if (!layer) return;
    const frame = requestAnimationFrame(() => layer.setFrame(heatmapData, sliderHour, showHeatmap));
    return () => cancelAnimationFrame(frame);
  }, [heatmapData, sliderHour, showHeatmap]);

  return null;
};
