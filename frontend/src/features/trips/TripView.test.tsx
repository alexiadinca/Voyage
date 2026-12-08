import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DestinationPOIsResponse, POIItem } from "@/types/poi";
import type {
  ItineraryItemPatchPayload,
  SavedTripDetail,
  TripItineraryGenerateResponse,
  TripSavePayload,
  TripShortlistItemInput,
} from "@/types/trip";

import { TripView } from "./TripView";

const router = { replace: vi.fn(), push: vi.fn() };
const session = { status: "signed-in" as const, user: { id: "user-1" } };
const mocks = {
  fetchTripItinerary: vi.fn<(token: string, id: string) => Promise<SavedTripDetail>>(),
  generateTripItinerary:
    vi.fn<
      (token: string, id: string, payload?: unknown) => Promise<TripItineraryGenerateResponse>
    >(),
  saveTripItinerary:
    vi.fn<(token: string, id: string, payload: TripSavePayload) => Promise<SavedTripDetail>>(),
  patchItineraryItem:
    vi.fn<
      (
        token: string,
        tripId: string,
        itemId: string,
        payload: ItineraryItemPatchPayload,
      ) => Promise<SavedTripDetail>
    >(),
  replaceTripShortlist:
    vi.fn<(token: string, tripId: string, items: TripShortlistItemInput[]) => Promise<unknown>>(),
  fetchDestinationPois: vi.fn<(slug: string) => Promise<DestinationPOIsResponse>>(),
  readTripPlan: vi.fn(),
};

const { MockApiError } = vi.hoisted(() => ({
  MockApiError: class MockApiError extends Error {
    status: number;
    details: { field?: string | null; message: string; type?: string | null }[];
    constructor(
      message: string,
      status: number,
      details: { field?: string | null; message: string; type?: string | null }[] = [],
    ) {
      super(message);
      this.status = status;
      this.details = details;
    }
  },
}));

vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({ useSession: () => session }));
vi.mock("@/lib/profile/api", () => ({
  ProfileApiError: MockApiError,
  getAccessToken: async () => "token",
}));
vi.mock("@/lib/trips/api", () => ({
  fetchTripItinerary: (token: string, id: string) => mocks.fetchTripItinerary(token, id),
  generateTripItinerary: (token: string, id: string, payload?: unknown) =>
    mocks.generateTripItinerary(token, id, payload),
  saveTripItinerary: (token: string, id: string, payload: TripSavePayload) =>
    mocks.saveTripItinerary(token, id, payload),
  patchItineraryItem: (
    token: string,
    tripId: string,
    itemId: string,
    payload: ItineraryItemPatchPayload,
  ) => mocks.patchItineraryItem(token, tripId, itemId, payload),
  replaceTripShortlist: (token: string, tripId: string, items: TripShortlistItemInput[]) =>
    mocks.replaceTripShortlist(token, tripId, items),
}));
vi.mock("@/lib/destinations/api", () => ({
  fetchDestinationPois: (slug: string) => mocks.fetchDestinationPois(slug),
}));
vi.mock("@/lib/itineraries/trip-plan-storage", () => ({
  readTripPlan: (id: string) => mocks.readTripPlan(id),
}));
vi.mock("@/components/map/MapView", () => ({
  MapView: ({
    label,
    mode,
    selectedId,
    markers,
    onSelect,
  }: {
    label: string;
    mode?: string;
    selectedId?: string | null;
    markers: { id: string; title: string; order?: number }[];
    onSelect?: (id: string | null) => void;
  }) => (
    <ul aria-label={label} data-mode={mode} data-selected-id={selectedId ?? ""}>
      {markers.map((m) => (
        <li key={m.id}>
          <button type="button" onClick={() => onSelect?.(m.id)}>
            {m.order ? `${m.order}. ${m.title}` : m.title}
          </button>
        </li>
      ))}
    </ul>
  ),
}));

