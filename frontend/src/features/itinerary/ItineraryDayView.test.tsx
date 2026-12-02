import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { GeneratedItinerary, ScheduledItineraryItem } from "@/types/itinerary";

import { ItineraryDayView } from "./ItineraryDayView";

function makeVisit(
  overrides: Partial<ScheduledItineraryItem> & { poi_id: string; name: string },
): ScheduledItineraryItem {
  return {
    category: "museum",
    latitude: 48.86,
    longitude: 2.33,
    scheduled_date: "2026-07-06",
    time_slot: "morning",
    start_time: "09:00:00",
    end_time: "10:30:00",
    duration_minutes: 90,
    position: 1,
    priority_tier: "recommended",
    pinned: false,
    selected_by_user: false,
    opening_hours: "Mo-Su 09:00-18:00",
    opening_hours_status: "known",
    opening_hours_warning: null,
    admission_cost_eur: 15,
    admission_fee_status: "known_amount",
    indoor_outdoor: "indoor",
    website: "https://example.org",
    ...overrides,
  };
}

describe("ItineraryDayView", () => {
  it("renders a short one-day trip with ordered visits and pinned badges", () => {
    const itinerary: GeneratedItinerary = {
      destination_slug: "paris",
      timezone: "Europe/Paris",
      start_date: "2026-07-06",
      end_date: "2026-07-06",
      day_count: 1,
      days: [
        {
          day_index: 1,
          scheduled_date: "2026-07-06",
          items: [
            makeVisit({
              poi_id: "p1",
              name: "Louvre Museum",
              pinned: true,
              selected_by_user: true,
              priority_tier: "pinned",
              position: 1,
            }),
            makeVisit({
              poi_id: "p2",
              name: "Jardin des Tuileries",
              category: "park",
              time_slot: "afternoon",
              start_time: "13:00:00",
              end_time: "14:00:00",
              duration_minutes: 60,
              position: 2,
              admission_cost_eur: 0,
              admission_fee_status: "free",
            }),
          ],
          total_scheduled_minutes: 150,
          free_minutes: 450,
        },
      ],
      infeasible_selections: [],
      warnings: [],
    };

    render(<ItineraryDayView itinerary={itinerary} />);

    expect(screen.getByRole("heading", { name: "Paris (1 day)" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Select itinerary day" })).not.toBeInTheDocument();
    const stops = screen.getAllByRole("listitem");
    expect(stops).toHaveLength(2);
    expect(within(stops[0]).getByText("Pinned")).toBeInTheDocument();
    expect(within(stops[0]).getByText("09:00–10:30")).toBeInTheDocument();
    expect(within(stops[1]).getByText("13:00–14:00")).toBeInTheDocument();
  });

  it("switches days on multi-day trips and shows unconfirmed warnings", async () => {
    const onSelectVisit = vi.fn();
    const itinerary: GeneratedItinerary = {
      destination_slug: "paris",
      timezone: "Europe/Paris",
      start_date: "2026-07-06",
      end_date: "2026-07-07",
      day_count: 2,
      days: [
        {
          day_index: 1,
          scheduled_date: "2026-07-06",
          items: [
            makeVisit({
              poi_id: "p1",
              name: "Orsay Museum",
              opening_hours: null,
              opening_hours_status: "unknown",
              opening_hours_warning: "Opening hours are not confirmed; verify locally.",
            }),
          ],
          total_scheduled_minutes: 90,
          free_minutes: 510,
        },
        {
          day_index: 2,
          scheduled_date: "2026-07-07",
          items: [
            makeVisit({
              poi_id: "p2",
              name: "Bistro Seine",
              category: "restaurant",
              scheduled_date: "2026-07-07",
              time_slot: "evening",
              start_time: "18:00:00",
              end_time: "19:15:00",
            }),
          ],
          total_scheduled_minutes: 75,
          free_minutes: 525,
        },
      ],
      infeasible_selections: [
        {
          poi_id: "p3",
          name: "Sunday Market",
          category: "landmark",
          priority_tier: "pinned",
          pinned: true,
          selected_by_user: true,
          reason_code: "closed_during_trip_dates",
          explanation: "Sunday Market is closed across the selected dates.",
        },
      ],
      warnings: ["1 scheduled visit(s) have unconfirmed opening hours."],
    };

    render(<ItineraryDayView itinerary={itinerary} onSelectVisit={onSelectVisit} />);

    expect(screen.getByText("Orsay Museum")).toBeInTheDocument();
    expect(screen.getByText(/Opening hours unconfirmed/)).toBeInTheDocument();
    expect(screen.queryByText("Bistro Seine")).not.toBeInTheDocument();
    expect(
      screen.getByText(/Sunday Market is closed across the selected dates/),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Day 2 (1)" }));
    expect(screen.getByText("Bistro Seine")).toBeInTheDocument();
    expect(screen.queryByText("Orsay Museum")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Show on map" }));
    expect(onSelectVisit).toHaveBeenCalledWith(
      expect.objectContaining({ poi_id: "p2", name: "Bistro Seine" }),
    );

    await userEvent.click(screen.getByRole("button", { name: "All days" }));
    expect(screen.getByText("Orsay Museum")).toBeInTheDocument();
    expect(screen.getByText("Bistro Seine")).toBeInTheDocument();
  });

  it("handles sparse trips with free time and no invented visits", async () => {
    const itinerary: GeneratedItinerary = {
      destination_slug: "bled",
      timezone: "Europe/Ljubljana",
      start_date: "2026-07-06",
      end_date: "2026-07-07",
      day_count: 2,
      days: [
        {
          day_index: 1,
          scheduled_date: "2026-07-06",
          items: [makeVisit({ poi_id: "b1", name: "Bled Castle", category: "landmark" })],
          total_scheduled_minutes: 90,
          free_minutes: 510,
        },
        {
          day_index: 2,
          scheduled_date: "2026-07-07",
          items: [],
          total_scheduled_minutes: 0,
          free_minutes: 600,
        },
      ],
      infeasible_selections: [],
      warnings: [],
    };

    render(<ItineraryDayView itinerary={itinerary} />);
    await userEvent.click(screen.getByRole("button", { name: "Day 2 (0)" }));

    expect(
      screen.getByText("No visits scheduled for this day — 600 minutes of free time available."),
    ).toBeInTheDocument();
  });
});
