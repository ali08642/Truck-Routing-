export type Risk = "low" | "moderate" | "high" | "severe" | "no_travel";
export type SpacingMiles = "auto" | 10 | 25 | 50;

export interface Checkpoint {
  lat: number;
  lon: number;
  mile: number;
  start_mile: number;
  end_mile: number;
  segment_miles: number;
  eta: string;
  tz: string;
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  risk: Risk;
  driver: "none" | "wind" | "rain" | "snow" | "load";
  load_rule_applied: boolean;
}

export interface RouteResult {
  id: string;
  rank: number;
  is_recommended: boolean;
  distance_miles: number;
  duration_hours: number;
  spacing_miles: number;
  geometry: [number, number][]; /* [lat, lon] */
  summary: {
    miles_by_risk: Record<Risk, number>;
    avg_risk: number; /* 0-4 */
    worst_risk: Risk;
  };
  checkpoints: Checkpoint[];
}

export interface Place {
  query: string;
  resolved_address: string;
  lat: number;
  lon: number;
}

export interface AnalyzeResponse {
  origin: Place;
  destination: Place;
  origin_tz: string;
  departure_time: string;
  load_lb: number;
  spacing_requested: SpacingMiles;
  spacing_used: number;
  recommended_route_id: string;
  fastest_route_id: string;
  vs_fastest: {
    extra_hours: number;
    severe_miles_avoided: number;
    high_miles_avoided: number;
    no_travel_miles_avoided: number;
  };
  decided_by: string;
  explanation: string;
  warnings: string[];
  routes: RouteResult[];
}

export interface AnalyzeRequest {
  origin: string;
  destination: string;
  departure_time: string;
  load_lb: number;
  spacing_miles: SpacingMiles;
}

export interface HeatmapResponse {
  start_time: string;
  hours: number;
  cell_size: { lat: number; lon: number };
  cells: [number, number][]; // [lat, lon] centres
  risk: number[][]; // risk[h][i] = risk of cell i, h hours after start_time. 0=Low 1=Moderate 2=High 3=Severe 4=No Travel.
}

export interface HeatmapRequest {
  routes: [number, number][][];
  departure_time: string;
  load_lb: number;
}

export interface ApiErrorResponse {
  detail?: string;
  [field: string]: string | string[] | undefined;
}

