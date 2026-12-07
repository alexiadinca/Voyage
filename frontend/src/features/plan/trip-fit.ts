import type { Destination } from "@/types/destination";
import type { DestinationRecommendationItem } from "@/types/recommendation";
import type { WeatherTripPreviewItem } from "@/types/weather";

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

/* --------------------------------------------------------------- suggestions */

export type Suggestion = {
  destination: Destination;
  score: number;
  fitScore: number;
  budget: BudgetFit | null;
  weather: WeatherTripPreviewItem | null;
  climateSuits: boolean;
  /** Model-generated reasons when ranked by POST /api/v1/recommendations/destinations. */
  reasons?: string[];
  /** Backend comfort-tier total trip cost estimate in EUR (excludes flights). */
  estimatedCostEur?: number;
};

/** Maps backend ML recommendation items into Suggestion cards while keeping the server's order. */
export function suggestionsFromRecommendations({
  items,
  destinations,
  weatherById,
}: {
  items: DestinationRecommendationItem[];
  destinations: Destination[];
  weatherById: Record<string, WeatherTripPreviewItem | undefined>;
}): Suggestion[] {
  const byId = new Map(destinations.map((d) => [d.id, d]));
  const bySlug = new Map(destinations.map((d) => [d.slug, d]));

  return items.flatMap((item) => {
    const destination = byId.get(item.destination_id) ?? bySlug.get(item.slug);
    if (!destination) return [];
    const weather = weatherById[destination.id] ?? null;
    const fitScore = Math.round(Math.max(0, Math.min(100, item.compatibility_score)));
    return [
      {
        destination,
        score: item.compatibility_score / 100,
        fitScore,
        budget: item.budget_fit,
        weather,
        climateSuits: weather?.suits_preference ?? false,
        reasons: item.recommendation_reasons,
        estimatedCostEur: item.estimated_cost_eur,
      },
    ];
  });
}

const WEIGHTS = { profile: 0.55, budget: 0.25, climate: 0.2 };

/**
 * Ranks cities for a "help me choose" trip by how they fit the traveler: their taste first
 * (questionnaire and destination picks), then budget, then the expected weather on their dates.
 * Cities the traveler placed among their least favorites go to the end of the list.
 */
export function rankSuggestions({
  destinations,
  weatherById,
  taste,
  tier,
}: {
  destinations: Destination[];
  /** Weather previews by destination id, as far as they have loaded. */
  weatherById: Record<string, WeatherTripPreviewItem | undefined>;
  taste: Taste;
  tier: BudgetTier;
}): Suggestion[] {
  const tastes = tasteScores(destinations, taste);
  const { max } = budgetTier(tier);

  return destinations
    .map((destination) => {
      const fit = tastes.get(destination.id);
      const cost = dailyCost(destination);
      const budgetScore =
        cost === null || max === null || cost <= max ? 1 : Math.max(0, 1 - (cost - max) / max);
      const weather = weatherById[destination.id] ?? null;
      const weatherScore = weather?.weather_score ?? 0.5;
      const score =
        (fit === null ? -1 : 0) +
        WEIGHTS.profile * (fit ?? 0) +
        WEIGHTS.budget * budgetScore +
        WEIGHTS.climate * weatherScore;
      const fitScore =
        fit === null
          ? Math.round(Math.max(0, Math.min(40, (score + 1) * 40)))
          : Math.round(Math.max(0, Math.min(100, score * 100)));
      return {
        destination,
        score,
        fitScore,
        budget: budgetFit(destination, tier),
        weather,
        climateSuits: weather?.suits_preference ?? false,
      };
    })
    .sort((a, b) => b.score - a.score || a.destination.city.localeCompare(b.destination.city));
}
