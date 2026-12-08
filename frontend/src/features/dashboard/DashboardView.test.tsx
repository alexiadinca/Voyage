import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { UserProfile } from "@/types/profile";
import type { TripListItem } from "@/types/trip";

import { DashboardView } from "./DashboardView";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
let session: {
  status: "loading" | "signed-in" | "signed-out";
  user: {
    id: string;
    email: string | null;
    firstName: string | null;
    onboardingCompleted: boolean;
  } | null;
  signOut: () => Promise<void>;
};

const mockApi = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchUserProfile: vi.fn<(token: string) => Promise<UserProfile>>(),
  fetchTrips:
    vi.fn<(token: string, status?: "saved" | "draft" | "all") => Promise<TripListItem[]>>(),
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
  getAccessToken: () => mockApi.getAccessToken(),
  fetchUserProfile: (token: string) => mockApi.fetchUserProfile(token),
}));
vi.mock("@/lib/trips/api", () => ({
  fetchTrips: (token: string, status?: "saved" | "draft" | "all") =>
    mockApi.fetchTrips(token, status),
  downloadTripPdf: vi.fn(),
  tripPdfFilename: () => "voyage-trip.pdf",
}));

const INCOMPLETE_PROFILE: UserProfile = {
  onboarding_completed: false,
  questionnaire_version: null,
  profile_revision: 0,
  completed_at: null,
  interest_scores: null,
  travel_preferences: null,
};

const COMPLETED_PROFILE: UserProfile = {
  onboarding_completed: true,
  questionnaire_version: 1,
  profile_revision: 2,
  completed_at: "2026-12-01T16:00:00Z",
  interest_scores: {
    culture: 0.75,
    nature: 0.5,
    adventure: 0.25,
    relaxation: 0.8333,
    gastronomy: 1.0,
    nightlife: 0.3333,
    beach: 0.9167,
    winter_sports: 0.0833,
  },
  travel_preferences: {
    travel_pace: "balanced",
    climate_preference: "warm",
    crowd_tolerance: "medium",
    comfort_preference: "standard",
  },
  destination_picks_completed: true,
};

beforeEach(() => {
  vi.clearAllMocks();
  session = {
    status: "signed-in",
    user: {
      id: "user-1",
      email: "ana@example.com",
      firstName: "Ana",
      onboardingCompleted: true,
    },
    signOut: vi.fn(),
  };
  mockApi.getAccessToken.mockResolvedValue("token-1");
  mockApi.fetchUserProfile.mockResolvedValue(COMPLETED_PROFILE);
  mockApi.fetchTrips.mockResolvedValue([]);
});

