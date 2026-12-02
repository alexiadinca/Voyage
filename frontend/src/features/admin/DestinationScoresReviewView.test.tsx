import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { UserProfile } from "@/types/profile";

import { DestinationScoresReviewView } from "./DestinationScoresReviewView";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
const session = {
  status: "signed-in" as const,
  user: {
    id: "user-1",
    email: "reviewer@voyage.example",
    firstName: "Reviewer",
    onboardingCompleted: true,
  },
  isAdmin: true,
  signOut: vi.fn(),
};
const mockGetAccessToken = vi.fn<() => Promise<string | null>>();
const mockFetchUserProfile = vi.fn<(token: string) => Promise<UserProfile>>();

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
  getAccessToken: () => mockGetAccessToken(),
  fetchUserProfile: (token: string) => mockFetchUserProfile(token),
}));

const SAMPLE_DEST = {
  id: "dest-1",
  slug: "bucharest",
  city: "Bucharest",
  country: "Romania",
  primary_category: "city_break_cultural",
  latitude: 44.4268,
  longitude: 26.1025,
  timezone: "Europe/Bucharest",
  description: "Historic boulevards and parks.",
  supported_categories: ["museum", "park"],
  active: true,
  interest_scores: {
    culture: 0.8,
    nature: 0.42,
    adventure: 0.34,
    relaxation: 0.56,
    gastronomy: 0.82,
    nightlife: 0.82,
    beach: 0.0,
    winter_sports: 0.0,
  },
  affordability: {
    indicative_daily_cost_eur: 115,
    accommodation_economy_eur: 45,
    accommodation_standard_eur: 75,
    accommodation_premium_eur: 145,
    daily_food_eur: 35,
    daily_local_transport_eur: 5,
    crowding_index: 0.54,
  },
};

const SAMPLE_DETAIL = {
  ...SAMPLE_DEST,
  monthly_climate: Array.from({ length: 12 }, (_, idx) => ({
    month: idx + 1,
    avg_temp_c: 10 + idx,
    avg_precipitation_mm: 40,
    rainy_days: 7,
  })),
};

describe("DestinationScoresReviewView", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
    mockGetAccessToken.mockResolvedValue("fake-jwt-token");
    mockFetchUserProfile.mockResolvedValue({
      onboarding_completed: true,
      is_admin: true,
      questionnaire_version: 1,
      profile_revision: 1,
      completed_at: "2026-12-01T10:00:00Z",
      interest_scores: null,
      travel_preferences: null,
    });
  });

  it("redirects non-admin users away to /dashboard", async () => {
    mockFetchUserProfile.mockResolvedValueOnce({
      onboarding_completed: true,
      is_admin: false,
      questionnaire_version: 1,
      profile_revision: 1,
      completed_at: "2026-12-01T10:00:00Z",
      interest_scores: null,
      travel_preferences: null,
    });
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<DestinationScoresReviewView />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/dashboard"));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("validates edits, saves patches, and shows read-only climate", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/destinations")) {
        return new Response(JSON.stringify({ items: [SAMPLE_DEST], total: 1 }), { status: 200 });
      }
      if (url.includes("/admin/destinations/changes")) {
        return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
      }
      if (url.endsWith("/admin/destinations/bucharest/features") && init?.method === "PATCH") {
        const updated = {
          ...SAMPLE_DETAIL,
          interest_scores: { ...SAMPLE_DEST.interest_scores, culture: 0.72 },
          affordability: {
            ...SAMPLE_DEST.affordability,
            daily_food_eur: 40,
            indicative_daily_cost_eur: 120,
          },
        };
        return new Response(
          JSON.stringify({
            destination: updated,
            changes: [
              {
                id: "chg-1",
                destination_id: "dest-1",
                destination_slug: "bucharest",
                destination_city: "Bucharest",
                field: "culture_score",
                old_value: 0.8,
                new_value: 0.72,
                changed_by: "user-1",
                changed_by_email: "reviewer@voyage.example",
                changed_at: "2026-12-02T20:00:00Z",
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/destinations/bucharest")) {
        return new Response(JSON.stringify(SAMPLE_DETAIL), { status: 200 });
      }
      return new Response(JSON.stringify({ message: "Not found" }), { status: 404 });
    });

    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();

    render(<DestinationScoresReviewView />);

    expect(await screen.findByText("Bucharest")).toBeInTheDocument();
    expect(screen.getByTestId("daily-cost-bucharest")).toHaveTextContent("115 €");

    const cultureInput = screen.getByLabelText("Bucharest Culture");
    await user.clear(cultureInput);
    await user.type(cultureInput, "1.5");

    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Culture must be between 0 and 1.");

    await user.clear(cultureInput);
    await user.type(cultureInput, "0.72");

    const foodInput = screen.getByLabelText("Bucharest Daily food (EUR)");
    await user.clear(foodInput);
    await user.type(foodInput, "40");

    expect(screen.getByTestId("daily-cost-bucharest")).toHaveTextContent("120 €");

    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Saved 1 change\(s\)/)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("Change Log (1)")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Climate" }));
    expect(await screen.findByText("Bucharest — Monthly Climate (Read-Only)")).toBeInTheDocument();
    expect(screen.getByText("Jan")).toBeInTheDocument();
  });
});
