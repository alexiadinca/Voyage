import type { DestinationCategory } from "@/types/destination";
import type { AdmissionFeeStatus, IndoorOutdoor, POICategory } from "@/types/poi";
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

export type POIRecommendationRequest = {
  destination_slug: string;
  trip_id?: string | null;
  top_k?: number;
  include_all?: boolean;
  categories?: POICategory[] | null;
  crowd_tolerance?: CrowdTolerance | null;
  comfort_preference?: ComfortPreference | null;
  travel_pace?: TravelPace | null;
};

export type POIRecommendationItem = {
  poi_id: string;
  name: string;
  category: POICategory;
  interest_tags: string[];
  latitude: number;
  longitude: number;
  compatibility_score: number;
  is_top_pick: boolean;
  top_pick_rank: number | null;
  is_hidden_gem: boolean;
  rating: number | null;
  review_count: number | null;
  visit_duration_minutes: number;
  admission_cost_eur: number | null;
  admission_fee_status: AdmissionFeeStatus;
  opening_hours: string | null;
  indoor_outdoor: IndoorOutdoor;
  image_url: string | null;
  recommendation_reasons: string[];
  model_version: string;
};

export type POIRecommendationsResponse = {
  destination_slug: string;
  model_version: string;
  is_fallback: boolean;
  ranked_at: string;
  top_k: number;
  total_candidates: number;
  total_returned: number;
  has_place_tags: boolean;
  items: POIRecommendationItem[];
};
