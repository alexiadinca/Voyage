import type { DestinationCategory } from "@/types/destination";
import type { ClimatePreference } from "@/types/profile";
import type { TripTravelGroup } from "@/types/trip";

export type WeatherCoverage = "forecast" | "partial_forecast" | "historical" | "unavailable";

export type WeatherCondition =
  | "clear"
  | "partly_cloudy"
  | "cloudy"
  | "fog"
  | "drizzle"
  | "rain"
  | "heavy_rain"
  | "snow"
  | "thunderstorm"
  | "historical_average"
  | "unavailable";

export type MarineSummary = {
  sea_surface_temp_c: number | null;
  wave_height_max_m: number | null;
  swell_wave_height_max_m: number | null;
};

export type SnowSummary = {
  snowfall_sum_cm: number | null;
  snow_depth_cm: number | null;
};

/** Body of `POST /api/v1/weather/trip-preview`. Backend enforces `extra="forbid"`. */
export type WeatherTripPreviewRequest = {
  start_date: string;
  end_date: string;
  destination_ids?: string[] | null;
  category?: DestinationCategory | null;
  climate_preference?: ClimatePreference | null;
  travel_group?: TripTravelGroup | null;
  children_count: number;
  winter_sports_interest?: number | null;
};

/** Weather preview and trip-aware suitability score for one destination. */
export type WeatherTripPreviewItem = {
  destination_id: string;
  slug: string;
  coverage: WeatherCoverage;
  fetched_at: string | null;
  is_stale: boolean;
  provider_error: boolean;
  temp_min_c: number | null;
  temp_max_c: number | null;
  avg_temp_c: number | null;
  precip_prob_max_pct: number | null;
  rainy_days_count: number | null;
  typical_rainy_days_per_month: number | null;
  dominant_condition: WeatherCondition;
  dominant_label: string;
  weather_score: number;
  suits_preference: boolean;
  summary_text: string;
  highlights: string[];
  marine: MarineSummary | null;
  snow: SnowSummary | null;
};

/** Response from `POST /api/v1/weather/trip-preview`. */
export type WeatherTripPreviewResponse = {
  start_date: string;
  end_date: string;
  items: WeatherTripPreviewItem[];
};
