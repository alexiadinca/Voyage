import { requestJson } from "@/lib/profile/api";
import type {
  GeneratedItinerary,
  GenerateItineraryOptions,
  SavedItinerariesResponse,
  SavedItinerary,
} from "@/types/itinerary";
import type { POIRecommendationRequest, POIRecommendationsResponse } from "@/types/poi";

/**
 * The itineraries backend does not exist yet, so the account page shows sample trips.
 * Once `GET /api/v1/itineraries` is live, set this to false: the page then reads the real list
 * and the "sample trips" note disappears. Nothing else needs to change.
 */
export const USE_SAMPLE_ITINERARIES = true;

const SAMPLE_ITINERARIES: SavedItinerary[] = [
  {
    id: "sample-lisbon",
    destination: "Lisbon",
    country: "Portugal",
    start_date: "2027-03-14",
    end_date: "2027-03-18",
    day_count: 5,
    stop_count: 14,
    saved_at: "2026-11-21T18:04:00Z",
  },
  {
    id: "sample-ljubljana",
    destination: "Ljubljana",
    country: "Slovenia",
    start_date: "2027-05-29",
    end_date: "2027-06-01",
    day_count: 4,
    stop_count: 9,
    saved_at: "2026-11-28T09:30:00Z",
  },
  {
    id: "sample-krakow",
    destination: "Kraków",
    country: "Poland",
    start_date: "2026-10-09",
    end_date: "2026-10-12",
    day_count: 4,
    stop_count: 11,
    saved_at: "2026-09-15T12:00:00Z",
  },
];

/** The signed-in traveler's saved itineraries. */
export async function fetchSavedItineraries(accessToken: string): Promise<SavedItinerary[]> {
  if (USE_SAMPLE_ITINERARIES) return SAMPLE_ITINERARIES;
  const data = await requestJson<SavedItinerariesResponse>("/itineraries", accessToken);
  return data.items;
}

/** Ranks stored POIs for a destination or trip using personalized 50/20/15/15 weights. */
export function fetchRecommendedPois(
  accessToken: string,
  payload: POIRecommendationRequest,
): Promise<POIRecommendationsResponse> {
  return requestJson<POIRecommendationsResponse>("/recommendations/pois", accessToken, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Generates a deterministic day-by-day itinerary for an owner-scoped trip. */
export function generateTripItinerary(
  accessToken: string,
  tripId: string,
  options: GenerateItineraryOptions = {},
): Promise<GeneratedItinerary> {
  return requestJson<GeneratedItinerary>(
    `/trips/${encodeURIComponent(tripId)}/generate`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(options),
    },
  );
}
