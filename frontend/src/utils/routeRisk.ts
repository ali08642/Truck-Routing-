import { Checkpoint, Risk } from '../types';

export interface RiskSegment {
  points: [number, number][];
  risk: Risk;
}

export function haversineMiles(a: [number, number], b: [number, number]): number {
  const toRad = (value: number) => (value * Math.PI) / 180;
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const dLat = lat2 - lat1;
  const dLon = toRad(b[1] - a[1]);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * 3958.8 * Math.asin(Math.sqrt(h));
}

export function slicePolylineByCheckpointIntervals(
  geometry: [number, number][],
  checkpoints: Checkpoint[],
  totalRouteMiles: number
): RiskSegment[] {
  if (geometry.length < 2 || checkpoints.length === 0) return [];

  const cumulative = [0];
  for (let index = 1; index < geometry.length; index++) {
    cumulative.push(cumulative[index - 1] + haversineMiles(geometry[index - 1], geometry[index]));
  }
  const geometryMiles = cumulative[cumulative.length - 1] || 1;
  const scale = totalRouteMiles > 0 ? totalRouteMiles / geometryMiles : 1;
  const intervals = [...checkpoints].sort((a, b) => a.start_mile - b.start_mile);

  const segments: RiskSegment[] = [];
  let currentPoints: [number, number][] = [geometry[0]];
  let intervalIndex = 0;
  let currentRisk = intervals[0].risk;

  const riskAt = (mile: number): Risk => {
    while (intervalIndex < intervals.length - 1 && mile > intervals[intervalIndex].end_mile) {
      intervalIndex++;
    }
    return intervals[intervalIndex].risk;
  };
  currentRisk = riskAt(0);

  for (let index = 0; index < geometry.length - 1; index++) {
    const first = geometry[index];
    const second = geometry[index + 1];
    const midpointMile = ((cumulative[index] + cumulative[index + 1]) / 2) * scale;
    const nextRisk = riskAt(midpointMile);
    if (nextRisk === currentRisk) {
      currentPoints.push(second);
    } else {
      currentPoints.push(second);
      segments.push({ points: currentPoints, risk: currentRisk });
      currentPoints = [first, second];
      currentRisk = nextRisk;
    }
  }
  if (currentPoints.length >= 2) segments.push({ points: currentPoints, risk: currentRisk });
  return segments;
}

export function intervalTilingCovered(
  checkpoints: Checkpoint[],
  totalRouteMiles: number
): boolean {
  if (checkpoints.length === 0) return false;
  const intervals = [...checkpoints].sort((a, b) => a.start_mile - b.start_mile);
  if (Math.abs(intervals[0].start_mile) > 1e-6) return false;
  if (Math.abs(intervals[intervals.length - 1].end_mile - totalRouteMiles) > 1e-6) return false;
  return intervals.every((interval, index) =>
    index === intervals.length - 1 || Math.abs(interval.end_mile - intervals[index + 1].start_mile) <= 1e-6
  );
}
