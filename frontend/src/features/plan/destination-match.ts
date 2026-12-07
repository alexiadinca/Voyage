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

/** The traveler's destination picks: favorites first, then ones they would enjoy, then least. */
export type PickLists = { top: string[]; liked: string[]; least: string[] };

/** What Voyage knows about the traveler's taste: questionnaire interests and destination picks. */
export type Taste = {
  interests: InterestScores | null | undefined;
  picks: PickLists | null | undefined;
};

/**
 * How much each part counts. The questionnaire carries the most; the picks then pull towards
 * cities like the ones the traveler chose and away from cities like the ones they least want.
 */
const TASTE_WEIGHTS = { profile: 0.5, liked: 0.35, least: 0.25 };
/** Extra for the cities the traveler picked themselves, favorites more than the rest. */
const PICK_BONUS = { top: 0.2, liked: 0.1 };

/** The average interest scores of a set of cities, or null when none of them has scores. */
function centroid(destinations: Destination[]): InterestScores | null {
  const scored = destinations.filter((d) => d.interest_scores);
  if (scored.length === 0) return null;
  const sum = Object.fromEntries(INTEREST_KEYS.map((key) => [key, 0])) as InterestScores;
  for (const d of scored) {
    for (const key of INTEREST_KEYS) sum[key] += d.interest_scores![key] / scored.length;
  }
  return sum;
}

/** Rescales to 0–1 across all cities, since every city shares some interests. */
function rescale(values: (number | null)[]): (number | null)[] {
  const present = values.filter((v): v is number => v !== null);
  if (present.length === 0) return values;
  const low = Math.min(...present);
  const spread = Math.max(...present) - low;
  return values.map((v) => (v === null ? null : spread > 0 ? (v - low) / spread : 0.5));
}

/**
 * How well each city fits the traveler, from their questionnaire and their destination picks.
 * Cities they placed among their least favorites get `null`: they are never a match.
 */
export function tasteScores(destinations: Destination[], taste: Taste): Map<string, number | null> {
  const picks = taste.picks;
  const least = new Set(picks?.least ?? []);
  const byId = new Map(destinations.map((d) => [d.id, d]));
  const pickedOf = (ids: string[]) => ids.flatMap((id) => byId.get(id) ?? []);
  const likedCentroid = picks ? centroid(pickedOf([...picks.top, ...picks.liked])) : null;
  const leastCentroid = picks ? centroid(pickedOf(picks.least)) : null;

  const similarity = (target: InterestScores | null | undefined) =>
    rescale(
      destinations.map((d) =>
        target && d.interest_scores ? profileSimilarity(target, d.interest_scores) : null,
      ),
    );
  const profile = similarity(taste.interests);
  const liked = similarity(likedCentroid);
  const disliked = similarity(leastCentroid);

  const scores = new Map<string, number | null>();
  destinations.forEach((d, i) => {
    if (least.has(d.id)) {
      scores.set(d.id, null);
      return;
    }
    let score = 0;
    let weight = 0;
    if (profile[i] !== null) {
      score += TASTE_WEIGHTS.profile * profile[i]!;
      weight += TASTE_WEIGHTS.profile;
    }
    if (liked[i] !== null) {
      score += TASTE_WEIGHTS.liked * liked[i]!;
      weight += TASTE_WEIGHTS.liked;
    }
    if (disliked[i] !== null) {
      score += TASTE_WEIGHTS.least * (1 - disliked[i]!);
      weight += TASTE_WEIGHTS.least;
    }
    const base = weight > 0 ? score / weight : 0.5;
    const topRank = picks?.top.indexOf(d.id) ?? -1;
    const bonus =
      topRank >= 0
        ? PICK_BONUS.top * (1 - topRank / (2 * Math.max(picks!.top.length, 1)))
        : picks?.liked.includes(d.id)
          ? PICK_BONUS.liked
          : 0;
    scores.set(d.id, Math.min(1, base + bonus));
  });
  return scores;
}

/**
 * Ids of the cities that fit the traveler best, best first. A least favorite is never among
 * them, however close its interests are to the questionnaire.
 */
export function profileMatches(
  destinations: Destination[],
  taste: Taste,
  count = PROFILE_MATCH_COUNT,
): string[] {
  if (!taste.interests && !taste.picks) return [];
  const scores = tasteScores(destinations, taste);
  return destinations
    .flatMap((d) => {
      const score = scores.get(d.id);
      return score === null || score === undefined || !d.interest_scores ? [] : [{ d, score }];
    })
    .sort((x, y) => y.score - x.score || x.d.city.localeCompare(y.d.city))
    .slice(0, count)
    .map(({ d }) => d.id);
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