const TRIP: SavedTripDetail = {
  id: "trip-1",
  status: "saved",
  destination_id: "d1",
  destination: {
    id: "d1",
    slug: "lisbon",
    city: "Lisbon",
    country: "Portugal",
    latitude: 38.7,
    longitude: -9.1,
  },
  start_date: "2027-03-12",
  end_date: "2027-03-13",
  trip_days: 2,
  total_budget_eur: "1380.00",
  traveler_count: 2,
  travel_group: null,
  children_count: 0,
  budget_per_person_eur: "690.00",
  saved_at: "2026-12-01T10:00:00Z",
  itinerary_items: [
    {
      id: "i2",
      poi_id: "p2",
      name: "Time Out Market",
      category: "restaurant",
      latitude: 38.7,
      longitude: -9.1,
      scheduled_date: "2027-03-12",
      time_slot: "afternoon",
      start_time: "13:00:00",
      end_time: "14:30:00",
      duration_minutes: 90,
      position: 2,
      opening_hours: null,
      opening_hours_status: "unknown",
      opening_hours_warning: "Opening hours are not known. Check before you go.",
      admission_cost_eur: null,
      website: null,
      notes: null,
    },
    {
      id: "i1",
      poi_id: "p1",
      name: "Belém Tower",
      category: "landmark",
      latitude: 38.69,
      longitude: -9.21,
      scheduled_date: "2027-03-12",
      time_slot: "morning",
      start_time: "09:30:00",
      end_time: "11:00:00",
      duration_minutes: 90,
      position: 1,
      opening_hours: "10:00-17:30",
      opening_hours_status: "known",
      opening_hours_warning: null,
      admission_cost_eur: 8,
      website: null,
      notes: null,
    },
    {
      id: "i3",
      poi_id: "p3",
      name: "Gulbenkian Museum",
      category: "museum",
      latitude: 38.73,
      longitude: -9.15,
      scheduled_date: "2027-03-13",
      time_slot: "morning",
      start_time: "10:00:00",
      end_time: "12:00:00",
      duration_minutes: 120,
      position: 1,
      opening_hours: null,
      opening_hours_status: "known",
      opening_hours_warning: null,
      admission_cost_eur: 0,
      website: null,
      notes: null,
    },
  ],
  cost_estimate: {
    estimated_total_eur: "1500.00",
    user_budget_eur: "1380.00",
    remaining_budget_eur: "-120.00",
    warnings: ["The estimate is above your budget."],
    exclusions: ["flights", "shopping"],
    is_indicative: true,
  },
};

const SAMPLE_POIS: POIItem[] = [
  {
    id: "p1",
    destination_slug: "lisbon",
    source_id: "node/1",
    osm_type: "node",
    osm_id: 1,
    name: "Belém Tower",
    category: "landmark",
    interest_tags: ["history"],
    latitude: 38.69,
    longitude: -9.21,
    description: "Iconic riverside tower.",
    admission_cost_eur: 8,
    admission_fee_status: "known_amount",
    opening_hours: "10:00-17:30",
    website: null,
    visit_duration_minutes: 90,
    indoor_outdoor: "outdoor",
    rating: 4.6,
    review_count: 1200,
    popularity_score: 0.9,
    is_hidden_gem: false,
    wikidata_id: null,
    wikipedia_url: null,
    google_maps_url: null,
    image_url: null,
    image_attribution: null,
    source: "openstreetmap_overpass",
    source_attribution: "Data © OpenStreetMap contributors (ODbL)",
    verification_status: "auto_validated",
  },
  {
    id: "p4",
    destination_slug: "lisbon",
    source_id: "node/4",
    osm_type: "node",
    osm_id: 4,
    name: "LX Factory",
    category: "entertainment",
    interest_tags: ["street_art"],
    latitude: 38.7,
    longitude: -9.18,
    description: "Creative market and dining hub.",
    admission_cost_eur: 0,
    admission_fee_status: "free",
    opening_hours: "Mo-Su 09:00-22:00",
    website: null,
    visit_duration_minutes: 90,
    indoor_outdoor: "mixed",
    rating: 4.5,
    review_count: 850,
    popularity_score: 0.75,
    is_hidden_gem: true,
    wikidata_id: null,
    wikipedia_url: null,
    google_maps_url: null,
    image_url: null,
    image_attribution: null,
    source: "openstreetmap_overpass",
    source_attribution: "Data © OpenStreetMap contributors (ODbL)",
    verification_status: "auto_validated",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
  mocks.readTripPlan.mockReturnValue(null);
  mocks.fetchDestinationPois.mockResolvedValue({
    destination_slug: "lisbon",
    items: SAMPLE_POIS,
    total: SAMPLE_POIS.length,
    limit: 200,
    offset: 0,
    available_categories: { landmark: 1, entertainment: 1 },
    eligible_for_full_planning: true,
    source_attribution: "Data © OpenStreetMap contributors (ODbL)",
  });
  mocks.replaceTripShortlist.mockResolvedValue({
    trip_id: "trip-1",
    destination_id: "d1",
    items: [],
    total: 0,
    pinned_count: 0,
    selected_count: 0,
  });
});

