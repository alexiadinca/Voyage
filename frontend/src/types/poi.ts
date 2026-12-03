export type POICategory =
  | "museum"
  | "landmark"
  | "park"
  | "restaurant"
  | "cafe"
  | "nature"
  | "adventure"
  | "entertainment"
  | "nightlife"
  | "other";

export type AdmissionFeeStatus = "free" | "known_amount" | "paid_unknown_amount" | "unknown";
export type IndoorOutdoor = "indoor" | "outdoor" | "mixed" | "unknown";
export type VerificationStatus = "unverified" | "auto_validated" | "manually_verified";
export type OSMType = "node" | "way" | "relation";

/** Stored point-of-interest item returned by `GET /api/v1/destinations/{slug}/pois`. */
export type POIItem = {
  id: string;
  destination_slug: string;
  source_id: string | null;
  osm_type: OSMType | null;
  osm_id: number | null;
  name: string;
  category: POICategory;
  interest_tags: string[];
  latitude: number;
  longitude: number;
  description: string | null;
  admission_cost_eur: number | null;
  admission_fee_status: AdmissionFeeStatus;
  opening_hours: string | null;
  website: string | null;
  visit_duration_minutes: number;
  indoor_outdoor: IndoorOutdoor;
  price_level: number | null;
  rating: number | null;
  review_count: number | null;
  popularity_score: number | null;
  is_hidden_gem: boolean;
  wikidata_id: string | null;
  wikipedia_url: string | null;
  google_maps_url: string | null;
  image_url: string | null;
  image_attribution: string | null;
  source: string;
  source_attribution: string;
  verification_status: VerificationStatus;
};

/** Paginated stored POIs and coverage metadata for a destination. */
export type DestinationPOIsResponse = {
  destination_slug: string;
  items: POIItem[];
  total: number;
  limit: number;
  offset: number;
  available_categories: Partial<Record<POICategory, number>>;
  eligible_for_full_planning: boolean;
  source_attribution: string;
};
