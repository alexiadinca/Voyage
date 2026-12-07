/**
 * Trips as the `/api/v1/trips` endpoints return them. Field names follow the backend's
 * snake_case JSON so responses can be used as they are. Amounts are EUR.
 */

export type TripStatus = "draft" | "saved" | "archived";

/** Who travels together. Null on trips created before the planner asked. */
export type TripTravelGroup = "solo" | "couple" | "family" | "friends";

export type TripDestinationSummary = {
  id: string;
  slug: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
};

/** Body of `POST /api/v1/trips`. */
export type TripCreatePayload = {
  start_date: string;
  end_date: string;
  total_budget_eur: number;
  traveler_count: number;
  travel_group?: TripTravelGroup | null;
  /** How many of `traveler_count` are children; at least one traveler is an adult. */
  children_count?: number;
  destination_id?: string | null;
  preference_overrides?: {
    comfort_preference?: "economy" | "standard" | "premium";
  };
};

/** Returned by `POST /api/v1/trips` and `GET /api/v1/trips/{id}`. */
export type TripDraft = {
  id: string;
  status: TripStatus;
  destination_id: string | null;
  destination: TripDestinationSummary | null;
  start_date: string;
  end_date: string;
  trip_days: number;
  total_budget_eur: number | string;
  traveler_count: number;
  travel_group: TripTravelGroup | null;
  children_count: number;
  budget_per_person_eur: number | string;
};

/** One entry of `GET /api/v1/trips`. */
export type TripListItem = {
  id: string;
  status: TripStatus;
  destination_slug: string | null;
  destination: string | null;
  country: string | null;
  start_date: string;
  end_date: string;
  day_count: number;
  stop_count: number;
  traveler_count: number;
  travel_group: TripTravelGroup | null;
  children_count: number;
  saved_at: string | null;
  created_at: string;
};

export type TripListResponse = { items: TripListItem[]; total: number };

export type TimeSlot = "morning" | "afternoon" | "evening";

/** One scheduled visit of `GET /api/v1/trips/{id}/itinerary`. */
export type ItineraryItem = {
  id: string;
  poi_id: string;
  name: string;
  category: string;
  latitude: number;
  longitude: number;
  scheduled_date: string;
  time_slot: TimeSlot;
  /** "09:30:00" */
  start_time: string;
  end_time: string;
  duration_minutes: number;
  position: number;
  opening_hours: string | null;
  opening_hours_status: "known" | "unknown" | "unverified";
  opening_hours_warning: string | null;
  admission_cost_eur: number | null;
  admission_fee_status?: string;
  indoor_outdoor?: string;
  website: string | null;
  notes: string | null;
};

export type TripCostBreakdown = {
  accommodation_eur: number | string;
  food_eur: number | string;
  local_transport_eur: number | string;
  attractions_eur: number | string;
  unknown_admission_count: number;
};

export type TripCostEstimate = {
  estimated_total_eur: number | string;
  user_budget_eur: number | string;
  remaining_budget_eur: number | string;
  cost_breakdown?: TripCostBreakdown | null;
  warnings: string[];
  exclusions: string[];
  is_indicative: boolean;
  calculated_at?: string | null;
};

/** `GET /api/v1/trips/{id}/itinerary`. */
export type SavedTripDetail = TripDraft & {
  saved_at: string | null;
  itinerary_items: ItineraryItem[];
  cost_estimate: TripCostEstimate | null;
};
