import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PlaceTags } from "@/types/place-tags";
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
  fetchPlaceTags: vi.fn<(token: string) => Promise<PlaceTags>>(),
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
vi.mock("@/lib/profile/place-tags", () => ({
  PLACE_TAGS_PATH: "/profile/place-tags",
  fetchPlaceTags: (token: string) => mockApi.fetchPlaceTags(token),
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
    climate_preference: "warm",
    crowd_tolerance: "medium",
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
  mockApi.fetchPlaceTags.mockResolvedValue({
    version: 1,
    limits: { max_per_group: 3, max_total: 12, min_total: 3 },
    groups: [
      {
        id: "culture",
        label: "Culture",
        tags: [
          { id: "history", label: "History & heritage", hint: "" },
          { id: "hiking", label: "Hiking trails", hint: "" },
          { id: "seafood", label: "Seafood", hint: "" },
        ],
      },
    ],
    selected: [],
    onboarding_completed: true,
  });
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
    await userEvent.click(screen.getByRole("button", { name: "Modify preferences" }));
    expect(screen.getByRole("link", { name: "Retake questionnaire" })).toHaveAttribute(
      "href",
      "/onboarding?next=%2Fprofile",
    );
    expect(screen.getByRole("button", { name: "Add place tags" })).toBeDisabled();
    expect(screen.getByText("Take the travel quiz first to add place tags.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Rate destinations" })).toBeDisabled();
    expect(screen.getByText("Take the travel quiz first to rate destinations.")).toBeVisible();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("starts Your travel profile collapsed, expands it, and shows place tags in the rightmost card", async () => {
    mockApi.fetchUserProfile.mockResolvedValue({
      ...COMPLETED_PROFILE,
      place_tags: ["history", "hiking", "seafood"],
    });
    render(<ProfileView />);

    expect(await screen.findByText("ana@example.com")).toBeInTheDocument();
    const profileToggle = screen.getByRole("button", { name: "Your travel profile" });
    expect(profileToggle).toHaveAttribute("aria-expanded", "false");

    await userEvent.click(profileToggle);
    expect(profileToggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Profile saved")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(screen.queryByRole("link", { name: "Edit preferences" })).not.toBeInTheDocument();

    const tagsList = screen.getByRole("list", { name: "Place tags" });
    expect(within(tagsList).getByText("History & heritage")).toBeVisible();
    expect(within(tagsList).getByText("Hiking trails")).toBeVisible();
    expect(within(tagsList).getByText("Seafood")).toBeVisible();
  });

  it("renders Modify preferences dropdown with Retake questionnaire, Edit place tags, and Rate destinations", async () => {
    mockApi.fetchUserProfile.mockResolvedValue({
      ...COMPLETED_PROFILE,
      place_tags: ["history", "hiking", "seafood"],
      destination_picks_completed: false,
    });
    render(<ProfileView />);

    const modifyToggle = await screen.findByRole("button", { name: "Modify preferences" });
    expect(modifyToggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(modifyToggle);
    expect(modifyToggle).toHaveAttribute("aria-expanded", "true");

    expect(screen.getByRole("link", { name: "Retake questionnaire" })).toHaveAttribute(
      "href",
      "/onboarding?mode=edit&next=%2Fprofile",
    );
    expect(screen.getByRole("link", { name: "Edit place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags",
    );
    expect(screen.getByText("3 tags saved")).toBeVisible();
    expect(screen.getByRole("link", { name: "Rate destinations" })).toHaveAttribute(
      "href",
      "/onboarding/destinations?mode=edit",
    );
  });

  it("shows See and re-rate destinations and Add place tags according to saved state", async () => {
    mockApi.fetchUserProfile.mockResolvedValue({
      ...COMPLETED_PROFILE,
      place_tags: [],
      destination_picks_completed: true,
    });
    render(<ProfileView />);

    await userEvent.click(await screen.findByRole("button", { name: "Modify preferences" }));
    expect(screen.getByRole("link", { name: "See and re-rate destinations" })).toHaveAttribute(
      "href",
      "/onboarding/destinations?mode=edit",
    );
    expect(screen.getByRole("link", { name: "Add place tags" })).toHaveAttribute(
      "href",
      "/profile/place-tags",
    );
  });

  it("redirects to Log in when the backend returns 401", async () => {
    const { ProfileApiError } = await import("@/lib/profile/api");
    mockApi.fetchUserProfile.mockRejectedValueOnce(new ProfileApiError("Unauthorized", 401));
    render(<ProfileView />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fprofile"));
  });
});
