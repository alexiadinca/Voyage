import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { RecommendedPOI } from "@/types/poi";

import { RecommendedPoiList } from "./RecommendedPoiList";

function makePoi(
  overrides: Partial<RecommendedPOI> & { poi_id: string; name: string },
): RecommendedPOI {
  return {
    category: "museum",
    latitude: 48.8566,
    longitude: 2.3522,
    recommendation_score: 88.5,
    estimated_cost_eur: 20,
    admission_fee_status: "known_amount",
    estimated_duration_minutes: 90,
    opening_hours: "Mo-Su 09:00-18:00",
    indoor_outdoor: "indoor",
    website: "https://example.org",
    is_top_recommendation: false,
    top_rank: null,
    score_breakdown: {
      interest_score: 95,
      budget_score: 85,
      season_score: 80,
      data_quality_score: 80,
    },
    recommendation_reasons: ["Strong match for your culture interest"],
    ...overrides,
  };
}

describe("RecommendedPoiList", () => {
  it("renders loading, error with retry, and empty states", async () => {
    const { rerender } = render(<RecommendedPoiList items={[]} loading />);
    expect(screen.getByRole("status")).toHaveTextContent("Finding the best matching places");

    const onRetry = vi.fn();
    rerender(<RecommendedPoiList items={[]} error="Service unavailable" onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Service unavailable");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();

    rerender(<RecommendedPoiList items={[]} />);
    expect(screen.getByRole("status")).toHaveTextContent("No points of interest are available");
  });

  it("highlights top items, filters by category, and fires actions", async () => {
    const items: RecommendedPOI[] = [
      makePoi({
        poi_id: "poi-1",
        name: "Louvre Museum",
        category: "museum",
        recommendation_score: 94.2,
        is_top_recommendation: true,
        top_rank: 1,
      }),
      makePoi({
        poi_id: "poi-2",
        name: "Tuileries Garden",
        category: "park",
        estimated_cost_eur: 0,
        admission_fee_status: "free",
        recommendation_score: 84.0,
        is_top_recommendation: true,
        top_rank: 2,
      }),
      makePoi({
        poi_id: "poi-3",
        name: "Secondary Gallery",
        category: "museum",
        recommendation_score: 70.0,
        is_top_recommendation: false,
      }),
    ];

    const onSelectPoi = vi.fn();
    const onToggleShortlist = vi.fn();
    const onTogglePin = vi.fn();

    render(
      <RecommendedPoiList
        items={items}
        selectedPoiId="poi-1"
        shortlistedIds={new Set(["poi-1"])}
        pinnedIds={new Set(["poi-1"])}
        sourceAttribution="Data © OpenStreetMap contributors (ODbL)"
        onSelectPoi={onSelectPoi}
        onToggleShortlist={onToggleShortlist}
        onTogglePin={onTogglePin}
      />,
    );

    expect(
      screen.getByText("Top 2 balanced recommendations from 3 places."),
    ).toBeInTheDocument();
    expect(screen.getByText("Top #1")).toBeInTheDocument();
    expect(screen.getByText("Top #2")).toBeInTheDocument();

    const listItems = screen.getAllByRole("listitem");
    expect(listItems).toHaveLength(3);
    expect(listItems[0]).toHaveAttribute("data-top-recommendation", "true");
    expect(listItems[2]).toHaveAttribute("data-top-recommendation", "false");

    await userEvent.click(within(listItems[1]).getByRole("button", { name: "Focus on map" }));
    expect(onSelectPoi).toHaveBeenCalledWith("poi-2");

    await userEvent.click(within(listItems[1]).getByRole("button", { name: "Add to shortlist" }));
    expect(onToggleShortlist).toHaveBeenCalledWith("poi-2");

    await userEvent.click(within(listItems[1]).getByRole("button", { name: "Pin" }));
    expect(onTogglePin).toHaveBeenCalledWith("poi-2");

    await userEvent.click(screen.getByRole("button", { name: "Park" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByText("Tuileries Garden")).toBeInTheDocument();
  });
});
