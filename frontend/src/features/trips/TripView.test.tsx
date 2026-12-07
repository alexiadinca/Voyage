import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { SavedTripDetail } from "@/types/trip";

import { TripView } from "./TripView";

const router = { replace: vi.fn(), push: vi.fn() };
const session = { status: "signed-in" as const, user: { id: "user-1" } };
const mocks = {
  fetchTripItinerary: vi.fn<(token: string, id: string) => Promise<SavedTripDetail>>(),
  readTripPlan: vi.fn(),
};

const { MockApiError } = vi.hoisted(() => ({
  MockApiError: class MockApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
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

beforeEach(() => {
  vi.clearAllMocks();
  mocks.readTripPlan.mockReturnValue(null);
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
});
