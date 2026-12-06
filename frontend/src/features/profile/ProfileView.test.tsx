import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { UserProfile } from "@/types/profile";

import { ProfileView } from "./ProfileView";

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
  profile_revision: 1,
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
    preferred_environment: "mixed",
    climate_preference: "warm",
    crowd_tolerance: "medium",
    planning_style: "flexible",
    comfort_preference: "standard",
  },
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
});

describe("ProfileView", () => {
  it("redirects signed-out visitors to Log in and renders nothing", () => {
    session = { status: "signed-out", user: null, signOut: vi.fn() };
    const { container } = render(<ProfileView />);

    expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fprofile");
    expect(container).toBeEmptyDOMElement();
  });

  it("keeps the account accessible when onboarding is incomplete", async () => {
    mockApi.fetchUserProfile.mockResolvedValue(INCOMPLETE_PROFILE);
    render(<ProfileView />);

    expect(await screen.findByText("Locked until you take the travel quiz")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add places tags" })).toBeDisabled();
    expect(screen.getByText("Take the travel quiz first to add place tags.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Rate destinations" })).toBeDisabled();
    expect(screen.getByText("Take the travel quiz first to rate destinations.")).toBeVisible();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("renders signed-in account details and profile summary when completed", async () => {
    render(<ProfileView />);

    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    expect(screen.getByText("Profile saved")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(
      screen
        .getAllByRole("link")
        .find((link) => link.getAttribute("href") === "/onboarding?mode=edit&next=%2Fprofile"),
    ).toBeDefined();
  });

  it("links to the place tag picker and shows how many tags are saved", async () => {
    mockApi.fetchUserProfile.mockResolvedValue({
      ...COMPLETED_PROFILE,
      place_tags: ["history", "hiking", "seafood"],
    });
    render(<ProfileView />);

    expect(await screen.findByRole("link", { name: "Add places tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags",
    );
    expect(screen.getByText("3 tags saved")).toBeVisible();
  });

  it("opens the destination picks for editing when the quiz is completed", async () => {
    render(<ProfileView />);

    expect(await screen.findByRole("link", { name: "Rate destinations" })).toHaveAttribute(
      "href",
      "/onboarding/destinations?mode=edit",
    );
  });

  it("redirects to Log in when the backend returns 401", async () => {
    const { ProfileApiError } = await import("@/lib/profile/api");
    mockApi.fetchUserProfile.mockRejectedValueOnce(new ProfileApiError("Unauthorized", 401));
    render(<ProfileView />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fprofile"));
  });
});
