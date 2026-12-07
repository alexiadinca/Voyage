import { describe, expect, it } from "vitest";

import type { Destination } from "@/types/destination";
import type { InterestScores } from "@/types/profile";

import {
  fitsMood,
  MOODS,
  pickRandom,
  profileMatches,
  profileSimilarity,
  tasteScores,
} from "./destination-match";

const scores = (partial: Partial<InterestScores>): InterestScores => ({
  culture: 0,
  nature: 0,
  adventure: 0,
  relaxation: 0,
  gastronomy: 0,
  nightlife: 0,
  beach: 0,
  winter_sports: 0,
  ...partial,
});

const city = (id: string, interest_scores: InterestScores): Destination => ({
  id,
  slug: id,
  city: id,
  country: "",
  primary_category: "city_break_cultural",
  latitude: 0,
  longitude: 0,
  description: "",
  interest_scores,
});

const ROME = city("rome", scores({ culture: 0.98, gastronomy: 0.94, nightlife: 0.72 }));
const IBIZA = city("ibiza", scores({ beach: 0.94, nightlife: 0.98, relaxation: 0.68 }));
const BANSKO = city("bansko", scores({ winter_sports: 0.84, nature: 0.82, adventure: 0.8 }));

describe("profile matches", () => {
  it("scores identical interests as a perfect match and unrelated ones as none", () => {
    const profile = scores({ culture: 1, gastronomy: 0.5 });
    expect(profileSimilarity(profile, profile)).toBeCloseTo(1);
    expect(profileSimilarity(scores({ culture: 1 }), scores({ beach: 1 }))).toBe(0);
  });

  it("ranks the cities closest to the traveler first", () => {
    const skier = scores({ winter_sports: 0.9, nature: 0.7, adventure: 0.6 });
    const rome = scores({ culture: 0.9, gastronomy: 0.8, winter_sports: 0.2 });
    expect(profileMatches([ROME, IBIZA, BANSKO], { interests: skier, picks: null }, 1)).toEqual([
      "bansko",
    ]);
    expect(profileMatches([IBIZA, BANSKO, ROME], { interests: rome, picks: null }, 2)).toEqual([
      "rome",
      "bansko",
    ]);
  });

  it("marks nothing without a profile or picks", () => {
    expect(profileMatches([ROME], { interests: null, picks: null })).toEqual([]);
  });
});

describe("matches with destination picks", () => {
  const ANTALYA = city("antalya", scores({ beach: 0.96, relaxation: 0.9, nightlife: 0.6 }));
  const NICE = city("nice", scores({ beach: 0.8, culture: 0.7, gastronomy: 0.85 }));
  const LISBON = city("lisbon", scores({ culture: 0.9, gastronomy: 0.88, beach: 0.5 }));
  const ALL = [ANTALYA, NICE, LISBON, ROME, IBIZA, BANSKO];
  const sunSeeker = scores({ beach: 0.9, relaxation: 0.8, gastronomy: 0.5 });
  const picks = { top: ["lisbon"], liked: ["rome"], least: ["antalya", "bansko"] };

  it("follows the questionnaire alone when there are no picks", () => {
    expect(profileMatches(ALL, { interests: sunSeeker, picks: null }, 1)).toEqual(["antalya"]);
  });

  it("never matches a least favorite, however close it is to the questionnaire", () => {
    const matches = profileMatches(ALL, { interests: sunSeeker, picks });
    expect(matches).not.toContain("antalya");
    expect(matches).not.toContain("bansko");
    expect(matches).toHaveLength(4);
  });

  it("puts the favorites and cities like them ahead of cities like the least favorites", () => {
    const matches = profileMatches(ALL, { interests: sunSeeker, picks });
    expect(matches[0]).toBe("lisbon");
    // Nice is a beach city like Antalya, but it shares food and culture with the favorites.
    expect(matches.indexOf("nice")).toBeLessThan(matches.indexOf("ibiza"));
  });

  it("scores least favorites as no fit at all", () => {
    const fit = tasteScores(ALL, { interests: sunSeeker, picks });
    expect(fit.get("antalya")).toBeNull();
    expect(fit.get("lisbon")).toBeGreaterThan(fit.get("ibiza")!);
  });

  it("works from the picks alone, before the questionnaire scores load", () => {
    const matches = profileMatches(ALL, { interests: null, picks }, 2);
    expect(matches[0]).toBe("lisbon");
    expect(matches).not.toContain("antalya");
  });
});

describe("moods", () => {
  const mood = (id: string) => MOODS.find((m) => m.id === id)!;

  it("keeps the cities that score high on the mood's interest", () => {
    expect([ROME, IBIZA, BANSKO].filter((d) => fitsMood(d, mood("culture")))).toEqual([ROME]);
    expect([ROME, IBIZA, BANSKO].filter((d) => fitsMood(d, mood("sea")))).toEqual([IBIZA]);
    expect([ROME, IBIZA, BANSKO].filter((d) => fitsMood(d, mood("snow")))).toEqual([BANSKO]);
  });
});

describe("pickRandom", () => {
  it("never repeats the current pick when there is another", () => {
    expect(pickRandom(["a", "b"], "a", () => 0)).toBe("b");
    expect(pickRandom(["a"], "a", () => 0)).toBe("a");
    expect(pickRandom([], null)).toBeNull();
  });
});
