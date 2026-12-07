import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Destination } from "@/types/destination";
import type { DestinationPicks, DestinationPicksPayload } from "@/types/destination-picks";

import { DestinationPicksPage } from "./DestinationPicksPage";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
const mockApi = {
  fetchPicks: vi.fn<() => Promise<DestinationPicks>>(),
  savePicks: vi.fn<(picks: DestinationPicksPayload) => Promise<DestinationPicks>>(),
};

vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/session/SessionProvider", () => ({
  useSession: () => ({ status: "signed-in", user: { id: "user-1" }, signOut: vi.fn() }),
}));
vi.mock("@/lib/profile/api", () => ({
  ProfileApiError: class ProfileApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
  getAccessToken: async () => "token-1",
}));
vi.mock("@/lib/destinations/api", () => ({
  fetchDestinations: async () => CATALOG,
}));
vi.mock("@/lib/profile/destination-picks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/profile/destination-picks")>()),
  fetchDestinationPicks: () => mockApi.fetchPicks(),
  saveDestinationPicks: (_token: string, picks: DestinationPicksPayload) =>
    mockApi.savePicks(picks),
}));

const CATALOG: Destination[] = Array.from({ length: 15 }, (_, index) => {
  const n = String(index + 1).padStart(2, "0");
  return {
    id: `d${n}`,
    slug: `city-${n}`,
    city: `City ${n}`,
    country: `Country ${n}`,
    primary_category: "city_break_cultural",
    latitude: 0,
    longitude: 0,
    description: `About city ${n}.`,
  };
});

const SAVED: DestinationPicks = {
  completed: true,
  top: CATALOG.slice(0, 5).map((item) => item.id),
  liked: CATALOG.slice(5, 10).map((item) => item.id),
  least: CATALOG.slice(10, 15).map((item) => item.id),
};

async function finish(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Continue" }));
  await user.click(screen.getByRole("button", { name: "Continue" }));
  await user.click(screen.getByRole("button", { name: "Finish" }));
  await screen.findByRole("heading", { name: "That is everything we need. Thank you." });
}

beforeEach(() => {
  vi.clearAllMocks();
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  mockApi.fetchPicks.mockResolvedValue(SAVED);
  mockApi.savePicks.mockImplementation(async (picks) => ({ completed: true, ...picks }));
});

describe("DestinationPicksPage", () => {
  it("during onboarding allows skipping directly to place tags and continues to place tags on finish", async () => {
    const user = userEvent.setup();
    render(<DestinationPicksPage next="/destinations/paris" editMode={false} />);
    await screen.findByText("Preferences saved. One more minute.");

    expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
    expect(screen.getByRole("button", { name: "Skip to place tags" })).toBeVisible();

    await finish(user);
    await user.click(screen.getByRole("button", { name: "Continue to place tags" }));
    expect(router.push).toHaveBeenCalledWith(
      "/profile/place-tags?onboarding=1&next=%2Fdestinations",
    );
  });

  it("navigates to place tags when Skip to place tags is clicked during onboarding", async () => {
    const user = userEvent.setup();
    render(<DestinationPicksPage next={null} editMode={false} />);
    await screen.findByText("Preferences saved. One more minute.");

    await user.click(screen.getByRole("button", { name: "Skip to place tags" }));
    expect(router.push).toHaveBeenCalledWith(
      "/profile/place-tags?onboarding=1&next=%2Fdestinations",
    );
  });

  it("from the account page opens the saved picks without skip and returns there", async () => {
    const user = userEvent.setup();
    render(<DestinationPicksPage next={null} editMode />);
    await screen.findByText("Your destination picks");

    expect(screen.queryByRole("button", { name: "Skip to place tags" })).toBeNull();
    expect(screen.getByRole("button", { name: /^City 01,/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(router.push).toHaveBeenLastCalledWith("/profile");

    await finish(user);
    await user.click(screen.getByRole("button", { name: "Back to your account" }));
    expect(router.push).toHaveBeenLastCalledWith("/profile");
  });
});
