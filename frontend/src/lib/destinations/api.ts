import { API_BASE_URL } from "@/lib/api";
import type { Destination } from "@/types/destination";

/** The public destination catalog. No sign-in needed. */
export async function fetchDestinations(signal?: AbortSignal): Promise<Destination[]> {
  const response = await fetch(`${API_BASE_URL}/destinations`, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error(`Destination catalog request failed (${response.status}).`);
  const body = (await response.json()) as { items: Destination[] };
  return body.items;
}
