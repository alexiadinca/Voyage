import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Activity } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PlaceTags, PlaceTagsPayload } from "@/types/place-tags";

import { PlaceTagsPicker } from "./PlaceTagsPicker";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
const mockApi = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchPlaceTags: vi.fn<(token: string) => Promise<PlaceTags>>(),
  savePlaceTags: vi.fn<(token: string, payload: PlaceTagsPayload) => Promise<PlaceTags>>(),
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
  getAccessToken: () => mockApi.getAccessToken(),
}));
vi.mock("@/lib/profile/place-tags", () => ({
  PLACE_TAGS_PATH: "/profile/place-tags",
  placeTagsHref: (next: string) => `/profile/place-tags?next=${encodeURIComponent(next)}`,
  placeTagsOnboardingHref: (next = "/destinations") =>
    `/profile/place-tags?onboarding=1&next=${encodeURIComponent(next)}`,
  fetchPlaceTags: (token: string) => mockApi.fetchPlaceTags(token),
  savePlaceTags: (token: string, payload: PlaceTagsPayload) =>
    mockApi.savePlaceTags(token, payload),
}));

// Four groups of four tags, named so each test can address them: "a1" to "d4".
const TAG_SET: PlaceTags = {
  version: 1,
  limits: { max_per_group: 3, max_total: 8, min_total: 3 },
  groups: ["a", "b", "c", "d"].map((id) => ({
    id,
    label: `Group ${id}`,
    tags: [1, 2, 3, 4].map((n) => ({
      id: `${id}${n}`,
      label: `${id}${n}`,
      hint: `Hint ${id}${n}`,
    })),
  })),
  selected: [],
  onboarding_completed: true,
};

const chip = (name: string) => screen.getByRole("button", { name });
const saveButton = () => screen.getByRole("button", { name: "Save tags" });

async function renderPicker(overrides: Partial<PlaceTags> = {}) {
  mockApi.fetchPlaceTags.mockResolvedValue({ ...TAG_SET, ...overrides });
  render(<PlaceTagsPicker next={null} />);
  await screen.findByRole("heading", { name: "Which places do you enjoy?" });
}

beforeEach(() => {
  vi.clearAllMocks();
  mockApi.getAccessToken.mockResolvedValue("token-1");
  mockApi.savePlaceTags.mockImplementation(async (_token, payload) => ({
    ...TAG_SET,
    selected: payload.tags,
  }));
});

