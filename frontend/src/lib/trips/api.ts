import { requestJson } from "@/lib/profile/api";
import type {
  SavedTripDetail,
  TripCreatePayload,
  TripDraft,
  TripListItem,
  TripListResponse,
} from "@/types/trip";

/** Creates a private trip draft for the signed-in traveler. */
export function createTrip(accessToken: string, payload: TripCreatePayload): Promise<TripDraft> {
  return requestJson<TripDraft>("/trips", accessToken, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** The traveler's trips, saved and in progress. */
export async function fetchTrips(accessToken: string): Promise<TripListItem[]> {
  const data = await requestJson<TripListResponse>("/trips?status=all&limit=100", accessToken);
  return data.items;
}

/** A trip with its day-by-day itinerary. A draft has no itinerary items yet. */
export function fetchTripItinerary(accessToken: string, tripId: string): Promise<SavedTripDetail> {
  return requestJson<SavedTripDetail>(
    `/trips/${encodeURIComponent(tripId)}/itinerary`,
    accessToken,
  );
}
