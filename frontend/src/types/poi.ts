export type POICategory =
  | "museum"
  | "landmark"
  | "park"
  | "restaurant"
  | "cafe"
  | "nature"
  | "adventure"
  | "entertainment"
  | "nightlife"
  | "other";

export type AdmissionFeeStatus =
  | "free"
  | "known_amount"
  | "paid_unknown_amount"
  | "unknown";

export type IndoorOutdoor = "indoor" | "outdoor" | "mixed" | "unknown";

export type POIScoreBreakdown = {
  interest_score: number;
  budget_score: number;
  season_score: number;
  data_quality_score: number;
};

export type RecommendedPOI = {
  poi_id: string;
  name: string;
  category: POICategory;
  latitude: number;
  longitude: number;
  recommendation_score: number;
  estimated_cost_eur: number | null;
  admission_fee_status: AdmissionFeeStatus;
  estimated_duration_minutes: number | null;
  opening_hours: string | null;
  indoor_outdoor: IndoorOutdoor;
  website: string | null;
  is_top_recommendation: boolean;
  top_rank: number | null;
  score_breakdown: POIScoreBreakdown;
  recommendation_reasons: string[];
};

export type POIRecommendationRequest = {
  destination_slug?: string | null;
  trip_id?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  budget_per_person_eur?: number | null;
  top_n?: number;
  categories?: POICategory[] | null;
  limit?: number;
};

export type POIRecommendationsResponse = {
  destination_slug: string;
  trip_id: string | null;
  total_evaluated: number;
  top_count: number;
  weights: Record<string, number>;
  top_recommendations: RecommendedPOI[];
  items: RecommendedPOI[];
  source_attribution: string;
};