describe("DashboardView", () => {
  it("redirects signed-out visitors to Log in and renders nothing", () => {
    session = { status: "signed-out", user: null, signOut: vi.fn() };
    const { container } = render(<DashboardView />);

    expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fdashboard");
    expect(container).toBeEmptyDOMElement();
  });

  it("redirects signed-in users with incomplete onboarding to /onboarding", async () => {
    mockApi.fetchUserProfile.mockResolvedValue(INCOMPLETE_PROFILE);
    render(<DashboardView />);

    await waitFor(() => {
      expect(router.replace).toHaveBeenCalledWith("/onboarding?next=%2Fdashboard");
    });
  });

  it("allows users with completed onboarding and skipped destination picks into /dashboard", async () => {
    mockApi.fetchUserProfile.mockResolvedValue({
      ...COMPLETED_PROFILE,
      destination_picks_completed: false,
      place_tags: [],
    });
    render(<DashboardView />);

    expect(await screen.findByRole("heading", { name: "Welcome back, Ana" })).toBeInTheDocument();
    expect(router.replace).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "Rate destinations" })).toHaveAttribute(
      "href",
      "/onboarding/destinations?mode=edit",
    );
    expect(screen.getByRole("link", { name: "Add place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags",
    );
  });

  it("renders dashboard hub with city map, top 3 interests, preference actions, and admin link for admins", async () => {
    mockApi.fetchUserProfile.mockResolvedValue({
      ...COMPLETED_PROFILE,
      is_admin: true,
      place_tags: ["history", "hiking"],
    });
    render(<DashboardView />);

    expect(await screen.findByRole("heading", { name: "Welcome back, Ana" })).toBeInTheDocument();
    expect(screen.getByText("Questionnaire v1 · Revision 2")).toBeInTheDocument();
    expect(screen.getByText("Gastronomy · 100%")).toBeInTheDocument();
    expect(screen.getByText("Beach · 92%")).toBeInTheDocument();
    expect(screen.getByText("Relaxation · 83%")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Plan a trip" })).toHaveAttribute("href", "/plan");
    expect(screen.getByRole("link", { name: "Explore city map" })).toHaveAttribute(
      "href",
      "/destinations",
    );
    expect(screen.getByRole("link", { name: "View full profile" })).toHaveAttribute(
      "href",
      "/profile",
    );
    expect(screen.getByRole("link", { name: "See and re-rate destinations" })).toHaveAttribute(
      "href",
      "/onboarding/destinations?mode=edit",
    );
    expect(screen.getByRole("link", { name: "Edit place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags",
    );
    expect(screen.getByRole("link", { name: "Retake questionnaire" })).toHaveAttribute(
      "href",
      "/onboarding?mode=edit&next=%2Fdashboard",
    );
    expect(screen.getByRole("link", { name: "Open admin dashboard" })).toHaveAttribute(
      "href",
      "/admin",
    );
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("hides the admin panel card for non-admin users", async () => {
    render(<DashboardView />);

    expect(await screen.findByRole("heading", { name: "Welcome back, Ana" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Open admin dashboard" })).not.toBeInTheDocument();
  });

  it("redirects to Log in when the access token is missing or rejected with 401", async () => {
    mockApi.getAccessToken.mockResolvedValueOnce(null);
    render(<DashboardView />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fdashboard"));

    vi.clearAllMocks();
    const { ProfileApiError } = await import("@/lib/profile/api");
    mockApi.getAccessToken.mockResolvedValueOnce("expired-token");
    mockApi.fetchUserProfile.mockRejectedValueOnce(new ProfileApiError("Unauthorized", 401));
    render(<DashboardView />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fdashboard"));
  });

  it("shows an error on backend failure and retries cleanly", async () => {
    const { ProfileApiError } = await import("@/lib/profile/api");
    mockApi.fetchUserProfile
      .mockRejectedValueOnce(new ProfileApiError("Service unavailable", 503))
      .mockResolvedValueOnce(COMPLETED_PROFILE);

    render(<DashboardView />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Service unavailable");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("heading", { name: "Welcome back, Ana" })).toBeInTheDocument();
  });

  it("shows an error on saved trips failure and retries cleanly", async () => {
    mockApi.fetchTrips
      .mockRejectedValueOnce(new Error("Could not fetch trips"))
      .mockResolvedValueOnce([
        {
          id: "trip-1",
          status: "saved",
          destination_slug: "lisbon",
          destination: "Lisbon",
          country: "Portugal",
          start_date: "2027-06-10",
          end_date: "2027-06-13",
          day_count: 4,
          stop_count: 9,
          traveler_count: 2,
          travel_group: "couple",
          children_count: 0,
          saved_at: "2026-12-01T10:00:00Z",
          created_at: "2026-12-01T09:00:00Z",
        },
      ]);

    render(<DashboardView />);

    const tripsRegion = await screen.findByRole("region", { name: "Your saved trips" });
    expect(await within(tripsRegion).findByRole("alert")).toHaveTextContent(
      "Could not fetch trips",
    );

    await userEvent.click(within(tripsRegion).getByRole("button", { name: "Try again" }));
    expect(
      await within(tripsRegion).findByRole("link", { name: "Lisbon, Portugal" }),
    ).toHaveAttribute("href", "/trips/trip-1");
  });

  it("renders saved trips empty state with a Start planning action", async () => {
    render(<DashboardView />);

    const tripsRegion = await screen.findByRole("region", { name: "Your saved trips" });
    expect(
      await within(tripsRegion).findByText(
        "You have no saved trips yet. Plan your first itinerary to see it here.",
      ),
    ).toBeInTheDocument();
    expect(within(tripsRegion).getByRole("link", { name: "Start planning" })).toHaveAttribute(
      "href",
      "/plan",
    );
    expect(mockApi.fetchTrips).toHaveBeenCalledWith("token-1", "saved");
  });

  it("renders saved trip history entries ordered upcoming first then past", async () => {
    mockApi.fetchTrips.mockResolvedValueOnce([
      {
        id: "trip-past",
        status: "saved",
        destination_slug: "rome",
        destination: "Rome",
        country: "Italy",
        start_date: "2020-05-01",
        end_date: "2020-05-03",
        day_count: 3,
        stop_count: 6,
        traveler_count: 2,
        travel_group: "couple",
        children_count: 0,
        saved_at: "2020-04-01T10:00:00Z",
        created_at: "2020-04-01T09:00:00Z",
      },
      {
        id: "trip-next",
        status: "saved",
        destination_slug: "paris",
        destination: "Paris",
        country: "France",
        start_date: "2027-04-10",
        end_date: "2027-04-12",
        day_count: 3,
        stop_count: 8,
        traveler_count: 2,
        travel_group: "couple",
        children_count: 0,
        saved_at: "2026-12-01T10:00:00Z",
        created_at: "2026-12-01T09:00:00Z",
      },
    ]);

    render(<DashboardView />);
    const tripsRegion = await screen.findByRole("region", { name: "Your saved trips" });
    const tripLinks = await within(tripsRegion).findAllByRole("link");
    expect(tripLinks[0]).toHaveTextContent("Paris, France");
    expect(tripLinks[0]).toHaveAttribute("href", "/trips/trip-next");
    expect(tripLinks[1]).toHaveTextContent("Rome, Italy");
    expect(tripLinks[1]).toHaveAttribute("href", "/trips/trip-past");
    expect(within(tripsRegion).getByText("Past trip")).toBeInTheDocument();
    expect(
      within(tripsRegion).getByRole("button", { name: "Download PDF for Paris, France" }),
    ).toBeEnabled();
    expect(
      within(tripsRegion).getByRole("button", { name: "Download PDF for Rome, Italy" }),
    ).toBeEnabled();
  });
});
