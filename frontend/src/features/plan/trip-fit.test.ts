import { describe, expect, it } from "vitest";

import type { Destination, MonthlyClimate } from "@/types/destination";

import {
  budgetFit,
  climateForTrip,
  climateScore,
  describeClimate,
  rankSuggestions,
  typicalTier,
} from "./trip-fit";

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

const months = (temps: number[], rainy = 6): MonthlyClimate[] =>
  temps.map((t, i) => ({
    month: i + 1,
    avg_temp_c: t,
    avg_precipitation_mm: 40,
    rainy_days: rainy,
  }));

const YEAR = months([2, 4, 9, 14, 18, 23, 26, 25, 21, 15, 8, 3]);

describe("budget fit", () => {
  it("compares a typical day with the top of the chosen range", () => {
    expect(budgetFit(city("a", 140, 1), "comfortable")).toBe("within");
    expect(budgetFit(city("a", 160, 1), "comfortable")).toBe("above");
    expect(budgetFit(city("a", 900, 1), "luxury")).toBe("within");
    expect(typicalTier(city("a", 95, 1))).toBe("comfortable");
    expect(typicalTier(city("a", 320, 1))).toBe("luxury");
  });
});

describe("weather", () => {
  it("averages the months a trip spans, weighted by its days", () => {
    // 3 days in May (18°C) and 1 in June (23°C).
    const climate = climateForTrip(YEAR, "2027-05-29", "2027-06-01")!;
    expect(climate.months).toEqual([5, 6]);
    expect(climate.avgTempC).toBe(19);
    expect(describeClimate(climate)).toBe(
      "Around 19°C and about 6 rainy days a month in May and June",
    );
    expect(climateForTrip(undefined, "2027-05-29", "2027-06-01")).toBeNull();
  });

  it("scores the temperature against the traveler's preference", () => {
    const july = climateForTrip(YEAR, "2027-07-10", "2027-07-12");
    expect(climateScore(july, "warm")).toBe(1);
    expect(climateScore(july, "cool")).toBe(0);
    expect(climateScore(july, "no_preference")).toBe(0.5);
  });
});

describe("suggestions", () => {
  it("ranks by profile, then budget, then weather", () => {
    const profile = city("p", 0, 1).interest_scores!;
    const ranked = rankSuggestions({
      destinations: [city("pricey", 400, 1), city("close", 120, 0.95), city("far", 110, 0.1)],
      climates: {},
      taste: { interests: profile, picks: null },
      climatePreference: null,
      tier: "comfortable",
      start: "2027-05-01",
      end: "2027-05-03",
    });
    expect(ranked.map((s) => s.destination.id)).toEqual(["close", "pricey", "far"]);
    expect(ranked[1].budget).toBe("above");
    expect(ranked[0].fitScore).toBeGreaterThanOrEqual(0);
    expect(ranked[0].fitScore).toBeLessThanOrEqual(100);
    expect(ranked[0].fitScore).toBeGreaterThan(ranked[2].fitScore);
  });

  it("puts the traveler's least favorites last, whatever else fits", () => {
    const profile = city("p", 0, 1).interest_scores!;
    const ranked = rankSuggestions({
      destinations: [city("close", 100, 1), city("other", 120, 0.6), city("far", 110, 0.1)],
      climates: {},
      taste: { interests: profile, picks: { top: [], liked: [], least: ["close"] } },
      climatePreference: null,
      tier: "comfortable",
      start: "2027-05-01",
      end: "2027-05-03",
    });
    expect(ranked.map((s) => s.destination.id)).toEqual(["other", "far", "close"]);
    expect(ranked[2].fitScore).toBeLessThanOrEqual(40);
  });
});