describe("TripView", () => {
  it("shows the itinerary day by day with a map and the cost", async () => {
    const user = userEvent.setup();
    mocks.fetchTripItinerary.mockResolvedValue(TRIP);
    render(<TripView tripId="trip-1" />);

    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Lisbon");
    expect(screen.getByText("2 travelers")).toBeInTheDocument();

    const morning = screen.getByRole("heading", { name: "Morning" }).nextElementSibling!;
    expect(within(morning as HTMLElement).getByText("Belém Tower")).toBeInTheDocument();
    expect(screen.getByText("Landmark · 1h 30m, entry about €8")).toBeInTheDocument();
    expect(
      screen.getByText("Opening hours are not known. Check before you go."),
    ).toBeInTheDocument();
    const map = screen.getByRole("list", { name: "Map of day 1" });
    expect(map).toHaveAttribute("data-mode", "itinerary");
    expect(
      within(map)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["1. Belém Tower", "2. Time Out Market"]);

    await user.click(screen.getByRole("button", { name: /Day 2/ }));
    expect(
      within(screen.getByRole("list", { name: "Map of day 2" })).getByText("1. Gulbenkian Museum"),
    ).toBeInTheDocument();
    expect(screen.getByText("Museum · 2h, free entry")).toBeInTheDocument();
    expect(screen.queryByText("Belém Tower")).not.toBeInTheDocument();

    expect(screen.getByText("Over budget")).toBeInTheDocument();
    expect(screen.getByText("€120")).toBeInTheDocument();
    expect(screen.getByText("Not included: flights, shopping.")).toBeInTheDocument();
  });

  it("focuses marker 3 on day 2, syncs marker clicks back to the list, and supports repeated POI visits", async () => {
    const user = userEvent.setup();
    mocks.fetchTripItinerary.mockResolvedValue({
      ...TRIP,
      itinerary_items: [
        ...TRIP.itinerary_items,
        {
          id: "i4",
          poi_id: "p3",
          name: "Gulbenkian Museum",
          category: "museum",
          latitude: 38.73,
          longitude: -9.15,
          scheduled_date: "2027-03-13",
          time_slot: "afternoon",
          start_time: "14:00:00",
          end_time: "15:30:00",
          duration_minutes: 90,
          position: 2,
          opening_hours: null,
          opening_hours_status: "known",
          opening_hours_warning: null,
          admission_cost_eur: 0,
          website: null,
          notes: null,
        },
        {
          id: "i5",
          poi_id: "p5",
          name: "Bairro Alto Viewpoint",
          category: "viewpoint",
          latitude: 38.71,
          longitude: -9.14,
          scheduled_date: "2027-03-13",
          time_slot: "evening",
          start_time: "18:30:00",
          end_time: "19:30:00",
          duration_minutes: 60,
          position: 3,
          opening_hours: null,
          opening_hours_status: "known",
          opening_hours_warning: null,
          admission_cost_eur: 0,
          website: null,
          notes: null,
        },
      ],
    });
    render(<TripView tripId="trip-1" />);

    await user.click(await screen.findByRole("button", { name: /Day 2/ }));
    const eveningList = screen.getByRole("heading", { name: "Evening" })
      .nextElementSibling as HTMLElement;
    const stop3Button = within(eveningList).getByRole("button", { name: /Bairro Alto Viewpoint/ });
    await user.click(stop3Button);

    const map = screen.getByRole("list", { name: "Map of day 2" });
    expect(map).toHaveAttribute("data-selected-id", "i5");
    expect(stop3Button).toHaveAttribute("aria-pressed", "true");

    // Clicking the repeated-visit marker selects only that specific item by itinerary-item ID.
    await user.click(within(map).getByRole("button", { name: "2. Gulbenkian Museum" }));
    expect(map).toHaveAttribute("data-selected-id", "i4");
    const dayStopsList = screen
      .getByRole("heading", { name: "Morning" })
      .closest("div.flex.flex-col.gap-6") as HTMLElement;
    const stopButtons = within(dayStopsList).getAllByRole("button", { name: /Gulbenkian Museum/ });
    expect(stopButtons[0]).toHaveAttribute("aria-pressed", "false");
    expect(stopButtons[1]).toHaveAttribute("aria-pressed", "true");
  });

  it("shows 0 nights on a 1-day sparse trip, flags missing hours, unknown fees, remaining budget, and flight exclusions", async () => {
    mocks.fetchTripItinerary.mockResolvedValue({
      ...TRIP,
      start_date: "2027-03-12",
      end_date: "2027-03-12",
      trip_days: 1,
      traveler_count: 3,
      total_budget_eur: "500.00",
      itinerary_items: [
        {
          id: "i1",
          poi_id: "p1",
          name: "Belém Tower",
          category: "landmark",
          latitude: 38.69,
          longitude: -9.21,
          scheduled_date: "2027-03-12",
          time_slot: "morning",
          start_time: "09:30:00",
          end_time: "11:00:00",
          duration_minutes: 90,
          position: 1,
          opening_hours: null,
          opening_hours_status: "unknown",
          opening_hours_warning: null,
          admission_cost_eur: null,
          admission_fee_status: "unknown",
          website: null,
          notes: null,
        },
      ],
      cost_estimate: {
        estimated_total_eur: "120.00",
        user_budget_eur: "500.00",
        remaining_budget_eur: "380.00",
        cost_breakdown: {
          accommodation_eur: "0.00",
          food_eur: "90.00",
          local_transport_eur: "30.00",
          attractions_eur: "0.00",
          unknown_admission_count: 1,
        },
        warnings: [],
        exclusions: ["Travel insurance"],
        is_indicative: true,
      },
    });
    render(<TripView tripId="trip-1" />);

    expect(
      await screen.findByText("3 travelers · 1 day, 0 nights · Indicative estimate"),
    ).toBeInTheDocument();
    expect(screen.getByText("Landmark · 1h 30m, entry price unknown")).toBeInTheDocument();
    expect(
      screen.getByText("Opening hours are not known. Check before you go."),
    ).toBeInTheDocument();
    expect(screen.getByText("Free time left in the rest of the day.")).toBeInTheDocument();

    const breakdown = screen.getByRole("region", { name: "Estimated group cost" });
    expect(within(breakdown).getByText("Accommodation (0 nights)")).toBeInTheDocument();
    expect(within(breakdown).getByText("Remaining budget")).toBeInTheDocument();
    expect(within(breakdown).getByText("€380")).toBeInTheDocument();
    expect(
      within(breakdown).getByText(/1 scheduled visit has unknown admission prices and is excluded/),
    ).toBeInTheDocument();
    expect(
      within(breakdown).getByText("Not included: Flights, Travel insurance."),
    ).toBeInTheDocument();
  });

  it("explains a trip whose days are not planned yet, with the planner's details", async () => {
    // Who travels comes from the trip itself, so it shows on any device.
    mocks.fetchTripItinerary.mockResolvedValue({
      ...TRIP,
      status: "draft",
      traveler_count: 4,
      travel_group: "family",
      children_count: 2,
      itinerary_items: [],
      cost_estimate: null,
    });
    mocks.readTripPlan.mockReturnValue({ budget: { tier: "comfortable" } });
    render(<TripView tripId="trip-1" />);

    expect(
      await screen.findByRole("heading", { name: "Your days are not planned yet" }),
    ).toBeInTheDocument();
    expect(screen.getByText("4 travelers: family, 2 children")).toBeInTheDocument();
    expect(screen.getByText("Comfortable, €80–150 per person a day")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Explore places in Lisbon" })).toHaveAttribute(
      "href",
      "/destinations/lisbon",
    );
  });

  it("says when the trip does not exist", async () => {
    mocks.fetchTripItinerary.mockRejectedValue(new MockApiError("Trip not found.", 404));
    render(<TripView tripId="nope" />);
    expect(
      await screen.findByRole("heading", { name: "This trip could not be found" }),
    ).toBeInTheDocument();
  });

  it("picks and pins a place on a draft trip, generates a preview with warnings, and saves it", async () => {
    const user = userEvent.setup();
    mocks.fetchTripItinerary.mockResolvedValue({
      ...TRIP,
      status: "draft",
      saved_at: null,
      shortlist: [],
      itinerary_items: [],
      cost_estimate: null,
    });

    const generated: TripItineraryGenerateResponse = {
      trip_id: "trip-1",
      destination_slug: "lisbon",
      timezone: "Europe/Lisbon",
      start_date: "2027-03-12",
      end_date: "2027-03-13",
      day_count: 2,
      days: [
        {
          day_index: 1,
          scheduled_date: "2027-03-12",
          total_scheduled_minutes: 90,
          free_minutes: 390,
          items: [
            {
              poi_id: "p1",
              name: "Belém Tower",
              category: "landmark",
              latitude: 38.69,
              longitude: -9.21,
              scheduled_date: "2027-03-12",
              time_slot: "morning",
              start_time: "09:00:00",
              end_time: "10:30:00",
              duration_minutes: 90,
              position: 1,
              priority_tier: "pinned",
              pinned: true,
              selected_by_user: true,
              opening_hours: "10:00-17:30",
              opening_hours_status: "known",
              opening_hours_warning: null,
              admission_cost_eur: 8,
              admission_fee_status: "known_amount",
              indoor_outdoor: "outdoor",
              website: null,
            },
          ],
        },
        {
          day_index: 2,
          scheduled_date: "2027-03-13",
          total_scheduled_minutes: 0,
          free_minutes: 480,
          items: [],
        },
      ],
      infeasible_selections: [
        {
          poi_id: "p4",
          name: "LX Factory",
          category: "entertainment",
          priority_tier: "selected",
          pinned: false,
          selected_by_user: true,
          reason_code: "closed_during_trip_dates",
          explanation: "LX Factory is closed on all trip dates.",
        },
      ],
      warnings: ["1 selected attraction could not be scheduled."],
      cost_estimate: {
        estimated_total_eur: "420.00",
        user_budget_eur: "1380.00",
        remaining_budget_eur: "960.00",
        cost_breakdown: {
          accommodation_eur: "200.00",
          food_eur: "160.00",
          local_transport_eur: "44.00",
          attractions_eur: "16.00",
          unknown_admission_count: 0,
        },
        warnings: [],
        exclusions: ["Flights"],
        is_indicative: true,
      },
      scorer_version: "curated_heuristic_v1",
    };
    mocks.generateTripItinerary.mockResolvedValue(generated);
    mocks.saveTripItinerary.mockResolvedValue({
      ...TRIP,
      itinerary_items: [TRIP.itinerary_items[1]],
    });

    render(<TripView tripId="trip-1" />);

    expect(await screen.findByText("Pick & pin places in Lisbon")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pin Belém Tower as must-visit" }));
    expect(mocks.replaceTripShortlist).toHaveBeenCalledWith("token", "trip-1", [
      { poi_id: "p1", selected_by_user: true, pinned: true },
    ]);

    await user.click(screen.getByRole("button", { name: "Generate itinerary" }));
    expect(mocks.generateTripItinerary).toHaveBeenCalledWith("token", "trip-1", {
      include_recommended_fillers: true,
    });
    expect(await screen.findByText("LX Factory is closed on all trip dates.")).toBeInTheDocument();
    expect(screen.getByText("Belém Tower")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save itinerary" }));
    expect(mocks.saveTripItinerary).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Your itinerary has been saved.")).toBeInTheDocument();
  });

  it("edits a single saved stop via PATCH and updates stop, map, and cost summary", async () => {
    const user = userEvent.setup();
    mocks.fetchTripItinerary.mockResolvedValue(TRIP);
    mocks.patchItineraryItem.mockResolvedValue({
      ...TRIP,
      itinerary_items: [
        {
          ...TRIP.itinerary_items[1],
          start_time: "10:00:00",
          end_time: "11:30:00",
          notes: "Arrive early",
        },
        TRIP.itinerary_items[0],
        TRIP.itinerary_items[2],
      ],
      cost_estimate: {
        ...TRIP.cost_estimate!,
        estimated_total_eur: "1520.00",
        remaining_budget_eur: "-140.00",
      },
    });

    render(<TripView tripId="trip-1" />);
    await screen.findByText("Belém Tower");

    await user.click(screen.getByRole("button", { name: "Edit stop 1" }));
    const dialog = screen.getByRole("dialog");
    const startInput = within(dialog).getByLabelText("Start time");
    await user.clear(startInput);
    await user.type(startInput, "10:00");
    await user.type(within(dialog).getByLabelText("Notes"), "Arrive early");
    await user.click(within(dialog).getByRole("button", { name: "Save stop" }));

    expect(mocks.patchItineraryItem).toHaveBeenCalledWith("token", "trip-1", "i1", {
      poi_id: "p1",
      scheduled_date: "2027-03-12",
      start_time: "10:00:00",
      end_time: "11:00:00",
      time_slot: "morning",
      notes: "Arrive early",
    });
    expect(await screen.findByText("Arrive early")).toBeInTheDocument();
    expect(screen.getByText("€140")).toBeInTheDocument();
  });

  it("adds a stop to a free day, removes a stop, guards the last stop, and saves via POST /save", async () => {
    const user = userEvent.setup();
    const singleStopTrip: SavedTripDetail = {
      ...TRIP,
      itinerary_items: [TRIP.itinerary_items[1]],
    };
    mocks.fetchTripItinerary.mockResolvedValue(singleStopTrip);
    mocks.saveTripItinerary.mockResolvedValue({
      ...TRIP,
      itinerary_items: [
        TRIP.itinerary_items[1],
        {
          ...TRIP.itinerary_items[2],
          id: "i-new",
          poi_id: "p4",
          name: "LX Factory",
          category: "entertainment",
        },
      ],
    });

    render(<TripView tripId="trip-1" />);
    await screen.findByText("Belém Tower");

    // Removing the only remaining stop is disabled.
    expect(screen.getByRole("button", { name: "Remove stop 1" })).toBeDisabled();

    // Switch to empty Day 2 and add a stop.
    await user.click(screen.getByRole("button", { name: /Day 2/ }));
    await user.click(screen.getByRole("button", { name: /\+ Add stop to/ }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /LX Factory/ }));
    await user.click(within(dialog).getByRole("button", { name: "Add to itinerary" }));

    expect(await screen.findByText("LX Factory")).toBeInTheDocument();
    // Now Day 2 has 1 stop, total 2 stops -> Save itinerary persists via POST /save.
    await user.click(screen.getByRole("button", { name: "Save itinerary" }));
    expect(mocks.saveTripItinerary).toHaveBeenCalledTimes(1);

    // Removing a stop when 2 exist is enabled and marks itinerary dirty.
    await user.click(screen.getByRole("button", { name: "Remove stop 1" }));
    expect(screen.getByRole("button", { name: "Save itinerary" })).toBeInTheDocument();
  });

  it("shows inline overlap warnings and backend 422 errors without losing dialog input", async () => {
    const user = userEvent.setup();
    mocks.fetchTripItinerary.mockResolvedValue(TRIP);
    mocks.patchItineraryItem.mockRejectedValue(
      new MockApiError("Trip itinerary validation failed.", 422, [
        {
          field: "items.0.start_time",
          message: "Backend overlap rejected.",
          type: "overlapping_activity",
        },
      ]),
    );

    render(<TripView tripId="trip-1" />);
    await screen.findByText("Belém Tower");

    await user.click(screen.getByRole("button", { name: "Edit stop 1" }));
    const dialog = screen.getByRole("dialog");
    const endInput = within(dialog).getByLabelText("End time");
    await user.clear(endInput);
    await user.type(endInput, "13:30");

    expect(within(dialog).getByText(/This time window overlaps another stop/)).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText("Notes"), "Keep me");
    await user.click(within(dialog).getByRole("button", { name: "Save stop" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Backend overlap rejected.");
    expect(within(dialog).getByLabelText("Notes")).toHaveValue("Keep me");
  });
});
