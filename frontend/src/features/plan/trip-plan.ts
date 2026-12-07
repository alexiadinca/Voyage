import type { IsoDate } from "@/lib/dates/calendar";
import type { Destination, DestinationCategory } from "@/types/destination";
import type { ComfortPreference } from "@/types/profile";
import type { TripCreatePayload } from "@/types/trip";

/**
 * The longest trip the planner accepts, counting both the first and the last day. Matches
 * the trips API (`trip_max_duration_days`), which turns longer trips down.
 */
export const MAX_TRIP_DAYS = 7;

/** The largest group the planner accepts. */
export const MAX_TRAVELERS = 12;

/** How far ahead the calendar lets a traveler look, in months. */
export const MAX_MONTHS_AHEAD = 18;

/** Whether the traveler arrives with a city in mind or wants Voyage to suggest one. */
export type StartingPoint = "known" | "suggest";

/** The kinds of trip a traveler can choose when Voyage suggests the city. */
export type TripType = Extract<
  DestinationCategory,
  "mountain_ski" | "beach_seaside" | "city_break_cultural"
>;

export const TRIP_TYPES: { id: TripType; label: string; description: string }[] = [
  {
    id: "mountain_ski",
    label: "Mountain",
    description: "Peaks, trails and fresh air. Ski resorts in winter, hiking towns in summer.",
  },
  {
    id: "beach_seaside",
    label: "Beach and seaside",
    description: "Sand, sea and slow afternoons, with harbour towns and coastal walks.",
  },
  {
    id: "city_break_cultural",
    label: "City break",
    description: "Museums, old towns, food and evenings out in a city worth exploring.",
  },
];

export function tripTypeLabel(type: TripType): string {
  return TRIP_TYPES.find((option) => option.id === type)?.label ?? type;
}

/* ------------------------------------------------------------------ travelers */

/** Who the traveler is going with. "solo" is implied by a group of one. */
export type TravelGroup = "solo" | "couple" | "family" | "friends";

export const GROUP_OPTIONS: { id: Exclude<TravelGroup, "solo">; label: string; body: string }[] = [
  { id: "couple", label: "A couple", body: "Two of you, at your own pace." },
  { id: "family", label: "Family", body: "Relatives of any age travelling together." },
  { id: "friends", label: "Friends", body: "A group of friends sharing the trip." },
];

export type Travelers = {
  count: number;
  group: TravelGroup | null;
  /** Null until the traveler answers whether children are coming. */
  withChildren: boolean | null;
  /** How many of `count` are children. Zero without children. */
  children: number;
};

export const INITIAL_TRAVELERS: Travelers = {
  count: 2,
  group: null,
  withChildren: null,
  children: 0,
};

/** Children are asked about for families and friends; a couple with children is a family. */
export function asksAboutChildren(travelers: Travelers): boolean {
  return travelers.count > 1 && (travelers.group === "family" || travelers.group === "friends");
}

export function travelersComplete(travelers: Travelers): boolean {
  if (travelers.count < 1) return false;
  if (travelers.count === 1) return true;
  if (!travelers.group || travelers.group === "solo") return false;
  if (travelers.group === "couple") return travelers.count === 2;
  if (travelers.withChildren === null) return false;
  if (!travelers.withChildren) return true;
  return travelers.children >= 1 && travelers.children <= travelers.count - 1;
}

/** "4 travelers: family, 2 children" or "Just you". */
export function describeTravelers(travelers: Travelers): string {
  if (travelers.count === 1) return "Just you";
  const group = GROUP_OPTIONS.find((g) => g.id === travelers.group)?.label.toLowerCase();
  const kids =
    travelers.withChildren && travelers.children > 0
      ? `, ${travelers.children} ${travelers.children === 1 ? "child" : "children"}`
      : "";
  return `${travelers.count} travelers${group ? `: ${group}` : ""}${kids}`;
}

/** The travelers of a saved trip, as the trips API returns them. */
export function travelersFromTrip(trip: {
  traveler_count: number;
  travel_group: TravelGroup | null;
  children_count: number;
}): Travelers {
  const children = trip.children_count ?? 0;
  return {
    count: trip.traveler_count,
    group: trip.travel_group ?? (trip.traveler_count === 1 ? "solo" : null),
    withChildren: children > 0,
    children,
  };
}

/* --------------------------------------------------------------------- budget */

export type BudgetTier = "budget" | "comfortable" | "premium" | "luxury";

