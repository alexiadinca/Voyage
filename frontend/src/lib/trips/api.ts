import { requestBlob, requestJson } from "@/lib/profile/api";
import type {
  ItineraryItemPatchPayload,
  SavedTripDetail,
  TripCreatePayload,
  TripDraft,
  TripItineraryGenerateRequest,
  TripItineraryGenerateResponse,
  TripListItem,
  TripListResponse,
  TripSavePayload,
  TripShortlistItemInput,
  TripShortlistResponse,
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

/** The trip's latest saved itinerary rendered as a branded PDF. */
export function downloadTripPdf(accessToken: string, tripId: string): Promise<Blob> {
  return requestBlob(
    `/trips/${encodeURIComponent(tripId)}/export.pdf`,
    accessToken,
    "application/pdf",
  );
}

/** Download name for a trip's PDF, matching the API: `voyage-paris-2026-07-01.pdf`. */
export function tripPdfFilename(trip: Pick<TripListItem, "destination_slug" | "start_date">) {
  const slug =
    (trip.destination_slug ?? "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "trip";
  return `voyage-${slug}-${trip.start_date}.pdf`;
}

/** Loads the owner-scoped POI shortlist for a trip. */
export function fetchTripShortlist(
  accessToken: string,
  tripId: string,
): Promise<TripShortlistResponse> {
  return requestJson<TripShortlistResponse>(
    `/trips/${encodeURIComponent(tripId)}/shortlist`,
    accessToken,
  );
}

/** Replaces the POI shortlist on a draft trip. */
export function replaceTripShortlist(
  accessToken: string,
  tripId: string,
  items: TripShortlistItemInput[],
): Promise<TripShortlistResponse> {
  return requestJson<TripShortlistResponse>(
    `/trips/${encodeURIComponent(tripId)}/shortlist`,
    accessToken,
    {
      method: "PUT",
      body: JSON.stringify({ items }),
    },
  );
}

/** Generates a deterministic day-by-day itinerary preview for a trip. */
export function generateTripItinerary(
  accessToken: string,
  tripId: string,
  payload: TripItineraryGenerateRequest = {},
): Promise<TripItineraryGenerateResponse> {
  return requestJson<TripItineraryGenerateResponse>(
    `/trips/${encodeURIComponent(tripId)}/generate`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

/** Saves the full itinerary schedule, optional shortlist, and cost breakdown atomically. */
export function saveTripItinerary(
  accessToken: string,
  tripId: string,
  payload: TripSavePayload,
): Promise<SavedTripDetail> {
  return requestJson<SavedTripDetail>(`/trips/${encodeURIComponent(tripId)}/save`, accessToken, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Updates a single saved itinerary item with shared validation and cost recalculation. */
export function patchItineraryItem(
  accessToken: string,
  tripId: string,
  itemId: string,
  payload: ItineraryItemPatchPayload,
): Promise<SavedTripDetail> {
  return requestJson<SavedTripDetail>(
    `/trips/${encodeURIComponent(tripId)}/items/${encodeURIComponent(itemId)}`,
    accessToken,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}
