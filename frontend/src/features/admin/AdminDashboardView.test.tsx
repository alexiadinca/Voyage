import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { UserProfile } from "@/types/profile";

import { AdminDashboardView } from "./AdminDashboardView";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
let session: {
  status: "loading" | "signed-in" | "signed-out";
  user: {
    id: string;
    email: string | null;
    firstName: string | null;
    onboardingCompleted: boolean;
  } | null;
  isAdmin: boolean;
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

beforeEach(() => {
  vi.clearAllMocks();
  session = {
    status: "signed-in",
    user: {
      id: "user-1",
      email: "admin@example.com",
      firstName: "Admin",
      onboardingCompleted: true,
    },
    isAdmin: true,
    signOut: vi.fn(),
  };
  mockApi.getAccessToken.mockResolvedValue("token-1");
});

describe("AdminDashboardView", () => {
  it("redirects normal users away to /dashboard", async () => {
    mockApi.fetchUserProfile.mockResolvedValueOnce({
      onboarding_completed: true,
      is_admin: false,
      questionnaire_version: 1,
      profile_revision: 1,
      completed_at: "2026-12-01T10:00:00Z",
      interest_scores: null,
      travel_preferences: null,
    });

    render(<AdminDashboardView />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/dashboard"));
  });

  it("renders Admin dashboard heading and a single link to /admin/users for admins", async () => {
    mockApi.fetchUserProfile.mockResolvedValueOnce({
      onboarding_completed: true,
      is_admin: true,
      questionnaire_version: 1,
      profile_revision: 1,
      completed_at: "2026-12-01T10:00:00Z",
      interest_scores: null,
      travel_preferences: null,
    });

    render(<AdminDashboardView />);

    expect(await screen.findByRole("heading", { name: "Admin dashboard" })).toBeInTheDocument();
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAccessibleName(/Manage user roles and see answers/i);
    expect(links[0]).toHaveAttribute("href", "/admin/users");
  });
});
