import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import type { PlanDraft } from "@/lib/itineraries/trip-plan-storage";
import type { Destination } from "@/types/destination";
import type { DestinationPicks } from "@/types/destination-picks";
import type { UserProfile } from "@/types/profile";
import type {
  DestinationRecommendationRequest,
  DestinationRecommendationsResponse,
} from "@/types/recommendation";
import type { TripCreatePayload, TripDraft } from "@/types/trip";
import type {
  WeatherTripPreviewItem,
  WeatherTripPreviewRequest,
  WeatherTripPreviewResponse,
} from "@/types/weather";

import { PlanTripWizard } from "./PlanTripWizard";
import { resetWeatherPreviewCache } from "./useTripWeatherPreview";

const router = { replace: vi.fn(), push: vi.fn(), refresh: vi.fn() };
let session: { status: "loading" | "signed-in" | "signed-out"; user: { id: string } | null };

const mocks = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchUserProfile: vi.fn<(token: string) => Promise<UserProfile>>(),
  fetchDestinations: vi.fn<() => Promise<Destination[]>>(),
  fetchTripWeatherPreview:
    vi.fn<
      (
        token: string,
        payload: WeatherTripPreviewRequest,
        signal?: AbortSignal,
      ) => Promise<WeatherTripPreviewResponse>
    >(),
  fetchDestinationPicks: vi.fn<(token: string) => Promise<DestinationPicks>>(),
  fetchDestinationRecommendations:
    vi.fn<
      (
        token: string,
        payload: DestinationRecommendationRequest,
      ) => Promise<DestinationRecommendationsResponse>
    >(),
  createTrip: vi.fn<(token: string, payload: TripCreatePayload) => Promise<{ id: string }>>(),
  fetchTrip: vi.fn<(token: string, id: string) => Promise<TripDraft>>(),
  assignTripDestination: vi.fn<(token: string, id: string, destId: string) => Promise<TripDraft>>(),
  rememberTripPlan: vi.fn(),
  readPlanDraft: vi.fn<(userId: string) => PlanDraft | null>(),
  writePlanDraft: vi.fn(),
  clearPlanDraft: vi.fn(),
};

