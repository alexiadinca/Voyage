import type { InterestScores } from "@/types/profile";

export type DestinationCategory =
  "city_break_cultural" | "beach_seaside" | "mountain_ski" | "nature_adventure";

/** The parts of `GET /api/v1/destinations` entries that the frontend uses. */
export type Destination = {
  id: string;
  slug: string;
  city: string;
  country: string;
  primary_category: DestinationCategory;
  latitude: number;
  longitude: number;
  description: string;
  /** The eight travel interests, 0–1, on the same scale as the traveler profile. */
  interest_scores?: InterestScores;
  affordability?: DestinationAffordability;
  /** Only in `GET /api/v1/destinations/{slug}`: one record per month, January first. */
  monthly_climate?: MonthlyClimate[];
};

/** Indicative costs in EUR. */
export type DestinationAffordability = {
  /** A typical day for one person: a place to stay, food and local transport. */
  indicative_daily_cost_eur: number;
};

export type MonthlyClimate = {
  /** 1 for January. */
  month: number;
  avg_temp_c: number;
  avg_precipitation_mm: number;
  rainy_days: number;
};
