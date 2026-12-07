import type { Destination } from "@/types/destination";
import type { InterestKey, InterestScores } from "@/types/profile";

/** How many of the closest cities carry the "Matches your traveler profile" label. */
export const PROFILE_MATCH_COUNT = 5;

const INTEREST_KEYS: InterestKey[] = [
  "culture",
  "nature",
  "adventure",
  "relaxation",
  "gastronomy",
  "nightlife",
  "beach",
  "winter_sports",
];

/**
 * How close a city's interest scores are to the traveler's, from 0 to 1 (cosine similarity).
 * Both use the same eight interests on a 0–1 scale.
 */
export function profileSimilarity(profile: InterestScores, city: InterestScores): number {
  let dot = 0;
  let a = 0;
  let b = 0;
  for (const key of INTEREST_KEYS) {
    dot += profile[key] * city[key];
    a += profile[key] ** 2;
    b += city[key] ** 2;
  }
  return a === 0 || b === 0 ? 0 : dot / Math.sqrt(a * b);
}

/** Ids of the cities closest to the traveler's profile, closest first. */
export function profileMatches(
  destinations: Destination[],
  profile: InterestScores | null | undefined,
  count = PROFILE_MATCH_COUNT,
): string[] {
  if (!profile) return [];
  return destinations
    .filter((d) => d.interest_scores)
    .map((d) => ({ id: d.id, score: profileSimilarity(profile, d.interest_scores!) }))
    .sort((x, y) => y.score - x.score)
    .slice(0, count)
    .map((m) => m.id);
}

/** A feeling the traveler can filter cities by, and the interest that carries it. */
export type Mood = {
  id: string;
  label: string;
  /** The city fits when this interest scores at least `min`. */
  interest: InterestKey;
  min: number;
};

/**
 * Thresholds are set so each feeling keeps a handful of cities: most cities score high on
 * food and nightlife, so those need more to stand out.
 */
export const MOODS: Mood[] = [
  { id: "culture", label: "Culture and history", interest: "culture", min: 0.85 },
  { id: "food", label: "Food and wine", interest: "gastronomy", min: 0.85 },
  { id: "sea", label: "Sun and sea", interest: "beach", min: 0.75 },
  { id: "nature", label: "Nature and hiking", interest: "nature", min: 0.8 },
  { id: "snow", label: "Snow and skiing", interest: "winter_sports", min: 0.7 },
  { id: "slow", label: "Slow and relaxing", interest: "relaxation", min: 0.8 },
  { id: "nightlife", label: "Nightlife", interest: "nightlife", min: 0.85 },
];

export function fitsMood(destination: Destination, mood: Mood): boolean {
  return (destination.interest_scores?.[mood.interest] ?? 0) >= mood.min;
}

/** A random item other than `current` when there is a choice. */
export function pickRandom<T>(items: T[], current: T | null, random = Math.random): T | null {
  const pool = items.length > 1 ? items.filter((item) => item !== current) : items;
  if (pool.length === 0) return null;
  return pool[Math.floor(random() * pool.length)];
}
