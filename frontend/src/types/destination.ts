export type DestinationCategory =
  "city_break_cultural" | "beach_seaside" | "mountain_ski" | "nature_adventure";

/** The parts of `GET /api/v1/destinations` entries that the frontend uses. */
export type Destination = {
  id: string;
  slug: string;
  city: string;
  country: string;
  primary_category: DestinationCategory;
  latitude: number;
  longitude: number;
  description: string;
};
