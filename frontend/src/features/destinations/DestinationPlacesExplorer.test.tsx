import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { MapViewProps } from "@/components/map/types";
import type { Destination } from "@/types/destination";
import type { DestinationPOIsResponse, POIItem } from "@/types/poi";
import type { POIRecommendationRequest, POIRecommendationsResponse } from "@/types/recommendation";

import { DestinationPlacesExplorer } from "./DestinationPlacesExplorer";

let mockSessionStatus: "signed-out" | "signed-in" = "signed-out";
const mockFetchPoiRecommendations =
  vi.fn<
    (
      token: string,
      payload: POIRecommendationRequest,
      signal?: AbortSignal,
    ) => Promise<POIRecommendationsResponse>
  >();

vi.mock("@/lib/session/SessionProvider", () => ({
  useSession: () => ({
    status: mockSessionStatus,
    user: mockSessionStatus === "signed-in" ? { id: "user-1" } : null,
    isAdmin: false,
    signOut: vi.fn(),
  }),
}));

vi.mock("@/lib/profile/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/profile/api")>("@/lib/profile/api");
  return {
    ...actual,
    getAccessToken: async () => (mockSessionStatus === "signed-in" ? "token-1" : null),
  };
});

vi.mock("@/lib/recommendations/api", () => ({
  fetchPoiRecommendations: (
    token: string,
    payload: POIRecommendationRequest,
    signal?: AbortSignal,
  ) => mockFetchPoiRecommendations(token, payload, signal),
}));

vi.mock("@/components/map/MapView", () => ({
  MapView: ({ markers, selectedId, selectedZoom, onSelect }: MapViewProps) => (
    <div data-testid="map" data-selected={selectedId ?? ""} data-zoom={selectedZoom ?? ""}>
      {markers.map((marker) => (
        <button key={marker.id} onClick={() => onSelect?.(marker.id)}>
          Marker {marker.title}
        </button>
      ))}
    </div>
  ),
}));

const bucharest: Destination = {
  id: "dest-bucharest",
  slug: "bucharest",
  city: "Bucharest",
  country: "Romania",
  primary_category: "city_break_cultural",
  latitude: 44.4268,
  longitude: 26.1025,
  description: "Belle Époque boulevards and lively Old Town.",
};

const parliament: POIItem = {
  id: "poi-1",
  destination_slug: "bucharest",
  source_id: "relation/2230391",
  osm_type: "relation",
  osm_id: 2230391,
  name: "Palace of the Parliament",
  category: "landmark",
  interest_tags: ["castles_palaces"],
  latitude: 44.4275,
  longitude: 26.0874,
  description: null,
  admission_cost_eur: null,
  admission_fee_status: "unknown",
  opening_hours: "Mar-Oct 09:00-17:00",
  website: "http://cic.cdep.ro",
  visit_duration_minutes: 45,
  indoor_outdoor: "outdoor",
  rating: null,
  review_count: null,
  popularity_score: 0.99,
  is_hidden_gem: false,
  wikidata_id: "Q164150",
  wikipedia_url: "https://en.wikipedia.org/wiki/Palace_of_the_Parliament",
  google_maps_url: null,
  image_url: "https://example.supabase.co/storage/v1/object/public/poi-images/bucharest/p1.webp",
  image_attribution: "Diego Delso, CC BY-SA 4.0 (Wikimedia Commons)",
  source: "openstreetmap_overpass",
  source_attribution: "Data © OpenStreetMap contributors (ODbL)",
  verification_status: "auto_validated",
};

const artMuseum: POIItem = {
  ...parliament,
  id: "poi-2",
  source_id: "node/2634652837",
  osm_type: "node",
  osm_id: 2634652837,
  name: "National Museum of Art",
  category: "museum",
  interest_tags: ["art_galleries"],
  opening_hours: "10:00-18:00; Mo closed",
  visit_duration_minutes: 90,
  indoor_outdoor: "indoor",
  popularity_score: 0.92,
  image_url: null,
  image_attribution: null,
};

const slowRestaurant: POIItem = {
  ...parliament,
  id: "poi-3",
  source_id: "ChIJh1nKSXX_sUAR",
  osm_type: null,
  osm_id: null,
  name: "Restaurant Slow",
  category: "restaurant",
  interest_tags: ["local_cuisine"],
  opening_hours: "Tu-Fr 17:00-22:00",
  website: "https://slowrestaurant.ro/",
  visit_duration_minutes: 75,
  indoor_outdoor: "indoor",
  rating: 4.9,
  review_count: 1601,
  popularity_score: 0.78,
  is_hidden_gem: true,
  wikidata_id: null,
  wikipedia_url: null,
  google_maps_url: "https://maps.google.com/?cid=123",
  image_url: "https://example.supabase.co/storage/v1/object/public/poi-images/bucharest/p3.webp",
  image_attribution: "Photo via Google Maps",
  source: "google_maps",
  source_attribution: "Food and nightlife listings via Google Maps",
};