describe("PlaceTagsPicker", () => {
  it("shows the saved selection, both counters and what the tags are for", async () => {
    await renderPicker({ selected: ["a1", "a2", "b1"] });

    expect(chip("a1")).toHaveAttribute("aria-pressed", "true");
    expect(chip("a3")).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("2 of 3")).toBeVisible();
    expect(screen.getByText("3 of 8 selected")).toBeVisible();
    expect(screen.getByText(/personalise the places it suggests/)).toBeVisible();
  });

  it("blocks a fourth tag in one group", async () => {
    await renderPicker({ selected: ["a1", "a2", "a3"] });

    expect(chip("a4")).toBeDisabled();
    expect(chip("a1")).toBeEnabled();
    expect(chip("b1")).toBeEnabled();
  });

  it("blocks a ninth tag until one is removed", async () => {
    const user = userEvent.setup();
    await renderPicker({ selected: ["a1", "a2", "a3", "b1", "b2", "c1", "c2", "d1"] });

    expect(chip("d2")).toBeDisabled();
    await user.click(chip("d1"));
    expect(chip("d2")).toBeEnabled();
  });

  it("requires at least 3 tags to save and blocks 0, 1, or 2 tags", async () => {
    const user = userEvent.setup();
    await renderPicker();

    expect(saveButton()).toBeDisabled();
    expect(screen.getByText(/Pick at least 3 tags to save/)).toBeVisible();
    await user.click(chip("a1"));
    expect(saveButton()).toBeDisabled();
    await user.click(chip("b1"));
    expect(saveButton()).toBeDisabled();
    await user.click(chip("c1"));
    expect(saveButton()).toBeEnabled();
  });

  it("saves the selection with the tag set version", async () => {
    const user = userEvent.setup();
    await renderPicker({ selected: ["a1", "b1", "c1"] });
    await user.click(chip("d1"));
    await user.click(saveButton());

    expect(mockApi.savePlaceTags).toHaveBeenCalledWith("token-1", {
      version: 1,
      tags: ["a1", "b1", "c1", "d1"],
    });
    expect(await screen.findByText("Your place tags are saved.")).toBeVisible();
  });

  it("keeps the selection when saving fails", async () => {
    const user = userEvent.setup();
    mockApi.savePlaceTags.mockRejectedValueOnce(new Error("Server unavailable"));
    await renderPicker({ selected: ["a1", "b1", "c1"] });
    await user.click(saveButton());

    expect(await screen.findByRole("alert")).toHaveTextContent("Server unavailable");
    expect(chip("a1")).toHaveAttribute("aria-pressed", "true");
  });

  it("shows neither old picks nor the saved message when returning to the preserved page", async () => {
    const user = userEvent.setup();
    mockApi.fetchPlaceTags.mockResolvedValue({ ...TAG_SET, selected: ["a1", "b1", "c1"] });
    const page = (mode: "visible" | "hidden") => (
      <Activity mode={mode}>
        <PlaceTagsPicker next={null} />
      </Activity>
    );
    const { rerender } = render(page("visible"));
    await user.click(await screen.findByRole("button", { name: "Save tags" }));
    expect(await screen.findByText("Your place tags are saved.")).toBeVisible();

    let finishReload!: (tagSet: PlaceTags) => void;
    mockApi.fetchPlaceTags.mockReturnValue(new Promise((resolve) => (finishReload = resolve)));
    rerender(page("hidden"));
    rerender(page("visible"));

    expect(screen.getByText("Loading place tags…")).toBeVisible();
    expect(screen.queryByText("Your place tags are saved.")).not.toBeInTheDocument();

    await waitFor(() => expect(mockApi.fetchPlaceTags).toHaveBeenCalledTimes(2));
    finishReload({ ...TAG_SET, selected: ["d1"] });
    expect(await screen.findByRole("button", { name: "d1" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(chip("a1")).toHaveAttribute("aria-pressed", "false");
  });

  it("does not show a save that finished after the traveler left", async () => {
    const user = userEvent.setup();
    let finishSave!: (tagSet: PlaceTags) => void;
    mockApi.savePlaceTags.mockReturnValue(new Promise((resolve) => (finishSave = resolve)));
    mockApi.fetchPlaceTags.mockResolvedValue({ ...TAG_SET, selected: ["a1", "b1", "c1"] });
    const page = (mode: "visible" | "hidden") => (
      <Activity mode={mode}>
        <PlaceTagsPicker next={null} />
      </Activity>
    );
    const { rerender } = render(page("visible"));
    await user.click(await screen.findByRole("button", { name: "Save tags" }));
    await waitFor(() => expect(mockApi.savePlaceTags).toHaveBeenCalled());

    rerender(page("hidden"));
    finishSave({ ...TAG_SET, selected: ["a1", "b1", "c1"] });
    await new Promise((resolve) => setTimeout(resolve, 0));
    rerender(page("visible"));

    expect(await screen.findByRole("button", { name: "Save tags" })).toBeEnabled();
    expect(screen.queryByText("Your place tags are saved.")).not.toBeInTheDocument();
  });

  it("asks for the quiz first when onboarding is incomplete", async () => {
    await renderPicker({ onboarding_completed: false });

    expect(screen.getByRole("link", { name: "Take the travel quiz" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Save tags" })).not.toBeInTheDocument();
  });

  it("sends the traveler to Log in when the session expired", async () => {
    mockApi.getAccessToken.mockResolvedValue(null);
    render(<PlaceTagsPicker next="/dashboard" />);

    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith(
        "/login?next=%2Fprofile%2Fplace-tags%3Fnext%3D%252Fdashboard",
      ),
    );
  });

  it("in onboarding mode offers Skip to city map and navigates to /destinations after saving", async () => {
    const user = userEvent.setup();
    mockApi.fetchPlaceTags.mockResolvedValue({ ...TAG_SET, selected: ["a1", "b1", "c1"] });
    render(<PlaceTagsPicker next="/destinations" onboarding />);

    await screen.findByRole("heading", { name: "Which places do you enjoy?" });
    expect(screen.getByRole("link", { name: "Skip to city map" })).toHaveAttribute(
      "href",
      "/destinations",
    );

    await user.click(saveButton());
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/destinations"));
  });

  it("navigates back to the planner after saving when opened with next=/plan", async () => {
    const user = userEvent.setup();
    mockApi.fetchPlaceTags.mockResolvedValue({ ...TAG_SET, selected: ["a1", "b1", "c1"] });
    render(<PlaceTagsPicker next="/plan" />);

    await screen.findByRole("heading", { name: "Which places do you enjoy?" });
    await user.click(saveButton());
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/plan"));
  });
});
