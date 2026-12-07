import { describe, expect, it } from "vitest";

import type { Destination } from "@/types/destination";
import type { WeatherTripPreviewItem } from "@/types/weather";

import { budgetFit, rankSuggestions, typicalTier } from "./trip-fit";

const city = (id: string, cost: number, culture: number): Destination => ({
  id,
  slug: id,
  city: id,
  country: "",
  primary_category: "city_break_cultural",
  latitude: 0,
  longitude: 0,
  description: "",
  affordability: { indicative_daily_cost_eur: cost },
  interest_scores: {
    culture,
    nature: 0.4,
    adventure: 0.3,
    relaxation: 0.5,
    gastronomy: 0.7,
    nightlife: 0.6,
    beach: 0,
    winter_sports: 0,
  },
});

const preview = (
  id: string,
  weather_score: number,
  suits_preference = false,
): WeatherTripPreviewItem => ({
  destination_id: id,
  slug: id,
  coverage: "forecast",
  fetched_at: "2027-03-10T10:00:00Z",
  is_stale: false,
  provider_error: false,
  temp_min_c: 10,
  temp_max_c: 18,
  avg_temp_c: 14,
  precip_prob_max_pct: 15,
  rainy_days_count: 0,
  typical_rainy_days_per_month: null,
  dominant_condition: "clear",
  dominant_label: "Clear",
  weather_score,
  suits_preference,
  summary_text: "Forecast: 10–18°C, clear skies",
  highlights: [],
  marine: null,
  snow: null,
});

describe("budget fit", () => {
  it("compares a typical day with the top of the chosen range", () => {
    expect(budgetFit(city("a", 140, 1), "comfortable")).toBe("within");
    expect(budgetFit(city("a", 160, 1), "comfortable")).toBe("above");
    expect(budgetFit(city("a", 900, 1), "luxury")).toBe("within");
    expect(typicalTier(city("a", 95, 1))).toBe("comfortable");
    expect(typicalTier(city("a", 320, 1))).toBe("luxury");
  });
});

describe("suggestions", () => {
  it("ranks by profile, then budget, then weather_score, using 0.5 when weather is still loading", () => {
    const profile = city("p", 0, 1).interest_scores!;
    const ranked = rankSuggestions({
      destinations: [city("pricey", 400, 1), city("close", 120, 0.95), city("far", 110, 0.1)],
      weatherById: {
        close: preview("close", 0.9, true),
      },
      taste: { interests: profile, picks: null },
      tier: "comfortable",
    });
    expect(ranked.map((s) => s.destination.id)).toEqual(["close", "pricey", "far"]);
    expect(ranked[0].climateSuits).toBe(true);
    expect(ranked[0].weather?.weather_score).toBe(0.9);
    expect(ranked[1].budget).toBe("above");
    // "pricey" had no preview yet, so it falls back to neutral 0.5 weather_score and suits=false.
    expect(ranked[1].weather).toBeNull();
    expect(ranked[1].climateSuits).toBe(false);
    expect(ranked[0].fitScore).toBeGreaterThanOrEqual(0);
    expect(ranked[0].fitScore).toBeLessThanOrEqual(100);
    expect(ranked[0].fitScore).toBeGreaterThan(ranked[2].fitScore);
  });

  it("lets weather_score break ties and shift ranking for equal taste and budget", () => {
    const profile = city("p", 0, 1).interest_scores!;
    const ranked = rankSuggestions({
      destinations: [city("rainy", 110, 0.85), city("sunny", 110, 0.85)],
      weatherById: {
        rainy: preview("rainy", 0.2, false),
        sunny: preview("sunny", 0.95, true),
      },
      taste: { interests: profile, picks: null },
      tier: "comfortable",
    });
    expect(ranked.map((s) => s.destination.id)).toEqual(["sunny", "rainy"]);
    expect(ranked[0].fitScore).toBeGreaterThan(ranked[1].fitScore);
    expect(ranked[0].climateSuits).toBe(true);
    expect(ranked[1].climateSuits).toBe(false);
  });

  it("puts the traveler's least favorites last, whatever else fits", () => {
    const profile = city("p", 0, 1).interest_scores!;
    const ranked = rankSuggestions({
      destinations: [city("close", 100, 1), city("other", 120, 0.6), city("far", 110, 0.1)],
      weatherById: {
        close: preview("close", 1.0, true),
      },
      taste: { interests: profile, picks: { top: [], liked: [], least: ["close"] } },
      tier: "comfortable",
    });
    expect(ranked.map((s) => s.destination.id)).toEqual(["other", "far", "close"]);
    expect(ranked[2].fitScore).toBeLessThanOrEqual(40);
  });
});
