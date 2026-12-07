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
  interest_scores: {
    culture: 0.9,
    nature: 0.3,
    adventure: 0.3,
    relaxation: 0.5,
    gastronomy: 0.9,
    nightlife: 0.6,
    beach: 0.1,
    winter_sports: 0,
  },
  travel_preferences: null,
};

const interests = (culture: number, beach: number, winter_sports: number) => ({
  culture,
  nature: 0.5,
  adventure: 0.4,
  relaxation: 0.6,
  gastronomy: 0.7,
  nightlife: 0.6,
  beach,
  winter_sports,
});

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
  interest_scores:
    primary_category === "mountain_ski"
      ? interests(0.3, 0, 0.95)
      : primary_category === "beach_seaside"
        ? interests(0.4, 0.95, 0)
        : interests(0.95, 0.2, 0),
});

const DESTINATIONS = [
  destination("d1", "Lisbon", "Portugal", "city_break_cultural"),
  destination("d2", "Chamonix", "France", "mountain_ski"),
  destination("d3", "Split", "Croatia", "beach_seaside"),
  destination("d4", "Kraków", "Poland", "city_break_cultural"),
];

beforeAll(() => {
  // jsdom does not lay out pages, so it has no scrollIntoView.
  Element.prototype.scrollIntoView = vi.fn();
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

type User = ReturnType<typeof userEvent.setup>;

const continueButton = () => screen.getByRole("button", { name: "Continue" });

/** A family of four with one child, on a comfortable budget. */
async function chooseTravelersAndBudget(user: User) {
  expect(screen.getByRole("heading", { name: "Who is travelling?" })).toHaveFocus();
  expect(continueButton()).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "One traveler more" }));
  await user.click(screen.getByRole("button", { name: "One traveler more" }));
  await user.click(screen.getByRole("radio", { name: /Family/ }));
  expect(continueButton()).toBeDisabled();
  await user.click(screen.getByRole("radio", { name: "Yes" }));
  expect(screen.getByRole("group", { name: "How many of the 4 are children?" })).toHaveTextContent(
    "1child",
  );
  await user.click(continueButton());

  expect(screen.getByRole("heading", { name: "What is your budget?" })).toHaveFocus();
  expect(continueButton()).toBeDisabled();
  await user.click(screen.getByRole("radio", { name: /Comfortable/ }));
  expect(screen.getByText(/about €320–600 a day for the group/)).toBeInTheDocument();
  await user.click(continueButton());
}

const FAMILY_OF_FOUR = { count: 4, group: "family", withChildren: true, children: 1 };
// €115 a day (middle of €80–150) × 3 days × 4 people.
const COMFORTABLE_3_DAYS = {
  tier: "comfortable",
  perPersonPerDay: { min: 80, max: 150 },
  totalEur: 1380,
};

async function chooseDates(user: User) {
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

    await chooseTravelersAndBudget(user);
    expect(screen.getByRole("heading", { name: "When are you going to Kraków?" })).toBeVisible();
    await chooseDates(user);
    expect(screen.getByRole("list", { name: "Your trip, day by day" }).children).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(screen.getByText("Kraków, Poland")).toBeInTheDocument();
    expect(screen.getByText("Fri 12 Mar – Sun 14 Mar 2027")).toBeInTheDocument();
    expect(screen.getByText("4 travelers: family, 1 child")).toBeInTheDocument();
    expect(screen.getByText(/About €960–1,800 in total for the whole trip/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create itinerary" }));

    expect(mocks.rememberTripPlan).toHaveBeenCalledWith({
      startingPoint: "known",
      destination: { id: "d4", slug: "kraków", city: "Kraków", country: "Poland" },
      travelers: FAMILY_OF_FOUR,
      budget: COMFORTABLE_3_DAYS,
      startDate: "2027-03-12",
      endDate: "2027-03-14",
    });
    expect(screen.getByRole("heading", { name: "Trip details confirmed" })).toBeInTheDocument();
  });

  it("helps choose a city by feeling, by profile or at random", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} />);

    await user.click(await screen.findByRole("radio", { name: /I know where I want to go/ }));
    await user.click(continueButton());

    // The city lists closest to a culture-and-food profile carry the label.
    expect(screen.getByRole("radio", { name: /Lisbon/ })).toHaveTextContent(
      "Matches your traveler profile",
    );

    await user.click(screen.getByRole("button", { name: "Sun and sea" }));
    expect(screen.getByRole("button", { name: "Sun and sea" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual([
      expect.stringContaining("Split"),
    ]);

    await user.click(screen.getByRole("button", { name: "Snow and skiing" }));
    await user.click(screen.getByRole("button", { name: "Surprise me" }));
    expect(screen.getByRole("radio", { name: /Chamonix/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText("Surprise pick: Chamonix, France.")).toBeInTheDocument();
    expect(continueButton()).toBeEnabled();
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

    await chooseTravelersAndBudget(user);
    await chooseDates(user);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByText("Mountain")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create itinerary" }));
    expect(mocks.rememberTripPlan).toHaveBeenCalledWith({
      startingPoint: "suggest",
      tripType: "mountain_ski",
      travelers: FAMILY_OF_FOUR,
      budget: COMFORTABLE_3_DAYS,
      startDate: "2027-03-12",
      endDate: "2027-03-14",
    });
  });

  it("goes back to an earlier step from the review", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);

    // Arriving from a city's page, the planner opens on the travelers.
    expect(await screen.findByRole("heading", { name: "Who is travelling?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "One traveler fewer" }));
    expect(screen.queryByRole("radiogroup", { name: "Who is going?" })).not.toBeInTheDocument();
    await user.click(continueButton());
    await user.click(screen.getByRole("radio", { name: /Premium/ }));
    await user.click(continueButton());
    // Trips longer than a week are fine.
    await user.click(screen.getByRole("button", { name: /^Friday 12 March 2027/ }));
    await user.click(screen.getByRole("button", { name: /^Tuesday 23 March 2027/ }));
    expect(screen.getByRole("list", { name: "Your trip, day by day" }).children).toHaveLength(12);
    await user.click(screen.getByRole("button", { name: "Continue" }));

    expect(screen.getByText("Just you")).toBeInTheDocument();
    expect(screen.getByText("12 days, 11 nights")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Change city" }));
    expect(screen.getByRole("radio", { name: /Split/ })).toHaveAttribute("aria-checked", "true");
  });

  it("marks the budget that matches the traveler's comfort preference", async () => {
    const user = userEvent.setup();
    mocks.fetchUserProfile.mockResolvedValue({
      ...READY_PROFILE,
      travel_preferences: {
        travel_pace: "balanced",
        climate_preference: "mild",
        crowd_tolerance: "medium",
        comfort_preference: "premium",
      },
    });
    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);

    await screen.findByRole("heading", { name: "Who is travelling?" });
    await user.click(screen.getByRole("radio", { name: /A couple/ }));
    expect(screen.queryByText("Are any children coming?")).not.toBeInTheDocument();
    await user.click(continueButton());

    expect(screen.getByRole("radio", { name: /Premium/ })).toHaveTextContent(
      "Matches your profile",
    );
    // The budget is required: nothing is chosen for the traveler.
    expect(screen.getByRole("radio", { name: /Premium/ })).toHaveAttribute("aria-checked", "false");
    expect(continueButton()).toBeDisabled();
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
