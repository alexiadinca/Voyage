import type { TripStatus } from "@/types/trip";

/** A trip as listed on the account page, from `GET /api/v1/trips`. */
export type SavedItinerary = {
  id: string;
  /** "draft" until its itinerary is saved. */
  status: TripStatus;
  /** Null for a trip that has no city yet. */
  destination: string | null;
  country: string | null;
  /** ISO date, e.g. "2027-03-14". */
  start_date: string;
  /** ISO date, inclusive. */
  end_date: string;
  day_count: number;
  /** Number of planned places to visit across all days. */
  stop_count: number;
  /** ISO timestamp of when the itinerary was saved; null for a draft. */
  saved_at: string | null;
  /** ISO timestamp of when the trip was created. */
  created_at: string;
};
