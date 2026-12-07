import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProfileApiError } from "@/lib/profile/api";
import type { Destination, DestinationCategory } from "@/types/destination";
import type { DestinationPicks, DestinationPicksPayload } from "@/types/destination-picks";

import { DestinationPicksView } from "./DestinationPicksView";

const router = { replace: vi.fn(), refresh: vi.fn(), push: vi.fn() };
const mockApi = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchDestinations: vi.fn<() => Promise<Destination[]>>(),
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
  getAccessToken: () => mockApi.getAccessToken(),
}));
vi.mock("@/lib/destinations/api", () => ({
  fetchDestinations: () => mockApi.fetchDestinations(),
}));
vi.mock("@/lib/profile/destination-picks", () => ({
  fetchDestinationPicks: () => mockApi.fetchPicks(),
  saveDestinationPicks: (_token: string, picks: DestinationPicksPayload) =>
    mockApi.savePicks(picks),
}));

const CATEGORIES: DestinationCategory[] = [
  "city_break_cultural",
  "beach_seaside",
  "mountain_ski",
  "nature_adventure",
];

// 20 destinations "City 01" to "City 20", ids "d01" to "d20", the types taking turns.
const CATALOG: Destination[] = Array.from({ length: 20 }, (_, index) => {
  const n = String(index + 1).padStart(2, "0");
  return {
    id: `d${n}`,
    slug: `city-${n}`,
    city: `City ${n}`,
    country: `Country ${n}`,
    primary_category: CATEGORIES[index % 4],
    latitude: 0,
    longitude: 0,
    description: `About city ${n}.`,
  };
});

const NO_PICKS: DestinationPicks = { completed: false, top: [], liked: [], least: [] };

const card = (n: number) => screen.getByRole("button", { name: new RegExp(`^City ${pad(n)},`) });
const pad = (n: number) => String(n).padStart(2, "0");
const continueButton = () => screen.getByRole("button", { name: /^(Continue|Finish|Try again)$/ });
const bar = () => screen.getByText(/of 5 picked$/);

const onContinue = vi.fn();
const onExit = vi.fn();
const onSaved = vi.fn();

async function renderView(picks: DestinationPicks = NO_PICKS) {
  mockApi.fetchPicks.mockResolvedValue(picks);
  render(
    <DestinationPicksView
      loginHref="/login?next=/picks"
      questionnaireHref="/onboarding"
      kicker="Preferences saved. One more minute."
      continueLabel="Continue to place tags"
      onContinue={onContinue}
      onExit={onExit}
      onSaved={onSaved}
    />,
  );
  await screen.findByRole("heading", { level: 1, name: /pick your top 5/ });
}

async function pick(user: ReturnType<typeof userEvent.setup>, ...numbers: number[]) {
  for (const n of numbers) await user.click(card(n));
}

beforeEach(() => {
  vi.clearAllMocks();
  // jsdom does not scroll.
  window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  mockApi.getAccessToken.mockResolvedValue("token-1");
  mockApi.fetchDestinations.mockResolvedValue(CATALOG);
  mockApi.savePicks.mockImplementation(async (picks) => ({ completed: true, ...picks }));
});

