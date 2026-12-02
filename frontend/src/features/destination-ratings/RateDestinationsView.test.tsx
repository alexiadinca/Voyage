import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileApiError } from "@/lib/profile/api";
import type { Destination, DestinationCategory } from "@/types/destination";
import type {
  DestinationRating,
  DestinationRatings,
  DestinationRatingUpdate,
} from "@/types/destination-rating";

import { RateDestinationsView } from "./RateDestinationsView";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
const mockApi = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchDestinations: vi.fn<() => Promise<Destination[]>>(),
  fetchRatings: vi.fn<() => Promise<DestinationRatings>>(),
  saveRating: vi.fn<(id: string, update: DestinationRatingUpdate) => Promise<DestinationRatings>>(),
};
const signedIn = { status: "signed-in", user: { id: "user-1" }, signOut: vi.fn() };
let session: { status: string; user: { id: string } | null };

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
}));
vi.mock("@/lib/destinations/api", () => ({
  fetchDestinations: () => mockApi.fetchDestinations(),
}));
vi.mock("@/lib/profile/destination-ratings", () => ({
  RATE_DESTINATIONS_PATH: "/profile/rate-destinations",
  fetchDestinationRatings: () => mockApi.fetchRatings(),
  saveDestinationRating: (_token: string, id: string, update: DestinationRatingUpdate) =>
    mockApi.saveRating(id, update),
}));

function destination(city: string, category: DestinationCategory): Destination {
  return {
    id: city.toLowerCase(),
    slug: city.toLowerCase(),
    city,
    country: `${city} country`,
    primary_category: category,
    latitude: 0,
    longitude: 0,
    description: `About ${city}.`,
  };
}

const CATALOG = [
  destination("Paris", "city_break_cultural"),
  destination("Nice", "beach_seaside"),
  destination("Zermatt", "mountain_ski"),
  destination("Reykjavik", "nature_adventure"),
];

function rating(id: string, update: Partial<DestinationRating>): DestinationRating {
  return {
    destination_id: id,
    answer: "want_to_go",
    stars: null,
    season: null,
    top_rank: null,
    ...update,
  };
}

/** The stored state of a small in-memory backend. */
let stored: Map<string, DestinationRating>;
const snapshot = (): DestinationRatings => ({
  ratings: [...stored.values()],
  top_destination_ids: [],
});

const card = (city: string) => within(screen.getByRole("article", { name: city }));
const button = (city: string, name: string) => card(city).getByRole("button", { name });
const expectPressed = (city: string, name: string, pressed = true) =>
  expect(button(city, name)).toHaveAttribute("aria-pressed", String(pressed));

async function renderView() {
  render(<RateDestinationsView />);
  await screen.findByRole("heading", { name: "Paris" });
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  session = signedIn;
  stored = new Map();
  mockApi.getAccessToken.mockResolvedValue("token-1");
  mockApi.fetchDestinations.mockResolvedValue(CATALOG);
  mockApi.fetchRatings.mockImplementation(async () => snapshot());
  mockApi.saveRating.mockImplementation(async (id, update) => {
    stored.set(id, rating(id, update));
    return snapshot();
  });
});

