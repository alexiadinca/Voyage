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

/** The traveler's trips, filtered by lifecycle status (`all` by default). */
export async function fetchTrips(
  accessToken: string,
  status: "saved" | "draft" | "all" = "all",
): Promise<TripListItem[]> {
  const data = await requestJson<TripListResponse>(
    `/trips?status=${encodeURIComponent(status)}&limit=100`,
    accessToken,
  );
  return data.items;
}

/** Loads a single owner-scoped trip draft by ID. */
export function fetchTrip(accessToken: string, tripId: string): Promise<TripDraft> {
  return requestJson<TripDraft>(`/trips/${encodeURIComponent(tripId)}`, accessToken);
}

/** Attaches an eligible destination to an existing owner-scoped trip draft. */
export function assignTripDestination(
  accessToken: string,
  tripId: string,
  destinationId: string,
): Promise<TripDraft> {
  return requestJson<TripDraft>(`/trips/${encodeURIComponent(tripId)}/destination`, accessToken, {
    method: "PUT",
    body: JSON.stringify({ destination_id: destinationId }),
  });
}

/** A trip with its day-by-day itinerary. A draft has no itinerary items yet. */
export function fetchTripItinerary(accessToken: string, tripId: string): Promise<SavedTripDetail> {
  return requestJson<SavedTripDetail>(
    `/trips/${encodeURIComponent(tripId)}/itinerary`,
    accessToken,
  );
}