describe("DestinationPicksView", () => {
  it("shows every destination with its country and description", async () => {
    await renderView();
    expect(screen.getAllByRole("button", { name: /^City \d\d,/ })).toHaveLength(20);
    expect(card(3)).toHaveTextContent("Country 03");
    expect(card(3)).toHaveTextContent("About city 03.");
    expect(screen.getByText("20 destinations")).toBeVisible();
    expect(screen.getByText("Nothing picked yet. Tap a destination below.")).toBeVisible();
  });

  it("numbers top picks in tap order and enables Continue at exactly five", async () => {
    const user = userEvent.setup();
    await renderView();

    await pick(user, 4, 2, 9, 1);
    expect(card(4)).toHaveAttribute("aria-pressed", "true");
    expect(card(4)).toHaveAccessibleName("City 04, Country 04, number 1");
    expect(card(1)).toHaveAccessibleName("City 01, Country 01, number 4");
    expect(bar()).toHaveTextContent("4 of 5 picked");
    expect(screen.getByText("1 more to continue")).toBeVisible();
    expect(continueButton()).toBeDisabled();

    await pick(user, 7);
    expect(continueButton()).toBeEnabled();

    // Tapping a picked card removes it again.
    await pick(user, 2);
    expect(card(2)).toHaveAttribute("aria-pressed", "false");
    expect(continueButton()).toBeDisabled();
  });

  it("refuses a sixth pick with a message", async () => {
    const user = userEvent.setup();
    await renderView();
    await pick(user, 1, 2, 3, 4, 5, 6);

    expect(card(6)).toHaveAttribute("aria-pressed", "false");
    expect(bar()).toHaveTextContent("5 of 5 picked");
    expect(screen.getByText("Remove one of your five to pick a different one.")).toBeVisible();

    // Removing one clears the message and lets a different one in.
    await user.click(screen.getByRole("button", { name: "Remove City 03" }));
    expect(screen.queryByText("Remove one of your five to pick a different one.")).toBeNull();
    await pick(user, 6);
    expect(card(6)).toHaveAttribute("aria-pressed", "true");
  });

  it("reorders the top 5 with the move buttons", async () => {
    const user = userEvent.setup();
    await renderView();
    await pick(user, 1, 2, 3);
    const list = () =>
      within(screen.getByRole("list", { name: "Your top 5" }))
        .getAllByRole("listitem")
        .map((item) => item.textContent);

    await user.click(screen.getByRole("button", { name: "Move City 03 up" }));
    expect(list()).toEqual(["1City 01Country 01", "2City 03Country 03", "3City 02Country 02"]);
    expect(card(3)).toHaveAccessibleName("City 03, Country 03, number 2");

    await user.click(screen.getByRole("button", { name: "Move City 01 down" }));
    expect(list()[0]).toContain("City 03");

    // The ends stay focusable but do nothing.
    const first = screen.getByRole("button", { name: "Move City 03 up" });
    expect(first).toHaveAttribute("aria-disabled", "true");
    await user.click(first);
    expect(list()[0]).toContain("City 03");
  });

  it("locks picks from earlier steps and keeps every step's picks on Back", async () => {
    const user = userEvent.setup();
    await renderView();
    await pick(user, 1, 2, 3, 4, 5);
    await user.click(continueButton());

    expect(
      screen.getByRole("heading", { level: 1, name: "Pick 5 more you would enjoy." }),
    ).toHaveFocus();
    expect(bar()).toHaveTextContent("0 of 5 picked");
    expect(card(2)).toHaveAccessibleName("City 02, Country 02, already in Favourites");
    expect(card(2)).toHaveAttribute("aria-disabled", "true");
    expect(card(2)).toHaveTextContent("Top 2");
    await user.click(card(2));
    expect(bar()).toHaveTextContent("0 of 5 picked");

    await pick(user, 6, 7, 8, 9, 10);
    await user.click(continueButton());
    expect(screen.getByRole("heading", { level: 1, name: "Which 5 appeal to you least?" }));
    expect(card(7)).toHaveAccessibleName("City 07, Country 07, already in Also like");
    expect(card(7)).toHaveTextContent("Liked");
    expect(continueButton()).toHaveTextContent("Finish");

    await pick(user, 11);
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(card(6)).toHaveAttribute("aria-pressed", "true");
    expect(card(11)).toHaveAccessibleName("City 11, Country 11, already in Least appealing");
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(card(1)).toHaveAccessibleName("City 01, Country 01, number 1");
    expect(card(6)).toHaveAccessibleName("City 06, Country 06, already in Also like");

    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(onExit).toHaveBeenCalledTimes(1);
  });

  it("filters the cards by type", async () => {
    const user = userEvent.setup();
    await renderView();
    await user.click(screen.getByRole("button", { name: "Beach and seaside" }));

    expect(screen.getByRole("button", { name: "Beach and seaside" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getAllByRole("button", { name: /^City \d\d,/ })).toHaveLength(5);
    expect(screen.getByText("5 destinations")).toBeVisible();
    expect(card(2)).toBeVisible();
    expect(screen.queryByRole("button", { name: /^City 01,/ })).toBeNull();
  });

  it("sends all 15 picks in one request and shows the summary", async () => {
    const user = userEvent.setup();
    await renderView();
    await pick(user, 5, 4, 3, 2, 1);
    await user.click(continueButton());
    await pick(user, 6, 7, 8, 9, 10);
    await user.click(continueButton());
    await pick(user, 11, 12, 13, 14, 15);
    await user.click(continueButton());

    await screen.findByRole("heading", { name: "That is everything we need. Thank you." });
    expect(mockApi.savePicks).toHaveBeenCalledTimes(1);
    expect(mockApi.savePicks).toHaveBeenCalledWith({
      top: ["d05", "d04", "d03", "d02", "d01"],
      liked: ["d06", "d07", "d08", "d09", "d10"],
      least: ["d11", "d12", "d13", "d14", "d15"],
    });
    expect(onSaved).toHaveBeenCalledTimes(1);

    const top = screen.getByRole("heading", { name: "Your top 5" }).closest("section")!;
    expect(within(top).getAllByRole("listitem")[0]).toHaveTextContent("1City 05");

    await user.click(screen.getByRole("button", { name: "Continue to place tags" }));
    expect(onContinue).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Change my picks" }));
    expect(card(5)).toHaveAccessibleName("City 05, Country 05, number 1");
  });

  it("keeps the picks on screen when saving fails, and saves them on retry", async () => {
    const user = userEvent.setup();
    await renderView({
      completed: true,
      top: ["d01", "d02", "d03", "d04", "d05"],
      liked: ["d06", "d07", "d08", "d09", "d10"],
      least: ["d11", "d12", "d13", "d14", "d15"],
    });
    await user.click(continueButton());
    await user.click(continueButton());

    mockApi.savePicks.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await user.click(continueButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We could not reach Voyage. Check your connection.",
    );
    expect(card(11)).toHaveAttribute("aria-pressed", "true");
    expect(bar()).toHaveTextContent("5 of 5 picked");
    expect(onSaved).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Try again" }));
    await screen.findByRole("heading", { name: "That is everything we need. Thank you." });
    expect(mockApi.savePicks).toHaveBeenCalledTimes(2);
  });

  it("shows the backend's message when the picks are refused", async () => {
    const user = userEvent.setup();
    await renderView({
      completed: true,
      top: ["d01", "d02", "d03", "d04", "d05"],
      liked: ["d06", "d07", "d08", "d09", "d10"],
      least: ["d11", "d12", "d13", "d14", "d15"],
    });
    await user.click(continueButton());
    await user.click(continueButton());
    mockApi.savePicks.mockRejectedValueOnce(
      new ProfileApiError("The picks contain destinations that are not in the catalog.", 422),
    );
    await user.click(continueButton());
    expect(await screen.findByRole("alert")).toHaveTextContent("not in the catalog");
  });

  it("opens with the saved picks, dropping destinations no longer in the catalog", async () => {
    await renderView({ completed: false, top: ["d03", "gone", "d01"], liked: [], least: [] });
    expect(card(3)).toHaveAccessibleName("City 03, Country 03, number 1");
    expect(card(1)).toHaveAccessibleName("City 01, Country 01, number 2");
    expect(bar()).toHaveTextContent("2 of 5 picked");
  });

  it("can be used with the keyboard alone", async () => {
    const user = userEvent.setup();
    await renderView();
    card(1).focus();
    await user.keyboard("{Enter}");
    await user.tab();
    expect(card(2)).toHaveFocus();
    await user.keyboard(" ");
    expect(card(1)).toHaveAttribute("aria-pressed", "true");
    expect(card(2)).toHaveAttribute("aria-pressed", "true");
  });

  it("asks for the questionnaire first when it is not done", async () => {
    mockApi.fetchPicks.mockRejectedValue(new ProfileApiError("Complete the travel quiz.", 409));
    render(
      <DestinationPicksView
        loginHref="/login"
        questionnaireHref="/onboarding?next=%2Fpicks"
        kicker=""
        continueLabel="Continue"
        onContinue={onContinue}
      />,
    );
    expect(await screen.findByRole("link", { name: "Take the travel quiz" })).toHaveAttribute(
      "href",
      "/onboarding?next=%2Fpicks",
    );
  });

  it("sends the traveler to log in when the session has expired", async () => {
    mockApi.fetchPicks.mockRejectedValue(new ProfileApiError("Expired.", 401));
    render(
      <DestinationPicksView
        loginHref="/login?next=/picks"
        questionnaireHref="/onboarding"
        kicker=""
        continueLabel="Continue"
        onContinue={onContinue}
      />,
    );
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=/picks"));
  });

  it("renders a skip button when onSkip is provided and calls it on click", async () => {
    const user = userEvent.setup();
    const onSkip = vi.fn();
    mockApi.fetchPicks.mockResolvedValue(NO_PICKS);
    render(
      <DestinationPicksView
        loginHref="/login"
        questionnaireHref="/onboarding"
        kicker="Kicker"
        continueLabel="Continue"
        onContinue={onContinue}
        onSkip={onSkip}
        skipLabel="Skip to place tags"
      />,
    );

    const skipButton = await screen.findByRole("button", { name: "Skip to place tags" });
    await user.click(skipButton);
    expect(onSkip).toHaveBeenCalledTimes(1);
  });
});
