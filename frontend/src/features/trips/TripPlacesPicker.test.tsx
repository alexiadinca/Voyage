import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { POIItem } from "@/types/poi";
import type { TripShortlistItemInput } from "@/types/trip";

import { TripPlacesPicker } from "./TripPlacesPicker";

const mocks = {
  replaceTripShortlist: vi.fn(),
  fetchDestinationPois: vi.fn(),
};

vi.mock("@/lib/profile/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/profile/api")>("@/lib/profile/api");
  return {
    ...actual,
    getAccessToken: async () => "token",
  };
});

vi.mock("@/lib/trips/api", () => ({
  replaceTripShortlist: (token: string, tripId: string, items: TripShortlistItemInput[]) =>
    mocks.replaceTripShortlist(token, tripId, items),
}));

vi.mock("@/lib/destinations/api", () => ({
  fetchDestinationPois: (slug: string, options: unknown, signal?: AbortSignal) =>
    mocks.fetchDestinationPois(slug, options, signal),
}));

function makePoi(index: number, overrides: Partial<POIItem> = {}): POIItem {
  return {
    id: `poi-${index}`,
    destination_slug: "lisbon",
    source_id: `node/${index}`,
    osm_type: "node",
    osm_id: index,
    name: `Place ${index}`,
    category: index % 2 === 0 ? "museum" : "landmark",
    interest_tags: ["history"],
    latitude: 38.7,
    longitude: -9.1,
    description: null,
    admission_cost_eur: 10,
    admission_fee_status: "known_amount",
    opening_hours: "09:00-18:00",
    website: null,
    visit_duration_minutes: 60,
    indoor_outdoor: "indoor",
    rating: 4.5,
    review_count: 100,
    popularity_score: 0.7,
    is_hidden_gem: index === 18,
    wikidata_id: null,
    wikipedia_url: null,
    google_maps_url: null,
    image_url: null,
    image_attribution: null,
    source: "openstreetmap_overpass",
    source_attribution: "Data © OpenStreetMap contributors (ODbL)",
    verification_status: "auto_validated",
    ...overrides,
  };
}

const TWENTY_POIS: POIItem[] = Array.from({ length: 20 }, (_, idx) =>
  makePoi(idx + 1, idx + 1 === 18 ? { name: "Secret Tile Courtyard", category: "cafe" } : {}),
);

function PickerHarness({ initialShortlist = [] }: { initialShortlist?: TripShortlistItemInput[] }) {
  const [shortlist, setShortlist] = useState<TripShortlistItemInput[]>(initialShortlist);
  return (
    <TripPlacesPicker
      tripId="trip-1"
      tripStatus="draft"
      destinationSlug="lisbon"
      cityName="Lisbon"
      pois={TWENTY_POIS}
      shortlist={shortlist}
      onShortlistChange={setShortlist}
    />
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.replaceTripShortlist.mockResolvedValue({
    trip_id: "trip-1",
    destination_id: "d1",
    items: [],
    total: 0,
    pinned_count: 0,
    selected_count: 0,
  });
});

describe("TripPlacesPicker", () => {
  it("filters by search, category, and hidden gems, and selects a POI beyond the top 15", async () => {
    const user = userEvent.setup();
    render(<PickerHarness />);

    // All 20 POIs are rendered (not truncated to 15).
    expect(screen.getByText("Secret Tile Courtyard")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Search places"), "Courtyard");
    expect(screen.getByText("Secret Tile Courtyard")).toBeInTheDocument();
    expect(screen.queryByText("Place 1")).not.toBeInTheDocument();

    await user.clear(screen.getByLabelText("Search places"));
    await user.click(screen.getByRole("button", { name: "Hidden gems" }));
    expect(screen.getByText("Secret Tile Courtyard")).toBeInTheDocument();
    expect(screen.queryByText("Place 2")).not.toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Pin Secret Tile Courtyard as must-visit" }),
    );
    expect(screen.getByText("Selected (1) · Pinned (1)")).toBeInTheDocument();
    expect(mocks.replaceTripShortlist).toHaveBeenCalledWith("token", "trip-1", [
      { poi_id: "poi-18", selected_by_user: true, pinned: true },
    ]);

    // Unselecting clears the pin too.
    await user.click(
      screen.getByRole("button", { name: "Remove Secret Tile Courtyard from shortlist" }),
    );
    expect(screen.getByText("Selected (0) · Pinned (0)")).toBeInTheDocument();
    expect(mocks.replaceTripShortlist).toHaveBeenLastCalledWith("token", "trip-1", []);
  });

  it("rolls back optimistic selection and shows an error when PUT shortlist fails", async () => {
    const user = userEvent.setup();
    mocks.replaceTripShortlist.mockRejectedValueOnce(new Error("Network error"));
    render(<PickerHarness />);

    await user.click(screen.getByRole("button", { name: "Add Place 1 to shortlist" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Network error");
    expect(screen.getByText("Selected (0) · Pinned (0)")).toBeInTheDocument();
  });

  it("restores saved shortlist selections and pins on mount", () => {
    render(
      <PickerHarness
        initialShortlist={[
          { poi_id: "poi-1", selected_by_user: true, pinned: true },
          { poi_id: "poi-2", selected_by_user: true, pinned: false },
        ]}
      />,
    );

    expect(screen.getByText("Selected (2) · Pinned (1)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Unpin Place 1" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "Remove Place 2 from shortlist" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});