describe("RateDestinationsView", () => {
  it("groups the catalog and shows each card with its four choices", async () => {
    await renderView();

    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "City breaks",
      "Beach",
      "Mountain and ski",
      "Nature and adventure",
    ]);
    expect(card("Paris").getByText("Paris country")).toBeVisible();
    expect(card("Paris").getByText("About Paris.")).toBeVisible();
    for (const label of ["I’ve been", "Want to go", "Not for me", "No opinion"]) {
      expectPressed("Paris", label, false);
    }
    expect(screen.getByText("0 of 4 answered")).toBeVisible();
  });

  it("restores saved answers, stars, season and progress", async () => {
    stored.set("paris", rating("paris", { answer: "visited", stars: 4, season: "summer" }));
    stored.set("nice", rating("nice", { answer: "no_opinion" }));
    await renderView();

    expectPressed("Paris", "I’ve been");
    expectPressed("Paris", "4 stars");
    expectPressed("Paris", "Summer");
    expectPressed("Nice", "No opinion");
    expect(screen.getByText("2 of 4 answered")).toBeVisible();
  });

  it("saves a simple answer at once and counts it", async () => {
    const user = await renderView();
    await user.click(button("Nice", "No opinion"));

    expect(mockApi.saveRating).toHaveBeenCalledExactlyOnceWith("nice", {
      answer: "no_opinion",
      stars: null,
      season: null,
    });
    expect(await screen.findByText("1 of 4 answered")).toBeVisible();
    expect(screen.getByText("All changes saved")).toBeVisible();

    // The same choice again changes nothing.
    await user.click(button("Nice", "No opinion"));
    expect(mockApi.saveRating).toHaveBeenCalledOnce();
  });

  it("saves a visit only once stars are chosen, then saves later edits", async () => {
    const user = await renderView();
    await user.click(button("Paris", "I’ve been"));

    expect(card("Paris").getByText(/Pick a star rating to save/)).toBeVisible();
    await user.click(button("Paris", "Winter"));
    expect(mockApi.saveRating).not.toHaveBeenCalled();
    expect(screen.getByText("0 of 4 answered")).toBeVisible();

    await user.click(button("Paris", "3 stars"));
    expect(mockApi.saveRating).toHaveBeenLastCalledWith("paris", {
      answer: "visited",
      stars: 3,
      season: "winter",
    });

    // Choosing the season again clears it.
    await user.click(button("Paris", "Winter"));
    expect(mockApi.saveRating).toHaveBeenLastCalledWith("paris", {
      answer: "visited",
      stars: 3,
      season: null,
    });
    await user.click(button("Paris", "5 stars"));
    expect(mockApi.saveRating).toHaveBeenLastCalledWith("paris", {
      answer: "visited",
      stars: 5,
      season: null,
    });
    expect(await screen.findByText("1 of 4 answered")).toBeVisible();
  });

  it("keeps the saved answer when an unfinished visit is abandoned", async () => {
    stored.set("paris", rating("paris", { answer: "want_to_go" }));
    const user = await renderView();
    await user.click(button("Paris", "I’ve been"));
    await user.click(button("Paris", "Want to go"));

    expectPressed("Paris", "Want to go");
    expect(card("Paris").queryByRole("button", { name: "3 stars" })).not.toBeInTheDocument();
    expect(mockApi.saveRating).not.toHaveBeenCalled();
  });

  it("clears stars and season when leaving a visit", async () => {
    stored.set("paris", rating("paris", { answer: "visited", stars: 4, season: "summer" }));
    const user = await renderView();
    await user.click(button("Paris", "Not for me"));

    expect(mockApi.saveRating).toHaveBeenCalledWith("paris", {
      answer: "not_for_me",
      stars: null,
      season: null,
    });
    await user.click(button("Paris", "I’ve been"));
    expectPressed("Paris", "4 stars", false);
    expectPressed("Paris", "Summer", false);
  });

  it("shows the saved answer again when a save fails, and can retry it", async () => {
    stored.set("paris", rating("paris", { answer: "want_to_go" }));
    mockApi.saveRating.mockRejectedValueOnce(new ProfileApiError("Try later.", 503));
    const user = await renderView();
    await user.click(button("Paris", "Not for me"));

    expect(await card("Paris").findByRole("alert")).toHaveTextContent("Not saved: Try later.");
    await waitFor(() => expectPressed("Paris", "Want to go"));
    expectPressed("Paris", "Not for me", false);
    expect(screen.getByText("1 change not saved")).toBeVisible();

    await user.click(button("Paris", "Try saving Paris again"));
    await waitFor(() => expectPressed("Paris", "Not for me"));
    expect(card("Paris").queryByRole("alert")).not.toBeInTheDocument();
    expect(stored.get("paris")?.answer).toBe("not_for_me");
  });

  it("shows a change that was stored even though its answer was lost", async () => {
    mockApi.saveRating.mockImplementationOnce(async (id, update) => {
      stored.set(id, rating(id, update));
      throw new TypeError("Failed to fetch");
    });
    const user = await renderView();
    await user.click(button("Paris", "Want to go"));

    expect(await card("Paris").findByRole("alert")).toHaveTextContent("Check your connection");
    expect(await screen.findByText("1 of 4 answered")).toBeVisible();
    expectPressed("Paris", "Want to go");
  });

  it("sends rapid edits one at a time and finishes with the last choice", async () => {
    const releases: (() => void)[] = [];
    mockApi.saveRating.mockImplementation(async (id, update) => {
      await new Promise<void>((resolve) => releases.push(resolve));
      stored.set(id, rating(id, update));
      return snapshot();
    });
    const user = await renderView();
    await user.click(button("Paris", "Want to go"));
    await user.click(button("Paris", "Not for me"));
    await user.click(button("Paris", "No opinion"));
    await user.click(button("Nice", "Want to go"));

    // Only the first request is out; the choice in between is never sent.
    expect(mockApi.saveRating).toHaveBeenCalledOnce();
    expectPressed("Paris", "No opinion");
    expect(screen.getByText("Saving…", { selector: "[role=status]" })).toBeVisible();
    for (let i = 0; i < 3; i += 1) {
      await waitFor(() => expect(releases.length).toBe(i + 1));
      await act(async () => releases[i]());
    }

    expect(await screen.findByText("2 of 4 answered")).toBeVisible();
    expect(mockApi.saveRating.mock.calls.map(([id, update]) => [id, update.answer])).toEqual([
      ["paris", "want_to_go"],
      ["paris", "no_opinion"],
      ["nice", "want_to_go"],
    ]);
    expectPressed("Paris", "No opinion");
    expect(screen.getByText("All changes saved")).toBeVisible();
  });

  it("asks for the quiz when onboarding is not complete", async () => {
    mockApi.fetchRatings.mockRejectedValue(new ProfileApiError("Complete the quiz.", 409));
    render(<RateDestinationsView />);

    expect(await screen.findByRole("link", { name: "Take the travel quiz" })).toHaveAttribute(
      "href",
      "/onboarding?next=%2Fprofile%2Frate-destinations",
    );
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
  });

  it("shows a load error and can retry", async () => {
    mockApi.fetchDestinations.mockRejectedValueOnce(new Error("boom"));
    render(<RateDestinationsView />);

    expect(await screen.findByRole("alert")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Paris" })).toBeVisible();
  });

  it("sends travelers without a valid session to Log in", async () => {
    mockApi.saveRating.mockRejectedValue(new ProfileApiError("Unauthorized", 401));
    const user = await renderView();
    await user.click(button("Paris", "Want to go"));

    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fprofile%2Frate-destinations"),
    );
    expectPressed("Paris", "Want to go", false);
  });

  it("redirects signed-out visitors", () => {
    session = { status: "signed-out", user: null };
    render(<RateDestinationsView />);
    expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fprofile%2Frate-destinations");
  });
});
