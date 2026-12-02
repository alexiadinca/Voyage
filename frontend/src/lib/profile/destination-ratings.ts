import type { DestinationRatings, DestinationRatingUpdate } from "@/types/destination-rating";

import { requestJson } from "./api";

export const RATE_DESTINATIONS_PATH = "/profile/rate-destinations";

// Saves run one after another, so a request that never answers must not block the rest.
const REQUEST_TIMEOUT_MS = 15_000;

export function fetchDestinationRatings(accessToken: string): Promise<DestinationRatings> {
  return requestJson<DestinationRatings>("/profile/destination-ratings", accessToken, {
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
}

/** Replaces the ordered top list, favorite first. */
export function saveTopDestinations(
  accessToken: string,
  destinationIds: string[],
): Promise<DestinationRatings> {
  return requestJson<DestinationRatings>("/profile/destination-ratings/top", accessToken, {
    method: "PUT",
    body: JSON.stringify({ destination_ids: destinationIds }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
}

export function saveDestinationRating(
  accessToken: string,
  destinationId: string,
  update: DestinationRatingUpdate,
): Promise<DestinationRatings> {
  return requestJson<DestinationRatings>(
    `/profile/destination-ratings/${encodeURIComponent(destinationId)}`,
    accessToken,
    {
      method: "PUT",
      body: JSON.stringify(update),
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    },
  );
}
