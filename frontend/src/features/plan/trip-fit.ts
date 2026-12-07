import { eachDay, fromIsoDate, type IsoDate } from "@/lib/dates/calendar";
import type { Destination, MonthlyClimate } from "@/types/destination";
import type { ClimatePreference } from "@/types/profile";

import { type Taste, tasteScores } from "./destination-match";
import { budgetTier, type BudgetTier } from "./trip-plan";

/* -------------------------------------------------------------------- budget */

export type BudgetFit = "within" | "above";

/** A typical day for one person in this city, in EUR, when the catalog knows it. */
export function dailyCost(destination: Destination): number | null {
  return destination.affordability?.indicative_daily_cost_eur ?? null;
}

/** Whether a typical day in the city fits the chosen budget. Null when the cost is unknown. */
export function budgetFit(destination: Destination, tier: BudgetTier): BudgetFit | null {
  const cost = dailyCost(destination);
  if (cost === null) return null;
  const { max } = budgetTier(tier);
  return max === null || cost <= max ? "within" : "above";
}

/** The budget option a typical day in the city falls in. */
export function typicalTier(destination: Destination): BudgetTier | null {
  const cost = dailyCost(destination);
  if (cost === null) return null;
  if (cost < 80) return "budget";
  if (cost < 150) return "comfortable";
  if (cost < 300) return "premium";
  return "luxury";
}

/* ------------------------------------------------------------------- weather */

export type TripClimate = {
  /** Months of the trip, 1 for January, in travel order. */
  months: number[];
  avgTempC: number;
  /** Rainy days a month, averaged over the trip's months. */
  rainyDays: number;
};

/** The usual weather for the trip's months, weighted by how many days fall in each. */
export function climateForTrip(
  monthly: MonthlyClimate[] | undefined,
  start: IsoDate,
  end: IsoDate,
): TripClimate | null {
  if (!monthly || monthly.length === 0) return null;
  const days = eachDay(start, end).map((day) => fromIsoDate(day).getMonth() + 1);
  const records = days.map((month) => monthly.find((m) => m.month === month));
  if (records.some((r) => !r)) return null;
  const avg = (pick: (m: MonthlyClimate) => number) =>
    records.reduce((sum, r) => sum + pick(r!), 0) / records.length;
  return {
    months: [...new Set(days)],
    avgTempC: Math.round(avg((m) => m.avg_temp_c)),
    rainyDays: Math.round(avg((m) => m.rainy_days)),
  };
}

const MONTHS = new Intl.DateTimeFormat("en-GB", { month: "long" });
const monthName = (month: number) => MONTHS.format(new Date(2000, month - 1, 1));

/** "around 18°C, 5 rainy days in May" or "… in May and June". */
export function describeClimate(climate: TripClimate): string {
  const names = climate.months.map(monthName);
  const when =
    names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  const rain =
    climate.rainyDays <= 1 ? "rarely rainy" : `about ${climate.rainyDays} rainy days a month`;
  return `Around ${climate.avgTempC}°C and ${rain} in ${when}`;
}

/** The temperatures each climate preference enjoys, in °C. */
const COMFORT_RANGES: Record<Exclude<ClimatePreference, "no_preference">, [number, number]> = {
  cold: [-15, 6],
  cool: [6, 16],
  mild: [14, 24],
  warm: [22, 34],
};

/**
 * How well the usual temperature suits the traveler, from 0 to 1. Inside their range it is 1,
 * and it loses a tenth for every degree outside. Neutral without a preference.
 */
export function climateScore(
  climate: TripClimate | null,
  preference: ClimatePreference | null | undefined,
): number {
  if (!climate || !preference || preference === "no_preference") return 0.5;
  const [low, high] = COMFORT_RANGES[preference];
  const t = climate.avgTempC;
  const distance = t < low ? low - t : t > high ? t - high : 0;
  return Math.max(0, 1 - distance / 10);
}

export function climateSuits(
  climate: TripClimate | null,
  preference: ClimatePreference | null | undefined,
): boolean {
  return (
    Boolean(climate && preference && preference !== "no_preference") &&
    climateScore(climate, preference) >= 0.8
  );
}

/* --------------------------------------------------------------- suggestions */

export type Suggestion = {
  destination: Destination;
  score: number;
  fitScore: number;
  budget: BudgetFit | null;
  climate: TripClimate | null;
  climateSuits: boolean;
};

const WEIGHTS = { profile: 0.55, budget: 0.25, climate: 0.2 };

/**
 * Ranks cities for a "help me choose" trip by how they fit the traveler: their taste first
 * (questionnaire and destination picks), then budget, then the usual weather on their dates.
 * Cities the traveler placed among their least favorites go to the end of the list.
 */
export function rankSuggestions({
  destinations,
  climates,
  taste,
  climatePreference,
  tier,
  start,
  end,
}: {
  destinations: Destination[];
  /** Monthly climate by destination id, as far as it has loaded. */
  climates: Record<string, MonthlyClimate[] | undefined>;
  taste: Taste;
  climatePreference: ClimatePreference | null | undefined;
  tier: BudgetTier;
  start: IsoDate;
  end: IsoDate;
}): Suggestion[] {
  const tastes = tasteScores(destinations, taste);
  const { max } = budgetTier(tier);

  return destinations
    .map((destination) => {
      const fit = tastes.get(destination.id);
      const cost = dailyCost(destination);
      const budgetScore =
        cost === null || max === null || cost <= max ? 1 : Math.max(0, 1 - (cost - max) / max);
      const climate = climateForTrip(climates[destination.id], start, end);
      const score =
        (fit === null ? -1 : 0) +
        WEIGHTS.profile * (fit ?? 0) +
        WEIGHTS.budget * budgetScore +
        WEIGHTS.climate * climateScore(climate, climatePreference);
      const fitScore =
        fit === null
          ? Math.round(Math.max(0, Math.min(40, (score + 1) * 40)))
          : Math.round(Math.max(0, Math.min(100, score * 100)));
      return {
        destination,
        score,
        fitScore,
        budget: budgetFit(destination, tier),
        climate,
        climateSuits: climateSuits(climate, climatePreference),
      };
    })
    .sort((a, b) => b.score - a.score || a.destination.city.localeCompare(b.destination.city));
}
