import type { IsoDate } from "@/lib/dates/calendar";
import type { Destination, DestinationCategory } from "@/types/destination";

/** The longest trip the itinerary engine plans, counting both the first and the last day. */
export const MAX_TRIP_DAYS = 7;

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

export type DateRange = { start: IsoDate | null; end: IsoDate | null };

/**
 * What the planner hands on when the traveler confirms. A known trip names the destination;
 * a suggested trip names the kind of place, and the recommendations pick the city.
 */
export type TripPlanRequest =
  | {
      startingPoint: "known";
      destination: Pick<Destination, "id" | "slug" | "city" | "country">;
      startDate: IsoDate;
      endDate: IsoDate;
    }
  | {
      startingPoint: "suggest";
      tripType: TripType;
      startDate: IsoDate;
      endDate: IsoDate;
    };