/**
 * Spending per person per day in EUR, for accommodation, food, local transport and
 * entrance fees. Flights are not included. `max` is null for the open-ended top tier.
 */
export const BUDGET_TIERS: {
  id: BudgetTier;
  label: string;
  body: string;
  min: number;
  max: number | null;
}[] = [
  {
    id: "budget",
    label: "Budget-friendly",
    body: "Hostels or simple rooms, street food and free sights.",
    min: 40,
    max: 80,
  },
  {
    id: "comfortable",
    label: "Comfortable",
    body: "Mid-range hotels, sit-down meals and the main attractions.",
    min: 80,
    max: 150,
  },
  {
    id: "premium",
    label: "Premium",
    body: "Boutique hotels, great restaurants and guided experiences.",
    min: 150,
    max: 300,
  },
  {
    id: "luxury",
    label: "Luxury",
    body: "Five-star stays, fine dining and private tours.",
    min: 300,
    max: null,
  },
];

/** Where the budget axis ends. The luxury tier runs off its end. */
export const BUDGET_AXIS_MAX = 450;

/** The tier that matches the comfort level in the traveler's profile. */
export const TIER_FOR_COMFORT: Record<ComfortPreference, BudgetTier> = {
  economy: "budget",
  standard: "comfortable",
  premium: "premium",
};

export function budgetTier(id: BudgetTier) {
  return BUDGET_TIERS.find((tier) => tier.id === id)!;
}

/** "€80–150" or "€300+". */
export function formatTierRange(id: BudgetTier): string {
  const tier = budgetTier(id);
  return tier.max === null ? `€${tier.min}+` : `€${tier.min}–${tier.max}`;
}

const euros = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});

/** Total for the group and the whole trip, as a min and max (max null when open-ended). */
export function estimateTotal(
  id: BudgetTier,
  days: number,
  travelers: number,
): { min: number; max: number | null } {
  const tier = budgetTier(id);
  return {
    min: tier.min * days * travelers,
    max: tier.max === null ? null : tier.max * days * travelers,
  };
}

/** "about €2,000–3,750" or, for the open-ended tier, "at least €9,000". */
export function formatEstimate({ min, max }: { min: number; max: number | null }): string {
  return max === null
    ? `at least ${euros.format(min)}`
    : `about ${euros.format(min)}–${euros.format(max).replace("€", "")}`;
}

/**
 * One amount for the trips API, which takes a single total budget: the middle of the tier's
 * range (or its start plus a third for the open-ended tier), for the group and the whole trip.
 */
export function budgetForApi(id: BudgetTier, days: number, travelers: number): number {
  const tier = budgetTier(id);
  const perDay = tier.max === null ? Math.round(tier.min * 1.33) : (tier.min + tier.max) / 2;
  return perDay * days * travelers;
}

export type DateRange = { start: IsoDate | null; end: IsoDate | null };

type TripPlanCommon = {
  travelers: Travelers;
  budget: {
    tier: BudgetTier;
    /** Per person per day, EUR. */
    perPersonPerDay: { min: number; max: number | null };
    /** The single amount the trips API expects, EUR, for the group and the whole trip. */
    totalEur: number;
  };
  startDate: IsoDate;
  endDate: IsoDate;
};

/**
 * What the planner hands on when the traveler confirms. Both paths end with a city: the
 * traveler picks it, or picks it from the suggestions for their kind of trip.
 */
export type TripPlanRequest = TripPlanCommon & {
  startingPoint: StartingPoint;
  /** The kind of trip, when Voyage suggested the city. */
  tripType: TripType | null;
  destination: Pick<Destination, "id" | "slug" | "city" | "country">;
};

/** The comfort level the trips API knows that is closest to the budget option. */
const COMFORT_FOR_TIER: Record<BudgetTier, ComfortPreference> = {
  budget: "economy",
  comfortable: "standard",
  premium: "premium",
  luxury: "premium",
};

/** Body of `POST /api/v1/trips`. */
export function toCreatePayload(request: TripPlanRequest): TripCreatePayload {
  const { travelers } = request;
  return {
    start_date: request.startDate,
    end_date: request.endDate,
    total_budget_eur: request.budget.totalEur,
    traveler_count: travelers.count,
    travel_group: travelers.count === 1 ? "solo" : travelers.group,
    children_count: travelers.withChildren ? travelers.children : 0,
    destination_id: request.destination.id,
    preference_overrides: { comfort_preference: COMFORT_FOR_TIER[request.budget.tier] },
  };
}
