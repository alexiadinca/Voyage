import { describe, expect, it } from "vitest";

import type { Destination } from "@/types/destination";
import type { InterestScores } from "@/types/profile";

import {
  fitsMood,
  MOODS,
  pickRandom,
  profileMatches,
  profileSimilarity,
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
    expect(profileMatches([ROME, IBIZA, BANSKO], skier, 2)).toEqual(["bansko", "rome"]);
  });

  it("marks nothing without a profile", () => {
    expect(profileMatches([ROME], null)).toEqual([]);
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
