import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  AdminUserDetail,
  AdminUserListResponse,
  UpdateAdminStatusResponse,
} from "@/types/admin";

import { AdminUsersView } from "./AdminUsersView";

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

const mockProfileApi = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
};

const mockAdminApi = {
  fetchAdminUsers: vi.fn<(token: string) => Promise<AdminUserListResponse>>(),
  fetchAdminUserDetail: vi.fn<(token: string, userId: string) => Promise<AdminUserDetail>>(),
  updateUserAdminStatus:
    vi.fn<
      (token: string, userId: string, isAdmin: boolean) => Promise<UpdateAdminStatusResponse>
    >(),
  deleteAdminUser: vi.fn<(token: string, userId: string) => Promise<void>>(),
};

vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({ useSession: () => session }));
vi.mock("@/lib/profile/api", () => ({
  getAccessToken: () => mockProfileApi.getAccessToken(),
}));
vi.mock("@/lib/admin/api", () => ({
  AdminApiError: class AdminApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
  fetchAdminUsers: (token: string) => mockAdminApi.fetchAdminUsers(token),
  fetchAdminUserDetail: (token: string, userId: string) =>
    mockAdminApi.fetchAdminUserDetail(token, userId),
  updateUserAdminStatus: (token: string, userId: string, isAdmin: boolean) =>
    mockAdminApi.updateUserAdminStatus(token, userId, isAdmin),
  deleteAdminUser: (token: string, userId: string) => mockAdminApi.deleteAdminUser(token, userId),
}));

const { AdminApiError } = await import("@/lib/admin/api");

const USERS_LIST: AdminUserListResponse = {
  total: 3,
  users: [
    {
      user_id: "admin-1",
      email: "admin@example.com",
      created_at: "2026-12-01T10:00:00Z",
      email_verified: true,
      onboarding_completed: true,
      is_admin: true,
    },
    {
      user_id: "admin-2",
      email: "co-admin@example.com",
      created_at: "2026-12-01T11:00:00Z",
      email_verified: true,
      onboarding_completed: false,
      is_admin: true,
    },
    {
      user_id: "user-3",
      email: "traveler@example.com",
      created_at: "2026-12-02T09:00:00Z",
      email_verified: false,
      onboarding_completed: false,
      is_admin: false,
    },
  ],
};

const COMPLETED_DETAIL: AdminUserDetail = {
  user_id: "admin-1",
  email: "admin@example.com",
  created_at: "2026-12-01T10:00:00Z",
  email_verified: true,
  is_admin: true,
  onboarding_completed: true,
  questionnaire_version: 1,
  profile_revision: 2,
  completed_at: "2026-12-01T12:00:00Z",
  interest_scores: {
    culture: 0.75,
    nature: 0.5,
    adventure: 0.25,
    relaxation: 0.83,
    gastronomy: 1.0,
    nightlife: 0.33,
    beach: 0.92,
    winter_sports: 0.08,
  },
  travel_preferences: {
    travel_pace: "balanced",
    climate_preference: "warm",
    crowd_tolerance: "medium",
    comfort_preference: "standard",
  },
};

const INCOMPLETE_DETAIL: AdminUserDetail = {
  user_id: "user-3",
  email: "traveler@example.com",
  created_at: "2026-12-02T09:00:00Z",
  email_verified: false,
  is_admin: false,
  onboarding_completed: false,
  questionnaire_version: null,
  profile_revision: 0,
  completed_at: null,
  interest_scores: null,
  travel_preferences: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  session = {
    status: "signed-in",
    user: {
      id: "admin-1",
      email: "admin@example.com",
      firstName: "Admin",
      onboardingCompleted: true,
    },
    isAdmin: true,
    signOut: vi.fn(),
  };
  mockProfileApi.getAccessToken.mockResolvedValue("token-1");
  mockAdminApi.fetchAdminUsers.mockResolvedValue(USERS_LIST);
  mockAdminApi.fetchAdminUserDetail.mockImplementation(async (_token, userId) =>
    userId === "admin-1" ? COMPLETED_DETAIL : INCOMPLETE_DETAIL,
  );
  mockAdminApi.updateUserAdminStatus.mockImplementation(async (_token, userId, isAdmin) => ({
    user_id: userId,
    is_admin: isAdmin,
  }));
  mockAdminApi.deleteAdminUser.mockResolvedValue(undefined);
});

