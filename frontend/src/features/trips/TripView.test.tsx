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
  MapView: ({ label, markers }: { label: string; markers: { title: string }[] }) => (
    <ul aria-label={label}>
      {markers.map((m) => (
        <li key={m.title}>{m.title}</li>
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
    expect(screen.getByText("Landmark, entry about €8")).toBeInTheDocument();
    expect(
      screen.getByText("Opening hours are not known. Check before you go."),
    ).toBeInTheDocument();
    const map = screen.getByRole("list", { name: "Map of day 1" });
    expect(
      within(map)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Belém Tower", "Time Out Market"]);

    await user.click(screen.getByRole("button", { name: /Day 2/ }));
    expect(
      within(screen.getByRole("list", { name: "Map of day 2" })).getByText("Gulbenkian Museum"),
    ).toBeInTheDocument();
    expect(screen.getByText("Museum, free entry")).toBeInTheDocument();
    expect(screen.queryByText("Belém Tower")).not.toBeInTheDocument();

    expect(screen.getByText("Over budget")).toBeInTheDocument();
    expect(screen.getByText("€120")).toBeInTheDocument();
    expect(screen.getByText("Not included: flights, shopping.")).toBeInTheDocument();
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
