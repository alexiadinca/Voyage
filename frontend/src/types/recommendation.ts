import type { DestinationCategory } from "@/types/destination";
import type {
  ClimatePreference,
  ComfortPreference,
  CrowdTolerance,
  TravelPace,
} from "@/types/profile";

export type RecommendationBudgetFit = "within" | "above";
export type RecommendationSeasonalSource = "historical_monthly_climate" | "annual_climate_average";

export type DestinationRecommendationRequest = {
  start_date: string;
  end_date: string;
  budget_eur: number;
  traveler_count: number;
  category?: DestinationCategory | null;
  climate_preference?: ClimatePreference | null;
  comfort_preference?: ComfortPreference | null;
  crowd_tolerance?: CrowdTolerance | null;
  travel_pace?: TravelPace | null;
};

export type RecommendationClimateSummary = {
  months: number[];
  avg_temp_c: number;
  rainy_days: number;
};

export type DestinationRecommendationItem = {
  destination_id: string;
  slug: string;
  city: string;
  country: string;
  primary_category: DestinationCategory;
  compatibility_score: number;
  estimated_cost_eur: number;
  indicative_daily_cost_eur: number;
  budget_fit: RecommendationBudgetFit;
  climate: RecommendationClimateSummary | null;
  recommendation_reasons: string[];
  model_version: string;
};

export type DestinationRecommendationsResponse = {
  model_version: string;
  is_fallback: boolean;
  ranked_at: string;
  seasonal_source: RecommendationSeasonalSource;
  trip_days: number;
  budget_eur: number;
  traveler_count: number;
  total: number;
  items: DestinationRecommendationItem[];
};
