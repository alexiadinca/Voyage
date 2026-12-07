import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import type { Destination } from "@/types/destination";
import type { UserProfile } from "@/types/profile";

import { PlanTripWizard } from "./PlanTripWizard";

const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };
let session: { status: "loading" | "signed-in" | "signed-out"; user: { id: string } | null };

const mocks = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchUserProfile: vi.fn<(token: string) => Promise<UserProfile>>(),
  fetchDestinations: vi.fn<() => Promise<Destination[]>>(),
  rememberTripPlan: vi.fn(),
};

vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({ useSession: () => session }));
vi.mock("@/lib/profile/api", () => ({
  ProfileApiError: class ProfileApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
  getAccessToken: () => mocks.getAccessToken(),
  fetchUserProfile: (token: string) => mocks.fetchUserProfile(token),
}));
vi.mock("@/lib/destinations/api", () => ({
  fetchDestinations: () => mocks.fetchDestinations(),
}));
vi.mock("@/lib/itineraries/trip-plan-storage", () => ({
  rememberTripPlan: (request: unknown) => mocks.rememberTripPlan(request),
}));

const READY_PROFILE: UserProfile = {
  onboarding_completed: true,
  destination_picks_completed: true,
  questionnaire_version: 1,
  profile_revision: 1,
  completed_at: "2026-11-01T10:00:00Z",
  interest_scores: null,
  travel_preferences: null,
};

const destination = (
  id: string,
  city: string,
  country: string,
  primary_category: Destination["primary_category"],
): Destination => ({
  id,
  slug: city.toLowerCase(),
  city,
  country,
  primary_category,
  latitude: 0,
  longitude: 0,
  description: "",
});

const DESTINATIONS = [
  destination("d1", "Lisbon", "Portugal", "city_break_cultural"),
  destination("d2", "Chamonix", "France", "mountain_ski"),
  destination("d3", "Split", "Croatia", "beach_seaside"),
  destination("d4", "Kraków", "Poland", "city_break_cultural"),
];

beforeAll(() => {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: true,
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
});

beforeEach(() => {
  vi.clearAllMocks();
  session = { status: "signed-in", user: { id: "user-1" } };
  mocks.getAccessToken.mockResolvedValue("token");
  mocks.fetchUserProfile.mockResolvedValue(READY_PROFILE);
  mocks.fetchDestinations.mockResolvedValue(DESTINATIONS);
});

const TODAY = "2027-03-10";

async function chooseDates(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: /^Friday 12 March 2027/ }));
  await user.click(screen.getByRole("button", { name: /^Sunday 14 March 2027/ }));
}

describe("PlanTripWizard", () => {
  it("plans a trip to a city the traveler already knows", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} />);

    await screen.findByRole("heading", { name: "Do you already know where you want to go?" });
    const next = screen.getByRole("button", { name: "Continue" });
    expect(next).toBeDisabled();

    await user.click(screen.getByRole("radio", { name: /I know where I want to go/ }));
    await user.click(next);

    expect(screen.getByRole("heading", { name: "Which city are you visiting?" })).toHaveFocus();
    await user.type(screen.getByRole("searchbox", { name: "Search cities" }), "krakow");
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    await user.click(screen.getByRole("radio", { name: /Kraków/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(screen.getByRole("heading", { name: "When are you going to Kraków?" })).toBeVisible();
    await chooseDates(user);
    expect(screen.getByRole("list", { name: "Your trip, day by day" }).children).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(screen.getByText("Kraków, Poland")).toBeInTheDocument();
    expect(screen.getByText("Fri 12 Mar – Sun 14 Mar 2027")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create itinerary" }));

    expect(mocks.rememberTripPlan).toHaveBeenCalledWith({
      startingPoint: "known",
      destination: { id: "d4", slug: "kraków", city: "Kraków", country: "Poland" },
      startDate: "2027-03-12",
      endDate: "2027-03-14",
    });
    expect(screen.getByRole("heading", { name: "Trip details confirmed" })).toBeInTheDocument();
  });

  it("asks for a kind of trip when the traveler wants a suggestion", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} />);

    await user.click(await screen.findByRole("radio", { name: /Help me choose/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(screen.getByRole("heading", { name: "What kind of trip do you want?" })).toHaveFocus();
    const cityBreak = screen.getByRole("radio", { name: /City break/ });
    expect(cityBreak).toHaveTextContent("2 cities");
    await user.click(screen.getByRole("radio", { name: /Mountain/ }));
    await user.click(screen.getByRole("button", { name: "Continue" }));

    await chooseDates(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByText("Mountain")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create itinerary" }));
    expect(mocks.rememberTripPlan).toHaveBeenCalledWith({
      startingPoint: "suggest",
      tripType: "mountain_ski",
      startDate: "2027-03-12",
      endDate: "2027-03-14",
    });
  });

  it("goes back to an earlier step from the review", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);

    // Arriving from a city's page, the planner opens on the dates.
    expect(
      await screen.findByRole("heading", { name: "When are you going to Split?" }),
    ).toBeInTheDocument();
    await chooseDates(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));

    await user.click(screen.getByRole("button", { name: "Change city" }));
    expect(screen.getByRole("radio", { name: /Split/ })).toHaveAttribute("aria-checked", "true");
  });

  it("sends travelers without a profile to the questionnaire first", async () => {
    mocks.fetchUserProfile.mockResolvedValue({ ...READY_PROFILE, onboarding_completed: false });
    render(<PlanTripWizard today={TODAY} initialDestinationSlug="lisbon" />);

    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith(
        "/onboarding?next=%2Fplan%3Fdestination%3Dlisbon",
      ),
    );
  });

  it("sends signed-out visitors to log in", async () => {
    session = { status: "signed-out", user: null };
    render(<PlanTripWizard today={TODAY} />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fplan"));
  });

  it("offers a retry when the planner cannot load", async () => {
    const user = userEvent.setup();
    mocks.fetchDestinations.mockRejectedValueOnce(new Error("offline"));
    render(<PlanTripWizard today={TODAY} />);

    await user.click(await screen.findByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { name: "Do you already know where you want to go?" }),
    ).toBeInTheDocument();
  });
});
