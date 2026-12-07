import { describe, expect, it } from "vitest";

import {
  budgetForApi,
  describeTravelers,
  estimateTotal,
  formatEstimate,
  toCreatePayload,
  travelersComplete,
  travelersFromTrip,
  type Travelers,
  type TripPlanRequest,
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

  it("sends who travels to the trips API and reads it back", () => {
    const request = (t: Travelers): TripPlanRequest => ({
      startingPoint: "known",
      tripType: null,
      destination: { id: "d1", slug: "lisbon", city: "Lisbon", country: "Portugal" },
      travelers: t,
      budget: { tier: "budget", perPersonPerDay: { min: 40, max: 80 }, totalEur: 360 },
      startDate: "2027-03-12",
      endDate: "2027-03-14",
    });

    const solo = toCreatePayload(request(travelers({ count: 1 })));
    expect(solo).toMatchObject({ traveler_count: 1, travel_group: "solo", children_count: 0 });

    // Children only count once the traveler said yes.
    const friends = toCreatePayload(
      request(travelers({ count: 4, group: "friends", withChildren: false, children: 2 })),
    );
    expect(friends).toMatchObject({ travel_group: "friends", children_count: 0 });

    expect(
      describeTravelers(
        travelersFromTrip({ traveler_count: 3, travel_group: "family", children_count: 1 }),
      ),
    ).toBe("3 travelers: family, 1 child");
    expect(
      describeTravelers(
        travelersFromTrip({ traveler_count: 2, travel_group: null, children_count: 0 }),
      ),
    ).toBe("2 travelers");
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
