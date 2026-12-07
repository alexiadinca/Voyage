export type MarkerColor = "lagoon" | "sky" | "aqua" | "sun" | "sage" | "apricot" | "blush";

export type MarkerCategory = { label: string; color: MarkerColor };

export type MapMarker = {
  id: string;
  latitude: number;
  longitude: number;
  title: string;
  /** Key into the `categories` given to the map. */
  category: string;
  /** Short line under the title, such as the country. */
  subtitle?: string;
  description?: string;
  link?: { href: string; label: string };
  /** 1-based stop order shown on markers when the map is in itinerary mode. */
  order?: number;
};

/** South-west and north-east corners, each as [latitude, longitude]. */
export type MapBounds = [[number, number], [number, number]];

export type MapViewProps = {
  /** Accessible name of the map region. */
  label: string;
  markers: MapMarker[];
  categories: Record<string, MarkerCategory>;
  /** Area to show. Without it, the map fits all the markers. */
  focus?: MapBounds;
  /** "explore" shows category pins; "itinerary" numbers stops and connects them in order. */
  mode?: "explore" | "itinerary";
  /** Marker to bring into view with its popup open. */
  selectedId?: string | null;
  /** Minimum zoom level used when focusing a selected marker or fitting markers. Defaults to 6. */
  selectedZoom?: number;
  onSelect?: (id: string | null) => void;
  /** Sizes the map. It needs a height. */
  className?: string;
};
