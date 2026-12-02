import type { DestinationCategory } from "@/types/destination";
import type { InterestScores } from "@/types/profile";

export type DestinationAffordability = {
  indicative_daily_cost_eur: number;
  accommodation_economy_eur: number;
  accommodation_standard_eur: number;
  accommodation_premium_eur: number;
  daily_food_eur: number;
  daily_local_transport_eur: number;
  crowding_index: number;
};

export type MonthlyClimateRecord = {
  month: number;
  avg_temp_c: number;
  avg_precipitation_mm: number;
  rainy_days: number;
};

export type AdminDestinationSummary = {
  id: string;
  slug: string;
  city: string;
  country: string;
  primary_category: DestinationCategory;
  latitude: number;
  longitude: number;
  timezone: string;
  description: string;
  supported_categories: string[];
  active: boolean;
  interest_scores: InterestScores;
  affordability: DestinationAffordability;
};

export type AdminDestinationDetail = AdminDestinationSummary & {
  monthly_climate: MonthlyClimateRecord[];
};

export type EditableDestinationField =
  | "culture_score"
  | "nature_score"
  | "adventure_score"
  | "relaxation_score"
  | "gastronomy_score"
  | "nightlife_score"
  | "beach_score"
  | "winter_sports_score"
  | "crowding_index"
  | "accommodation_economy_eur"
  | "accommodation_standard_eur"
  | "accommodation_premium_eur"
  | "daily_food_eur"
  | "daily_local_transport_eur";

export type DestinationFeaturePatch = Partial<Record<EditableDestinationField, number>>;

export type DestinationFeatureChange = {
  id: string;
  destination_id: string;
  destination_slug: string;
  destination_city: string;
  field: string;
  old_value: number;
  new_value: number;
  changed_by: string | null;
  changed_by_email: string | null;
  changed_at: string;
};

export type DestinationFeatureChangeList = {
  items: DestinationFeatureChange[];
  total: number;
};

export type DestinationFeaturesUpdateResponse = {
  destination: AdminDestinationDetail;
  changes: DestinationFeatureChange[];
};