describe("AdminUsersView", () => {
  it("redirects normal users away to /dashboard when backend returns 403", async () => {
    mockAdminApi.fetchAdminUsers.mockRejectedValueOnce(
      new AdminApiError("Admin access is required.", 403),
    );
    render(<AdminUsersView />);

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/dashboard"));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("renders users table, Back link, and disables self-demotion and admin deletion", async () => {
    render(<AdminUsersView />);

    expect(await screen.findByRole("heading", { name: "Users" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/admin");
    expect(screen.queryByRole("link", { name: "See cities" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Admin dashboard" })).not.toBeInTheDocument();

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);

    // Self row (admin-1): Remove admin disabled, Delete disabled.
    expect(within(rows[0]).getByRole("button", { name: "Remove admin" })).toBeDisabled();
    expect(within(rows[0]).getByRole("button", { name: "Delete" })).toBeDisabled();

    // Other admin row (admin-2): Remove admin enabled, Delete disabled.
    expect(within(rows[1]).getByRole("button", { name: "Remove admin" })).toBeEnabled();
    expect(within(rows[1]).getByRole("button", { name: "Delete" })).toBeDisabled();

    // Normal user row (user-3): Make admin enabled, Delete enabled.
    expect(within(rows[2]).getByRole("button", { name: "Make admin" })).toBeEnabled();
    expect(within(rows[2]).getByRole("button", { name: "Delete" })).toBeEnabled();
  });

  it("shows 8 interest scores and 4 travel preferences, or questionnaire not completed", async () => {
    const user = userEvent.setup();
    render(<AdminUsersView />);

    const rows = (await screen.findAllByRole("row")).slice(1);

    await user.click(within(rows[0]).getByRole("button", { name: "View" }));
    expect(await screen.findByText("Interest scores")).toBeInTheDocument();
    expect(screen.getAllByRole("progressbar")).toHaveLength(8);
    expect(screen.getByText("Travel style preferences")).toBeInTheDocument();
    expect(screen.getByText("Balanced")).toBeInTheDocument();
    expect(screen.getByText("Warm and sunny")).toBeInTheDocument();

    await user.click(within(rows[2]).getByRole("button", { name: "View" }));
    expect(await screen.findByText("Questionnaire not completed")).toBeInTheDocument();
  });

  it("grants and removes admin rights for other users", async () => {
    const user = userEvent.setup();
    render(<AdminUsersView />);

    const rows = (await screen.findAllByRole("row")).slice(1);
    await user.click(within(rows[2]).getByRole("button", { name: "Make admin" }));

    await waitFor(() =>
      expect(mockAdminApi.updateUserAdminStatus).toHaveBeenCalledWith("token-1", "user-3", true),
    );
    expect(within(rows[2]).getByRole("button", { name: "Remove admin" })).toBeInTheDocument();

    await user.click(within(rows[1]).getByRole("button", { name: "Remove admin" }));
    await waitFor(() =>
      expect(mockAdminApi.updateUserAdminStatus).toHaveBeenCalledWith("token-1", "admin-2", false),
    );
    expect(within(rows[1]).getByRole("button", { name: "Make admin" })).toBeInTheDocument();
  });

  it("requires explicit confirmation before deleting a non-admin account", async () => {
    const user = userEvent.setup();
    render(<AdminUsersView />);

    const rows = (await screen.findAllByRole("row")).slice(1);
    await user.click(within(rows[2]).getByRole("button", { name: "Delete" }));

    const dialog = screen.getByRole("dialog", { name: "Delete account" });
    expect(dialog).toHaveTextContent(/profile, questionnaire answers, and trips/i);
    expect(dialog).toHaveTextContent(/future city ratings and place labels/i);

    await user.click(within(dialog).getByRole("button", { name: "Confirm delete" }));

    await waitFor(() =>
      expect(mockAdminApi.deleteAdminUser).toHaveBeenCalledWith("token-1", "user-3"),
    );
    await waitFor(() => expect(screen.queryByText("traveler@example.com")).not.toBeInTheDocument());
  });
});
