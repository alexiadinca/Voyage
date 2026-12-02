import type { MarkerCategory } from "@/components/map/types";
import type { DestinationCategory } from "@/types/destination";

export const DESTINATION_CATEGORIES: Record<DestinationCategory, MarkerCategory> = {
  city_break_cultural: { label: "City break", color: "lagoon" },
  beach_seaside: { label: "Beach and seaside", color: "sun" },
  mountain_ski: { label: "Mountain and ski", color: "sky" },
  nature_adventure: { label: "Nature and adventure", color: "blush" },
};
