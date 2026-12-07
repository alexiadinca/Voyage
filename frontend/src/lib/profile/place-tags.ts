import type { PlaceTags, PlaceTagsPayload } from "@/types/place-tags";

import { requestJson } from "./api";

export const PLACE_TAGS_PATH = "/profile/place-tags";

/** Link to the picker that continues to `next` afterwards. */
export function placeTagsHref(next: string): string {
  return `${PLACE_TAGS_PATH}?next=${encodeURIComponent(next)}`;
}

/** Link to the picker during initial onboarding, continuing to `next` (City Map by default). */
export function placeTagsOnboardingHref(next = "/destinations"): string {
  return `${PLACE_TAGS_PATH}?onboarding=1&next=${encodeURIComponent(next)}`;
}

export function fetchPlaceTags(accessToken: string): Promise<PlaceTags> {
  return requestJson<PlaceTags>("/profile/place-tags", accessToken);
}

export function savePlaceTags(accessToken: string, payload: PlaceTagsPayload): Promise<PlaceTags> {
  return requestJson<PlaceTags>("/profile/place-tags", accessToken, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}
