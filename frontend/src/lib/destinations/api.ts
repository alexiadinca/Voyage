import { API_BASE_URL } from "@/lib/api";
import type { Destination } from "@/types/destination";
import type { DestinationPOIsResponse, POICategory } from "@/types/poi";

export class DestinationNotFoundError extends Error {
  constructor(slug: string) {
    super(`Destination "${slug}" was not found.`);
    this.name = "DestinationNotFoundError";
  }
}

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

/** Public details for a single destination by slug. */
export async function fetchDestinationBySlug(
  slug: string,
  signal?: AbortSignal,
): Promise<Destination> {
  const response = await fetch(`${API_BASE_URL}/destinations/${encodeURIComponent(slug)}`, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (response.status === 404) throw new DestinationNotFoundError(slug);
  if (!response.ok) throw new Error(`Destination request failed (${response.status}).`);
  return (await response.json()) as Destination;
}

export type FetchDestinationPoisOptions = {
  category?: POICategory;
  limit?: number;
  offset?: number;
};

/** Public curated points of interest for a destination. */
export async function fetchDestinationPois(
  slug: string,
  options: FetchDestinationPoisOptions = {},
  signal?: AbortSignal,
): Promise<DestinationPOIsResponse> {
  const params = new URLSearchParams();
  if (options.category) params.set("category", options.category);
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  if (options.offset !== undefined) params.set("offset", String(options.offset));

  const query = params.toString();
  const url = `${API_BASE_URL}/destinations/${encodeURIComponent(slug)}/pois${query ? `?${query}` : ""}`;
  const response = await fetch(url, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (response.status === 404) throw new DestinationNotFoundError(slug);
  if (!response.ok) throw new Error(`Destination POIs request failed (${response.status}).`);
  return (await response.json()) as DestinationPOIsResponse;
}
