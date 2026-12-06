import type { DestinationPicks, DestinationPicksPayload } from "@/types/destination-picks";

import { requestJson } from "./api";

const REQUEST_TIMEOUT_MS = 15_000;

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