const sampleCatalog: DestinationPOIsResponse = {
  destination_slug: "bucharest",
  items: [parliament, artMuseum, slowRestaurant],
  total: 3,
  limit: 200,
  offset: 0,
  available_categories: { landmark: 1, museum: 1, restaurant: 1 },
  eligible_for_full_planning: true,
  source_attribution:
    "Data © OpenStreetMap contributors (ODbL); food and nightlife via Google Maps",
};

const fetchMock = vi.fn();

function mockResponses(
  destinationResp: { ok: boolean; status?: number; body?: unknown },
  poisResp: { ok: boolean; status?: number; body?: unknown },
) {
  fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
    const url = String(input);
    const chosen = url.includes("/pois") ? poisResp : destinationResp;
    return {
      ok: chosen.ok,
      status: chosen.status ?? (chosen.ok ? 200 : 500),
      json: async () => chosen.body,
    };
  });
}

beforeEach(() => {
  fetchMock.mockReset();
  mockResponses({ ok: true, body: bucharest }, { ok: true, body: sampleCatalog });
  vi.stubGlobal("fetch", fetchMock);
});

const placesList = () => screen.findByRole("list", { name: "Places" });
const listedNames = async () =>
  within(await placesList())
    .getAllByRole("button")
    .map((button) => button.textContent);

