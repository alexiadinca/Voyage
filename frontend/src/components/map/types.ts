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
};

export type MapViewProps = {
  /** Accessible name of the map region. */
  label: string;
  markers: MapMarker[];
  categories: Record<string, MarkerCategory>;
  /** Marker to bring into view with its popup open. */
  selectedId?: string | null;
  onSelect?: (id: string | null) => void;
  /** Sizes the map. It needs a height. */
  className?: string;
};
