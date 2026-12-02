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