// Hoisted with the vi.mock factories that use it.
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
  getAccessToken: () => mocks.getAccessToken(),
  fetchUserProfile: (token: string) => mocks.fetchUserProfile(token),
}));
vi.mock("@/lib/profile/destination-picks", () => ({
  destinationPicksHref: (next: string) =>
    `/onboarding/destinations?next=${encodeURIComponent(next)}`,
  fetchDestinationPicks: (token: string) => mocks.fetchDestinationPicks(token),
}));
vi.mock("@/lib/destinations/api", () => ({
  fetchDestinations: () => mocks.fetchDestinations(),
}));
vi.mock("@/lib/weather/api", () => ({
  fetchTripWeatherPreview: (
    token: string,
    payload: WeatherTripPreviewRequest,
    signal?: AbortSignal,
  ) => mocks.fetchTripWeatherPreview(token, payload, signal),
}));
vi.mock("@/lib/recommendations/api", () => ({
  fetchDestinationRecommendations: (token: string, payload: DestinationRecommendationRequest) =>
    mocks.fetchDestinationRecommendations(token, payload),
}));
vi.mock("@/lib/trips/api", () => ({
  createTrip: (token: string, payload: TripCreatePayload) => mocks.createTrip(token, payload),
  fetchTrip: (token: string, id: string) => mocks.fetchTrip(token, id),
  assignTripDestination: (token: string, id: string, destId: string) =>
    mocks.assignTripDestination(token, id, destId),
}));
vi.mock("@/lib/itineraries/trip-plan-storage", () => ({
  rememberTripPlan: (...args: unknown[]) => mocks.rememberTripPlan(...args),
  readPlanDraft: (userId: string) => mocks.readPlanDraft(userId),
  writePlanDraft: (draft: unknown) => mocks.writePlanDraft(draft),
  clearPlanDraft: () => mocks.clearPlanDraft(),
}));
// Leaflet does not run in jsdom: a list of marker buttons stands in for the map.
vi.mock("@/components/map/MapView", () => ({
  MapView: ({
    label,
    markers,
    onSelect,
  }: {
    label: string;
    markers: { id: string; title: string }[];
    onSelect?: (id: string) => void;
  }) => (
    <div role="region" aria-label={label}>
      {markers.map((m) => (
        <button key={m.id} type="button" onClick={() => onSelect?.(m.id)}>
          Marker {m.title}
        </button>
      ))}
    </div>
  ),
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
  travel_preferences: {
    travel_pace: "balanced",
    climate_preference: "cold",
    crowd_tolerance: "medium",
    comfort_preference: "standard",
  },
  place_tags: ["local_cuisine", "history", "hiking"],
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
  dailyCost: number,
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
  affordability: { indicative_daily_cost_eur: dailyCost },
});

const DESTINATIONS = [
  destination("d1", "Lisbon", "Portugal", "city_break_cultural", 140),
  destination("d2", "Chamonix", "France", "mountain_ski", 240),
  destination("d3", "Split", "Croatia", "beach_seaside", 120),
  destination("d4", "Kraków", "Poland", "city_break_cultural", 95),
  destination("d5", "Bansko", "Bulgaria", "mountain_ski", 70),
];

const makeWeatherPreview = (
  id: string,
  slug: string,
  overrides: Partial<WeatherTripPreviewItem> = {},
): WeatherTripPreviewItem => ({
  destination_id: id,
  slug,
  coverage: "forecast",
  fetched_at: "2027-03-10T10:00:00Z",
  is_stale: false,
  provider_error: false,
  temp_min_c: 2,
  temp_max_c: 6,
  avg_temp_c: 4,
  precip_prob_max_pct: 20,
  rainy_days_count: 0,
  typical_rainy_days_per_month: null,
  dominant_condition: "partly_cloudy",
  dominant_label: "Partly cloudy",
  weather_score: 0.85,
  suits_preference: true,
  summary_text: "Forecast: 2–6°C, crisp and dry",
  highlights: ["Pack a warm coat for evening walks"],
  marine: null,
  snow: null,
  ...overrides,
});

const DEFAULT_PREVIEWS: Record<string, WeatherTripPreviewItem> = {
  d1: makeWeatherPreview("d1", "lisbon", {
    temp_min_c: 13,
    temp_max_c: 19,
    avg_temp_c: 16,
    dominant_condition: "clear",
    dominant_label: "Sunny",
    weather_score: 0.35,
    suits_preference: false,
    summary_text: "Forecast: 13–19°C, sunny afternoons",
    highlights: ["Light layers are enough during the day"],
  }),
  d2: makeWeatherPreview("d2", "chamonix", {
    temp_min_c: -2,
    temp_max_c: 3,
    avg_temp_c: 1,
    dominant_condition: "snow",
    dominant_label: "Light snow",
    weather_score: 0.92,
    suits_preference: true,
    summary_text: "Forecast: -2–3°C, fresh mountain snow",
    highlights: ["Great powder conditions on upper runs"],
    snow: { snowfall_sum_cm: 12, snow_depth_cm: 85 },
  }),
  d3: makeWeatherPreview("d3", "split", {
    coverage: "historical",
    fetched_at: null,
    temp_min_c: null,
    temp_max_c: null,
    avg_temp_c: 12,
    precip_prob_max_pct: null,
    rainy_days_count: null,
    typical_rainy_days_per_month: 8,
    dominant_condition: "historical_average",
    dominant_label: "Seasonal average",
    weather_score: 0.55,
    suits_preference: false,
    summary_text: "Usual weather: ~12°C, about 8 rainy days in March",
    highlights: [],
    marine: { sea_surface_temp_c: 15, wave_height_max_m: 0.6, swell_wave_height_max_m: 0.4 },
  }),
  d4: makeWeatherPreview("d4", "kraków", {
    temp_min_c: 1,
    temp_max_c: 7,
    avg_temp_c: 4,
    dominant_condition: "partly_cloudy",
    dominant_label: "Crisp and clear",
    weather_score: 0.9,
    suits_preference: true,
    summary_text: "Forecast: 1–7°C, crisp spring days",
    highlights: ["Pack a warm coat for evening walks"],
  }),
  d5: makeWeatherPreview("d5", "bansko", {
    temp_min_c: -1,
    temp_max_c: 4,
    avg_temp_c: 2,
    dominant_condition: "snow",
    dominant_label: "Snow showers",
    weather_score: 0.95,
    suits_preference: true,
    summary_text: "Forecast: -1–4°C, steady snow cover",
    highlights: ["Good visibility on main slopes"],
    snow: { snowfall_sum_cm: 18, snow_depth_cm: 65 },
  }),
};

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
  mocks.fetchTripWeatherPreview.mockReset();
  resetWeatherPreviewCache();
  session = { status: "signed-in", user: { id: "user-1" } };
  mocks.getAccessToken.mockResolvedValue("token");
  mocks.fetchUserProfile.mockResolvedValue(READY_PROFILE);
  mocks.fetchDestinations.mockResolvedValue(DESTINATIONS);
  mocks.fetchTripWeatherPreview.mockImplementation(async (_token, payload) => ({
    start_date: payload.start_date,
    end_date: payload.end_date,
    items: (payload.destination_ids ?? []).map(
      (id) => DEFAULT_PREVIEWS[id] ?? makeWeatherPreview(id, id),
    ),
  }));
  mocks.createTrip.mockResolvedValue({ id: "trip-1" });
  mocks.readPlanDraft.mockReturnValue(null);
  mocks.fetchDestinationRecommendations.mockRejectedValue(new Error("use local fallback"));
  mocks.fetchDestinationPicks.mockResolvedValue({
    completed: false,
    top: [],
    liked: [],
    least: [],
  });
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
  it("plans a trip to a city the traveler already knows and creates it", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} />);

    await screen.findByRole("heading", { name: "Do you already know where you want to go?" });
    expect(continueButton()).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: /I know where I want to go/ }));
    await user.click(continueButton());

    expect(screen.getByRole("heading", { name: "Which city are you visiting?" })).toHaveFocus();
    await user.type(screen.getByRole("searchbox", { name: "Search cities" }), "krakow");
    await user.click(screen.getByRole("radio", { name: /Kraków/ }));
    await user.click(continueButton());

    await chooseTravelersAndBudget(user);
    expect(screen.getByRole("heading", { name: "When are you going to Kraków?" })).toBeVisible();
    await chooseDates(user);
    expect(await screen.findByText("Forecast: 1–7°C, crisp spring days")).toBeInTheDocument();
    expect(screen.getByText("Live forecast")).toBeInTheDocument();
    await user.click(continueButton());

    expect(screen.getByText("Kraków, Poland")).toBeInTheDocument();
    expect(screen.getByText("4 travelers: family, 1 child")).toBeInTheDocument();
    expect(screen.getByText(/About €960–1,800 in total for the whole trip/)).toBeInTheDocument();
    expect(
      screen.getByText(/A typical day in Kraków costs about €95 for one person, which fits/),
    ).toBeInTheDocument();
    expect(await screen.findByText("Forecast: 1–7°C, crisp spring days")).toBeInTheDocument();
    expect(screen.getByText("Expected weather")).toBeInTheDocument();
    expect(screen.getByText("Forecast by Open-Meteo (CC BY 4.0)")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create itinerary" }));
    expect(mocks.createTrip).toHaveBeenCalledWith("token", {
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      total_budget_eur: 1380,
      traveler_count: 4,
      travel_group: "family",
      children_count: 1,
      destination_id: "d4",
      preference_overrides: { comfort_preference: "standard" },
    });
    expect(mocks.rememberTripPlan).toHaveBeenCalledWith("trip-1", {
      startingPoint: "known",
      tripType: null,
      destination: { id: "d4", slug: "kraków", city: "Kraków", country: "Poland" },
      travelers: FAMILY_OF_FOUR,
      budget: COMFORTABLE_3_DAYS,
      startDate: "2027-03-12",
      endDate: "2027-03-14",
    });
    expect(mocks.clearPlanDraft).toHaveBeenCalled();
    expect(router.push).toHaveBeenCalledWith("/trips/trip-1");
  });

  it("shows why the trip could not be created", async () => {
    const user = userEvent.setup();
    mocks.createTrip.mockRejectedValue(
      new MockApiError("Trip duration must be between 1 and 7 days.", 422),
    );
    mocks.readPlanDraft.mockReturnValue({
      userId: "user-1",
      stepIndex: 5,
      startingPoint: "known",
      destinationId: "d1",
      tripType: null,
      travelers: { count: 1, group: null, withChildren: null, children: 0 },
      budget: "premium",
      range: { start: "2027-03-12", end: "2027-03-24" },
    });
    render(<PlanTripWizard today={TODAY} />);

    // The draft brings the traveler back to the review, with every answer kept.
    await screen.findByRole("heading", { name: "Check your trip" });
    expect(screen.getByText("Lisbon, Portugal")).toBeInTheDocument();
    expect(screen.getByText("13 days, 12 nights")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create itinerary" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Trip duration must be between 1 and 7 days.",
    );
    expect(router.push).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Create itinerary" })).toBeEnabled();
  });

  it("saves the answers as the traveler goes", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} />);

    await user.click(await screen.findByRole("radio", { name: /Help me choose/ }));
    expect(mocks.writePlanDraft).toHaveBeenLastCalledWith(
      expect.objectContaining({ userId: "user-1", startingPoint: "suggest", stepIndex: 0 }),
    );
  });

  it("helps choose a city by feeling, by profile, at random or on the map", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} />);

    await user.click(await screen.findByRole("radio", { name: /I know where I want to go/ }));
    await user.click(continueButton());

    // The cities closest to a culture-and-food profile carry the label.
    expect(screen.getByRole("radio", { name: /Lisbon/ })).toHaveTextContent(
      "Matches your traveler profile",
    );

    await user.click(screen.getByRole("button", { name: "Sun and sea" }));
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual([
      expect.stringContaining("Split"),
    ]);

    await user.click(screen.getByRole("button", { name: "All cities" }));
    await user.click(screen.getByRole("button", { name: "Show on map" }));
    const map = screen.getByRole("region", { name: "Map of the cities in the list" });
    await user.click(within(map).getByRole("button", { name: "Marker Bansko" }));
    expect(screen.getByRole("radio", { name: /Bansko/ })).toHaveAttribute("aria-checked", "true");

    await user.click(screen.getByRole("button", { name: "Snow and skiing" }));
    await user.click(screen.getByRole("button", { name: "Surprise me" }));
    expect(screen.getByRole("radio", { name: /Chamonix/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText("Surprise pick: Chamonix, France.")).toBeInTheDocument();
  });

  it("never matches or surprises with a city the traveler picked as a least favorite", async () => {
    const user = userEvent.setup();
    // Lisbon fits the questionnaire best, but the traveler placed it among their least favorites.
    mocks.fetchDestinationPicks.mockResolvedValue({
      completed: true,
      top: ["d4"],
      liked: [],
      least: ["d1", "d2"],
    });
    render(<PlanTripWizard today={TODAY} />);

    await user.click(await screen.findByRole("radio", { name: /I know where I want to go/ }));
    await user.click(continueButton());

    expect(mocks.fetchDestinationPicks).toHaveBeenCalledWith("token");
    expect(screen.getByRole("radio", { name: /Lisbon/ })).not.toHaveTextContent(
      "Matches your traveler profile",
    );
    expect(screen.getByRole("radio", { name: /Kraków/ })).toHaveTextContent(
      "Matches your traveler profile",
    );

    await user.click(screen.getByRole("button", { name: "Best for you" }));
    const best = screen.getAllByRole("radio").map((r) => r.textContent);
    expect(best[0]).toContain("Kraków");
    expect(best.join(" ")).not.toContain("Lisbon");

    // Of the two snowy cities, Chamonix is a least favorite, so the surprise is Bansko.
    await user.click(screen.getByRole("button", { name: "Snow and skiing" }));
    await user.click(screen.getByRole("button", { name: "Surprise me" }));
    expect(screen.getByText("Surprise pick: Bansko, Bulgaria.")).toBeInTheDocument();
  });

  it("suggests cities for a kind of trip, ranked with their reasons", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} initialStart="suggest" />);

    // From the homepage's discovery path, the planner opens on the trip type.
    expect(
      await screen.findByRole("heading", { name: "What kind of trip do you want?" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /City break/ })).toHaveTextContent("2 cities");
    await user.click(screen.getByRole("radio", { name: /Mountain/ }));
    await user.click(continueButton());

    await chooseTravelersAndBudget(user);
    await chooseDates(user);
    await user.click(continueButton());

    expect(screen.getByRole("heading", { name: "Mountain cities that fit you" })).toHaveFocus();
    expect(continueButton()).toBeDisabled();
    const options = await waitFor(() => {
      const radios = screen.getAllByRole("radio");
      expect(radios[0]).toHaveTextContent("Forecast: -1–4°C, steady snow cover");
      return radios;
    });
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(1);
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledWith(
      "token",
      expect.objectContaining({
        destination_ids: ["d2", "d5"],
        climate_preference: "cold",
        travel_group: "family",
        children_count: 1,
        winter_sports_interest: 0,
      }),
      expect.any(AbortSignal),
    );
    expect(
      screen.getByText(
        "Ranked by your travel profile, your budget and the expected weather on your dates. Choose one to plan.",
      ),
    ).toBeInTheDocument();
    // Bansko fits the budget and the weather; Chamonix costs more than the budget allows.
    expect(options[0]).toHaveTextContent("Bansko");
    expect(options[0]).toHaveTextContent("#1");
    expect(options[0]).toHaveTextContent("/100 fit");
    expect(options[0]).toHaveTextContent("Best fit");
    expect(options[0]).toHaveTextContent("Fits your budget");
    expect(options[0]).toHaveTextContent("Weather you like");
    expect(options[0]).toHaveTextContent("~65 cm base");
    expect(options[0]).toHaveTextContent("+18 cm fresh snow");
    expect(options[0]).toHaveTextContent("Affordability: about €70/day per person");
    expect(options[1]).toHaveTextContent("Chamonix");
    expect(options[1]).toHaveTextContent("Above your budget");

    await user.click(options[0]);
    await user.click(continueButton());
    expect(screen.getByText("Mountain")).toBeInTheDocument();
    expect(screen.getByText("Bansko, Bulgaria")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Explore places in Bansko" })).toHaveAttribute(
      "href",
      "/destinations/bansko",
    );

    await user.click(screen.getByRole("button", { name: "Create itinerary" }));
    expect(mocks.createTrip).toHaveBeenCalledWith(
      "token",
      expect.objectContaining({ destination_id: "d5", traveler_count: 4 }),
    );
    expect(mocks.rememberTripPlan).toHaveBeenCalledWith(
      "trip-1",
      expect.objectContaining({ startingPoint: "suggest", tripType: "mountain_ski" }),
    );
  });

  it("opens on the travelers when arriving from a city, and keeps trips to a week", async () => {
    const user = userEvent.setup();
    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);

    expect(await screen.findByRole("heading", { name: "Who is travelling?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "One traveler fewer" }));
    expect(screen.queryByRole("radiogroup", { name: "Who is going?" })).not.toBeInTheDocument();
    await user.click(continueButton());

    // A typical day in Split (€120) is in the comfortable range; the profile prefers it too.
    expect(screen.getByRole("radio", { name: /Comfortable/ })).toHaveTextContent(
      "Typical for Split",
    );
    expect(screen.getByRole("radio", { name: /Comfortable/ })).toHaveTextContent(
      "Matches your profile",
    );
    expect(screen.getByRole("radio", { name: /Comfortable/ })).toHaveAttribute(
      "aria-checked",
      "false",
    );
    await user.click(screen.getByRole("radio", { name: /Premium/ }));
    await user.click(continueButton());

    expect(screen.getByText(/Trips can last up to 7 days/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Friday 12 March 2027/ }));
    // Twelve days is too long: the trip starts again on the day clicked.
    await user.click(screen.getByRole("button", { name: /^Tuesday 23 March 2027/ }));
    expect(screen.getByText(/so your trip now starts on this day/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Monday 29 March 2027/ }));
    expect(screen.getByRole("list", { name: "Your trip, day by day" }).children).toHaveLength(7);
    await user.click(continueButton());

    expect(screen.getByText("Just you")).toBeInTheDocument();
    expect(screen.getByText("7 days, 6 nights")).toBeInTheDocument();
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

  it("shows top 5 suggestions with Show more expansion and wires a selection to an existing draft", async () => {
    const user = userEvent.setup();
    const extraCities = [
      destination("d6", "Zermatt", "Switzerland", "mountain_ski", 280),
      destination("d7", "Cortina", "Italy", "mountain_ski", 210),
      destination("d8", "Zakopane", "Poland", "mountain_ski", 75),
      destination("d9", "Innsbruck", "Austria", "mountain_ski", 145),
    ];
    mocks.fetchDestinations.mockResolvedValue([...DESTINATIONS, ...extraCities]);
    const existingDraft: TripDraft = {
      id: "draft-99",
      status: "draft",
      destination_id: null,
      destination: null,
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      trip_days: 3,
      total_budget_eur: "1380.00",
      traveler_count: 4,
      travel_group: "family",
      children_count: 1,
      budget_per_person_eur: "345.00",
    };
    mocks.fetchTrip.mockResolvedValue(existingDraft);
    mocks.assignTripDestination.mockResolvedValue({
      ...existingDraft,
      destination_id: "d5",
      destination: {
        id: "d5",
        slug: "bansko",
        city: "Bansko",
        country: "Bulgaria",
        latitude: 0,
        longitude: 0,
      },
    });

    render(<PlanTripWizard today={TODAY} initialTripId="draft-99" />);

    expect(
      await screen.findByRole("heading", { name: "What kind of trip do you want?" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /Mountain/ }));
    await user.click(continueButton());
    // Travelers, budget, and dates are prefilled from the draft: continue through to suggestions.
    await user.click(continueButton());
    await user.click(continueButton());
    await user.click(continueButton());

    await screen.findByRole("heading", { name: "Mountain cities that fit you" });
    expect(screen.getAllByRole("radio")).toHaveLength(5);
    await user.click(screen.getByRole("button", { name: "Show 1 more city" }));
    expect(screen.getAllByRole("radio")).toHaveLength(6);

    await user.click(screen.getByRole("radio", { name: /Bansko/ }));
    await user.click(continueButton());
    await user.click(screen.getByRole("button", { name: "Create itinerary" }));

    expect(mocks.assignTripDestination).toHaveBeenCalledWith("token", "draft-99", "d5");
    expect(mocks.createTrip).not.toHaveBeenCalled();
    expect(router.push).toHaveBeenCalledWith("/trips/draft-99");
  });

  it("renders partial_forecast with stale cache timestamp and marine chips", async () => {
    const user = userEvent.setup();
    mocks.fetchTripWeatherPreview.mockResolvedValueOnce({
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      items: [
        makeWeatherPreview("d3", "split", {
          coverage: "partial_forecast",
          is_stale: true,
          fetched_at: "2027-03-10T09:15:00Z",
          temp_min_c: 11,
          temp_max_c: 17,
          dominant_condition: "partly_cloudy",
          dominant_label: "Partly cloudy",
          summary_text: "Forecast for first days; usual ~14°C later",
          marine: {
            sea_surface_temp_c: 16,
            wave_height_max_m: 0.7,
            swell_wave_height_max_m: 0.4,
          },
        }),
      ],
    });

    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);
    await screen.findByRole("heading", { name: "Who is travelling?" });
    await user.click(screen.getByRole("button", { name: "One traveler fewer" }));
    await user.click(continueButton());
    await user.click(screen.getByRole("radio", { name: /Comfortable/ }));
    await user.click(continueButton());
    await chooseDates(user);

    expect(await screen.findByText("Forecast & usual weather")).toBeInTheDocument();
    expect(screen.getByText("Partial forecast")).toBeInTheDocument();
    expect(screen.getByText("Sea ~16°C")).toBeInTheDocument();
    expect(screen.getByText("Waves up to 0.7 m")).toBeInTheDocument();
    expect(screen.getByText(/Using cached forecast from/)).toBeInTheDocument();
    expect(screen.getByText("Forecast by Open-Meteo (CC BY 4.0)")).toBeInTheDocument();
  });

  it("renders historical coverage as seasonal average without live forecast labels", async () => {
    const user = userEvent.setup();
    mocks.fetchTripWeatherPreview.mockResolvedValueOnce({
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      items: [
        makeWeatherPreview("d3", "split", {
          coverage: "historical",
          fetched_at: null,
          temp_min_c: null,
          temp_max_c: null,
          avg_temp_c: 18,
          precip_prob_max_pct: null,
          rainy_days_count: null,
          typical_rainy_days_per_month: 5,
          dominant_condition: "historical_average",
          dominant_label: "Seasonal average",
          summary_text: "Usual weather: ~18°C, about 5 rainy days in March",
          highlights: [],
        }),
      ],
    });

    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);
    await screen.findByRole("heading", { name: "Who is travelling?" });
    await user.click(screen.getByRole("button", { name: "One traveler fewer" }));
    await user.click(continueButton());
    await user.click(screen.getByRole("radio", { name: /Comfortable/ }));
    await user.click(continueButton());
    await chooseDates(user);

    expect(
      await screen.findByText("Usual weather: ~18°C, about 5 rainy days in March"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Seasonal average").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Usual weather")).toBeInTheDocument();
    expect(screen.queryByText("Live forecast")).not.toBeInTheDocument();
    expect(screen.queryByText("Forecast by Open-Meteo (CC BY 4.0)")).not.toBeInTheDocument();
  });

  it("keeps trip creation enabled on Review when weather coverage is unavailable", async () => {
    const user = userEvent.setup();
    mocks.fetchTripWeatherPreview.mockResolvedValueOnce({
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      items: [
        makeWeatherPreview("d3", "split", {
          coverage: "unavailable",
          provider_error: true,
          fetched_at: null,
          temp_min_c: null,
          temp_max_c: null,
          avg_temp_c: null,
          dominant_condition: "unavailable",
          dominant_label: "Forecast unavailable",
          summary_text: "Weather details could not be loaded right now.",
          highlights: [],
        }),
      ],
    });

    render(<PlanTripWizard today={TODAY} initialDestinationSlug="split" />);
    await screen.findByRole("heading", { name: "Who is travelling?" });
    await user.click(screen.getByRole("button", { name: "One traveler fewer" }));
    await user.click(continueButton());
    await user.click(screen.getByRole("radio", { name: /Comfortable/ }));
    await user.click(continueButton());
    await chooseDates(user);
    await user.click(continueButton());

    expect(
      await screen.findByText("Weather details could not be loaded right now."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create itinerary" })).toBeEnabled();
  });

  it("loads weather preview on Review when resuming a trip draft with a pre-selected destination", async () => {
    const existingDraft: TripDraft = {
      id: "draft-known",
      status: "draft",
      destination_id: "d4",
      destination: {
        id: "d4",
        slug: "kraków",
        city: "Kraków",
        country: "Poland",
        latitude: 0,
        longitude: 0,
      },
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      trip_days: 3,
      total_budget_eur: "1380.00",
      traveler_count: 4,
      travel_group: "family",
      children_count: 1,
      budget_per_person_eur: "345.00",
    };
    mocks.fetchTrip.mockResolvedValue(existingDraft);

    render(<PlanTripWizard today={TODAY} initialTripId="draft-known" />);

    expect(await screen.findByRole("heading", { name: "Check your trip" })).toBeInTheDocument();
    expect(await screen.findByText("Forecast: 1–7°C, crisp spring days")).toBeInTheDocument();
    expect(screen.getByText("Expected weather")).toBeInTheDocument();
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledWith(
      "token",
      expect.objectContaining({
        start_date: "2027-03-12",
        end_date: "2027-03-14",
        destination_ids: ["d4"],
        travel_group: "family",
        children_count: 1,
      }),
      expect.any(AbortSignal),
    );
  });

  it("displays ML-ranked cards, reasons, affordability, and model version from the recommendations API", async () => {
    const user = userEvent.setup();
    mocks.fetchDestinationRecommendations.mockResolvedValue({
      model_version: "destination_ranker_ridge_v1",
      is_fallback: false,
      ranked_at: "2027-03-01T10:00:00Z",
      seasonal_source: "historical_monthly_climate",
      trip_days: 3,
      budget_eur: 1380,
      traveler_count: 4,
      total: 2,
      items: [
        {
          destination_id: "d2",
          slug: "chamonix",
          city: "Chamonix",
          country: "France",
          primary_category: "mountain_ski",
          compatibility_score: 92.4,
          estimated_cost_eur: 1620,
          indicative_daily_cost_eur: 240,
          budget_fit: "above",
          climate: { months: [3], avg_temp_c: 1.0, rainy_days: 10.0 },
          recommendation_reasons: [
            "Strong match for winter sports and outdoor adventure",
            "Matches your cold climate preference (~1°C)",
            "Indicative costs exceed your stated budget",
          ],
          model_version: "destination_ranker_ridge_v1",
        },
        {
          destination_id: "d5",
          slug: "bansko",
          city: "Bansko",
          country: "Bulgaria",
          primary_category: "mountain_ski",
          compatibility_score: 84.1,
          estimated_cost_eur: 740,
          indicative_daily_cost_eur: 70,
          budget_fit: "within",
          climate: { months: [3], avg_temp_c: 2.0, rainy_days: 8.0 },
          recommendation_reasons: [
            "Strong match for winter sports and nature & scenery",
            "Within your indicative trip budget",
          ],
          model_version: "destination_ranker_ridge_v1",
        },
      ],
    });

    render(<PlanTripWizard today={TODAY} initialStart="suggest" />);

    await screen.findByRole("heading", { name: "What kind of trip do you want?" });
    await user.click(screen.getByRole("radio", { name: /Mountain/ }));
    await user.click(continueButton());
    await chooseTravelersAndBudget(user);
    await chooseDates(user);
    await user.click(continueButton());

    await waitFor(() => {
      expect(mocks.fetchDestinationRecommendations).toHaveBeenCalledWith(
        "token",
        expect.objectContaining({
          start_date: "2027-03-12",
          end_date: "2027-03-14",
          traveler_count: 4,
          category: "mountain_ski",
        }),
      );
    });

    const options = await waitFor(() => {
      const radios = screen.getAllByRole("radio");
      expect(radios[0]).toHaveTextContent("92/100 fit");
      return radios;
    });

    // Server ML ranking puts Chamonix #1 with its model score, reasons, and comfort-tier cost.
    expect(options[0]).toHaveTextContent("Chamonix");
    expect(options[0]).toHaveTextContent("Strong match for winter sports and outdoor adventure");
    expect(options[0]).toHaveTextContent("Above your budget");
    expect(options[0]).toHaveTextContent("~€1,620");
    expect(options[1]).toHaveTextContent("Bansko");
    expect(options[1]).toHaveTextContent("84/100 fit");
    expect(options[1]).toHaveTextContent("Fits your budget");
    expect(options[1]).toHaveTextContent("~€740");
    expect(screen.getByText(/destination_ranker_ridge_v1/)).toBeInTheDocument();
  });

  it("disables Help me choose with an in-card link to complete place tags when fewer than 3 tags are saved", async () => {
    const user = userEvent.setup();
    mocks.fetchUserProfile.mockResolvedValue({ ...READY_PROFILE, place_tags: [] });

    render(<PlanTripWizard today={TODAY} />);

    await screen.findByRole("heading", { name: "Do you already know where you want to go?" });
    expect(screen.queryByRole("radio", { name: /Help me choose/ })).not.toBeInTheDocument();
    expect(screen.getByText("Help me choose")).toBeVisible();
    expect(screen.getByText("Place tags required")).toBeVisible();
    expect(screen.getByText(/Complete your place tags \(at least 3\)/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Complete place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags?next=%2Fplan",
    );

    // The known-destination path remains usable without place tags.
    await user.click(screen.getByRole("radio", { name: /I know where I want to go/ }));
    expect(continueButton()).toBeEnabled();
  });

  it("keeps /plan?start=suggest on the start step with the place-tags prompt when place tags are missing", async () => {
    mocks.fetchUserProfile.mockResolvedValue({ ...READY_PROFILE, place_tags: ["history"] });

    render(<PlanTripWizard today={TODAY} initialStart="suggest" />);

    await screen.findByRole("heading", { name: "Do you already know where you want to go?" });
    expect(screen.getByRole("link", { name: "Complete place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags?next=%2Fplan%3Fstart%3Dsuggest",
    );
  });
});
