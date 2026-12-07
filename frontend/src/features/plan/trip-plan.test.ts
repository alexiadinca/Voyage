import { describe, expect, it } from "vitest";

import {
  budgetForApi,
  describeTravelers,
  estimateTotal,
  formatEstimate,
  travelersComplete,
  type Travelers,
} from "./trip-plan";

const travelers = (partial: Partial<Travelers>): Travelers => ({
  count: 2,
  group: null,
  withChildren: null,
  children: 0,
  ...partial,
});

describe("travelers", () => {
  it("needs no more answers for one traveler", () => {
    expect(travelersComplete(travelers({ count: 1 }))).toBe(true);
    expect(describeTravelers(travelers({ count: 1 }))).toBe("Just you");
  });

  it("needs a group for two or more, and a children answer for families and friends", () => {
    expect(travelersComplete(travelers({}))).toBe(false);
    expect(travelersComplete(travelers({ group: "couple" }))).toBe(true);
    expect(travelersComplete(travelers({ count: 3, group: "couple" }))).toBe(false);
    expect(travelersComplete(travelers({ count: 3, group: "friends" }))).toBe(false);
    expect(travelersComplete(travelers({ count: 3, group: "friends", withChildren: false }))).toBe(
      true,
    );
  });

  it("keeps at least one adult", () => {
    const family = { count: 3, group: "family" as const, withChildren: true };
    expect(travelersComplete(travelers({ ...family, children: 2 }))).toBe(true);
    expect(travelersComplete(travelers({ ...family, children: 3 }))).toBe(false);
    expect(travelersComplete(travelers({ ...family, children: 0 }))).toBe(false);
    expect(describeTravelers(travelers({ ...family, children: 2 }))).toBe(
      "3 travelers: family, 2 children",
    );
  });
});

describe("budget", () => {
  it("estimates the whole trip for the group", () => {
    expect(formatEstimate(estimateTotal("budget", 5, 2))).toBe("about €400–800");
    expect(formatEstimate(estimateTotal("premium", 10, 2))).toBe("about €3,000–6,000");
    expect(formatEstimate(estimateTotal("luxury", 3, 2))).toBe("at least €1,800");
  });

  it("sends one amount to the trips API", () => {
    expect(budgetForApi("comfortable", 3, 4)).toBe(1380);
    expect(budgetForApi("luxury", 1, 1)).toBe(399);
  });
});
