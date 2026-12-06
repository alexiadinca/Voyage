import type { MarkerCategory } from "@/components/map/types";
import type { POICategory } from "@/types/poi";

export type POICategoryMeta = MarkerCategory & { pluralLabel: string };

export const POI_CATEGORY_ORDER: readonly POICategory[] = [
  "landmark",
  "museum",
  "park",
  "nature",
  "adventure",
  "entertainment",
  "restaurant",
  "cafe",
  "nightlife",
  "other",
];

export const POI_CATEGORIES: Record<POICategory, POICategoryMeta> = {
  landmark: { label: "Landmark", pluralLabel: "Landmarks", color: "lagoon" },
  museum: { label: "Museum", pluralLabel: "Museums", color: "sky" },
  park: { label: "Park", pluralLabel: "Parks", color: "sage" },
  nature: { label: "Nature", pluralLabel: "Nature", color: "sage" },
  adventure: { label: "Adventure", pluralLabel: "Adventure", color: "aqua" },
  entertainment: { label: "Entertainment", pluralLabel: "Entertainment", color: "aqua" },
  restaurant: { label: "Restaurant", pluralLabel: "Restaurants", color: "apricot" },
  cafe: { label: "Café", pluralLabel: "Cafés", color: "sun" },
  nightlife: { label: "Nightlife", pluralLabel: "Nightlife", color: "blush" },
  other: { label: "Other", pluralLabel: "Other", color: "lagoon" },
};

/** Canonical place tag labels matching `backend/app/data/tags/place_tags_v1.json`. */
export const PLACE_TAG_LABELS: Record<string, string> = {
  local_cuisine: "Local cuisine",
  street_food: "Street food",
  fine_dining: "Fine dining",
  vegan_vegetarian: "Vegan & vegetarian",
  seafood: "Seafood",
  brunch: "Brunch",
  specialty_coffee: "Specialty coffee",
  bakery_dessert: "Bakeries & desserts",
  cocktail_bars: "Cocktail bars",
  wine_bars: "Wine bars",
  craft_beer: "Craft beer",
  live_music: "Live music",
  electronic_clubs: "Electronic & techno clubs",
  mainstream_clubs: "Mainstream clubs",
  rooftop_views: "Rooftops with a view",
  history: "History",
  ancient_archaeology: "Ancient sites & archaeology",
  castles_palaces: "Castles & palaces",
  religious_sites: "Religious sites",
  art_galleries: "Art museums & galleries",
  modern_art: "Modern & contemporary art",
  science_nature_museums: "Science & natural history museums",
  street_art: "Street art",
  markets_shopping: "Markets & shopping",
  viewpoints: "Viewpoints",
  hiking: "Hiking",
  water_sports: "Water sports",
  parks_gardens: "Parks & gardens",
  zoos_theme_parks: "Zoos & theme parks",
};

export function formatPlaceTag(tag: string): string {
  return PLACE_TAG_LABELS[tag] ?? tag.replaceAll("_", " ");
}
