import type { AdmissionFeeStatus, IndoorOutdoor } from "@/types/poi";

/**
 * A trip the traveler saved from the itinerary planner, as listed on the account page.
 * Field names follow the backend's snake_case JSON so the API response can be used as-is.
 */
export type SavedItinerary = {
  id: string;
  destination: string;
  country: string;
  /** ISO date, e.g. "2027-03-14". */
  start_date: string;
  /** ISO date, inclusive. */
  end_date: string;
  day_count: number;
  /** Number of planned places to visit across all days. */
  stop_count: number;
  /** ISO timestamp of when the itinerary was saved. */
  saved_at: string;
};

/** Expected response of `GET /api/v1/itineraries`. */
export type SavedItinerariesResponse = {
  items: SavedItinerary[];
  total: number;
};

export type CandidatePriorityTier = "pinned" | "selected" | "recommended";
export type TimeSlotName = "morning" | "afternoon" | "evening";
export type OpeningHoursStatus = "known" | "unknown" | "unverified";
export type InfeasibilityReasonCode =
  | "closed_during_trip_dates"
  | "outside_scheduling_windows"
  | "exceeds_max_window_duration"
  | "insufficient_time_capacity"
  | "duplicate_unrequested_repeat";

export type ScheduledItineraryItem = {
  poi_id: string;
  name: string;
  category: string;
  latitude: number;
  longitude: number;
  scheduled_date: string;
  time_slot: TimeSlotName;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  position: number;
  priority_tier: CandidatePriorityTier;
  pinned: boolean;
  selected_by_user: boolean;
  opening_hours: string | null;
  opening_hours_status: OpeningHoursStatus;
  opening_hours_warning: string | null;
  admission_cost_eur: number | null;
  admission_fee_status: AdmissionFeeStatus | string;
  indoor_outdoor: IndoorOutdoor | string;
  website: string | null;
};

export type ItineraryDay = {
  day_index: number;
  scheduled_date: string;
  items: ScheduledItineraryItem[];
  total_scheduled_minutes: number;
  free_minutes: number;
};

export type InfeasibleSelection = {
  poi_id: string;
  name: string;
  category: string;
  priority_tier: CandidatePriorityTier;
  pinned: boolean;
  selected_by_user: boolean;
  reason_code: InfeasibilityReasonCode;
  explanation: string;
};

export type GeneratedItinerary = {
  destination_slug: string;
  timezone: string;
  start_date: string;
  end_date: string;
  day_count: number;
  days: ItineraryDay[];
  infeasible_selections: InfeasibleSelection[];
  warnings: string[];
};

export type GenerateItineraryOptions = {
  max_candidates?: number;
  include_ranked_alternatives?: boolean;
  transition_minutes?: number;
};