describe("DestinationPlacesExplorer", () => {
  it("loads destination info and curated POIs with images, ratings, and attribution", async () => {
    render(<DestinationPlacesExplorer slug="bucharest" />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading places");
    expect(await screen.findByRole("heading", { name: "Bucharest" })).toBeInTheDocument();
    expect(screen.getByText("Ready for planning")).toBeInTheDocument();
    expect(screen.getByText("2 / 3")).toBeInTheDocument();
    expect(screen.getByText(/OpenStreetMap contributors.*Google Maps/)).toBeInTheDocument();

    const map = screen.getByTestId("map");
    expect(map).toHaveAttribute("data-zoom", "15");
    expect(map).toHaveAttribute("data-selected", "poi-1");

    // Selected place detail card shows Wikipedia link and Commons attribution
    const detail = screen.getByRole("region", { name: /Details for Palace of the Parliament/ });
    expect(within(detail).getByRole("link", { name: /Wikipedia/ })).toHaveAttribute(
      "href",
      parliament.wikipedia_url,
    );
    expect(within(detail).getByText(parliament.image_attribution!)).toBeInTheDocument();
  });

  it("filters by category, search, and hidden gems, with reset", async () => {
    render(<DestinationPlacesExplorer slug="bucharest" />);
    await placesList();

    await userEvent.click(screen.getByRole("button", { name: /Restaurants/ }));
    expect(await listedNames()).toEqual([expect.stringContaining("Restaurant Slow")]);
    expect(screen.queryByRole("button", { name: "Marker Palace of the Parliament" })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: /All places/ }));
    await userEvent.click(screen.getByRole("button", { name: "Hidden gems only" }));
    expect(await listedNames()).toEqual([expect.stringContaining("Restaurant Slow")]);

    await userEvent.type(screen.getByLabelText("Search places or tags"), "nonexistent");
    expect(screen.getByText("No places match those filters.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(await listedNames()).toHaveLength(3);

    await userEvent.type(screen.getByLabelText("Search places or tags"), "art museums");
    expect(await listedNames()).toEqual([expect.stringContaining("National Museum of Art")]);
  });

  it("keeps the list, map markers, and detail panel in sync", async () => {
    render(<DestinationPlacesExplorer slug="bucharest" />);
    const list = await placesList();

    await userEvent.click(screen.getByRole("button", { name: "Marker Restaurant Slow" }));
    expect(within(list).getByRole("button", { name: /Restaurant Slow/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    const detail = screen.getByRole("region", { name: /Details for Restaurant Slow/ });
    expect(within(detail).getByText(/4\.9/)).toBeInTheDocument();
    expect(within(detail).getByRole("link", { name: /Google Maps/ })).toHaveAttribute(
      "href",
      slowRestaurant.google_maps_url,
    );
  });

  it("shows a not-found state for an unknown destination slug", async () => {
    mockResponses(
      { ok: false, status: 404, body: { detail: "Not found" } },
      { ok: false, status: 404, body: { detail: "Not found" } },
    );
    render(<DestinationPlacesExplorer slug="atlantis" />);

    expect(await screen.findByText(/could not find a city.*atlantis/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /All cities/ })).toHaveAttribute(
      "href",
      "/destinations",
    );
  });

  it("offers retry when loading fails", async () => {
    mockResponses({ ok: false, status: 503 }, { ok: false, status: 503 });
    render(<DestinationPlacesExplorer slug="bucharest" />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We could not load places for this city.",
    );

    mockResponses({ ok: true, body: bucharest }, { ok: true, body: sampleCatalog });
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Bucharest" })).toBeInTheDocument();
  });

  it("shows an empty state when a city has no imported places yet", async () => {
    mockResponses(
      { ok: true, body: bucharest },
      {
        ok: true,
        body: {
          ...sampleCatalog,
          items: [],
          total: 0,
          available_categories: {},
          eligible_for_full_planning: false,
        },
      },
    );
    render(<DestinationPlacesExplorer slug="bucharest" />);

    expect(
      await screen.findByText(/No curated places have been imported for Bucharest yet/),
    ).toBeInTheDocument();
  });

  it("highlights Model 2 top picks and reasons when signed in", async () => {
    mockSessionStatus = "signed-in";
    mockFetchPoiRecommendations.mockResolvedValueOnce({
      destination_slug: "bucharest",
      model_version: "poi_ranker_hgb_v1",
      is_fallback: false,
      ranked_at: "2026-12-08T12:00:00Z",
      top_k: 15,
      total_candidates: 3,
      total_returned: 3,
      has_place_tags: true,
      items: [
        {
          poi_id: slowRestaurant.id,
          name: slowRestaurant.name,
          category: slowRestaurant.category,
          interest_tags: slowRestaurant.interest_tags,
          latitude: slowRestaurant.latitude,
          longitude: slowRestaurant.longitude,
          compatibility_score: 94.2,
          is_top_pick: true,
          top_pick_rank: 1,
          is_hidden_gem: true,
          rating: 4.9,
          review_count: 1601,
          visit_duration_minutes: 75,
          admission_cost_eur: null,
          admission_fee_status: "unknown",
          opening_hours: slowRestaurant.opening_hours,
          indoor_outdoor: "indoor",
          image_url: null,
          recommendation_reasons: [
            "Matches your Local cuisine tag",
            "Hidden gem suited to your crowd preference",
          ],
          model_version: "poi_ranker_hgb_v1",
        },
        {
          poi_id: artMuseum.id,
          name: artMuseum.name,
          category: artMuseum.category,
          interest_tags: artMuseum.interest_tags,
          latitude: artMuseum.latitude,
          longitude: artMuseum.longitude,
          compatibility_score: 82.0,
          is_top_pick: false,
          top_pick_rank: null,
          is_hidden_gem: false,
          rating: null,
          review_count: null,
          visit_duration_minutes: 90,
          admission_cost_eur: null,
          admission_fee_status: "unknown",
          opening_hours: artMuseum.opening_hours,
          indoor_outdoor: "indoor",
          image_url: null,
          recommendation_reasons: ["Fits your culture & history interest"],
          model_version: "poi_ranker_hgb_v1",
        },
        {
          poi_id: parliament.id,
          name: parliament.name,
          category: parliament.category,
          interest_tags: parliament.interest_tags,
          latitude: parliament.latitude,
          longitude: parliament.longitude,
          compatibility_score: 71.0,
          is_top_pick: false,
          top_pick_rank: null,
          is_hidden_gem: false,
          rating: null,
          review_count: null,
          visit_duration_minutes: 45,
          admission_cost_eur: null,
          admission_fee_status: "unknown",
          opening_hours: parliament.opening_hours,
          indoor_outdoor: "outdoor",
          image_url: null,
          recommendation_reasons: ["Fits your culture & history interest"],
          model_version: "poi_ranker_hgb_v1",
        },
      ],
    });

    try {
      render(<DestinationPlacesExplorer slug="bucharest" />);

      expect(await screen.findByText("Top #1 · 94%")).toBeInTheDocument();
      expect(screen.getByText(/Personalized match \(poi_ranker_hgb_v1\)/)).toBeInTheDocument();

      await userEvent.click(screen.getByRole("button", { name: "Top 1 for you" }));
      const list = await placesList();
      expect(within(list).getByRole("button", { name: /Restaurant Slow/ })).toBeInTheDocument();
      expect(
        within(list).queryByRole("button", { name: /Palace of the Parliament/ }),
      ).not.toBeInTheDocument();

      const detail = screen.getByRole("region", { name: /Details for Restaurant Slow/ });
      expect(within(detail).getByText(/Matches your Local cuisine tag/)).toBeInTheDocument();
    } finally {
      mockSessionStatus = "signed-out";
    }
  });
});
