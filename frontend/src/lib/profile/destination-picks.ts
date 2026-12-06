import type { DestinationPicks, DestinationPicksPayload } from "@/types/destination-picks";

import { requestJson } from "./api";

const REQUEST_TIMEOUT_MS = 15_000;

/** The three steps of destination picks (VOY-145). */
export const DESTINATION_PICKS_PATH = "/onboarding/destinations";

/** The picks as a step of onboarding, continuing to `next` (through the place tag offer). */
export function destinationPicksHref(next: string): string {
  return `${DESTINATION_PICKS_PATH}?next=${encodeURIComponent(next)}`;
}

/** The picks opened from the account page for editing. */
export const EDIT_DESTINATION_PICKS_HREF = `${DESTINATION_PICKS_PATH}?mode=edit`;

/** The onboarding summary with the place tag offer, shown after the picks. */
export function placeTagsOfferHref(next: string): string {
  return `/onboarding?step=place-tags&next=${encodeURIComponent(next)}`;
}

export function fetchDestinationPicks(accessToken: string): Promise<DestinationPicks> {
  return requestJson<DestinationPicks>("/profile/destination-picks", accessToken, {
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
}

/** Saves all 15 picks in one request. */
export function saveDestinationPicks(
  accessToken: string,
  picks: DestinationPicksPayload,
): Promise<DestinationPicks> {
  return requestJson<DestinationPicks>("/profile/destination-picks", accessToken, {
    method: "PUT",
    body: JSON.stringify(picks),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
}
