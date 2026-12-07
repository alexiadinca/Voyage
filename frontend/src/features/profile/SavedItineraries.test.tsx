import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { SavedItinerary } from "@/types/itinerary";

import { SavedItineraries } from "./SavedItineraries";

const trips: SavedItinerary[] = [
  {
    id: "t1",
    status: "saved",
    destination: "Lisbon",
    country: "Portugal",
    start_date: "2099-03-14",
    end_date: "2099-03-18",
    day_count: 5,
    stop_count: 14,
    saved_at: "2026-11-21T18:04:00Z",
    created_at: "2026-11-20T18:04:00Z",
  },
  {
    id: "t2",
    status: "draft",
    destination: "Bansko",
    country: "Bulgaria",
    start_date: "2099-01-10",
    end_date: "2099-01-12",
    day_count: 3,
    stop_count: 0,
    saved_at: null,
    created_at: "2026-12-01T09:00:00Z",
  },
];

vi.mock("@/lib/profile/api", () => ({ getAccessToken: async () => "token" }));
vi.mock("@/lib/itineraries/api", () => ({ fetchSavedItineraries: async () => trips }));

describe("SavedItineraries", () => {
  it("lists every trip, soonest first, each opening its trip page", async () => {
    render(<SavedItineraries />);

    const bansko = await screen.findByRole("link", { name: "Bansko, Bulgaria" });
    const lisbon = screen.getByRole("link", { name: "Lisbon, Portugal" });
    expect(bansko).toHaveAttribute("href", "/trips/t2");
    expect(lisbon).toHaveAttribute("href", "/trips/t1");
    expect(bansko.compareDocumentPosition(lisbon) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    expect(screen.getByText("Days not planned yet")).toBeInTheDocument();
    expect(screen.getByText("5 days, 14 stops")).toBeInTheDocument();
    expect(screen.getByText("3 days")).toBeInTheDocument();
    expect(screen.getByText(/2 trips\. Next: Bansko on 10 January/)).toBeInTheDocument();
  });
});
