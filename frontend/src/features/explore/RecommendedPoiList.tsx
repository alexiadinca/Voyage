"use client";

import { useMemo, useState } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import type { POICategory, RecommendedPOI } from "@/types/poi";

type RecommendedPoiListProps = {
  items: RecommendedPOI[];
  selectedPoiId?: string | null;
  shortlistedIds?: ReadonlySet<string>;
  pinnedIds?: ReadonlySet<string>;
  sourceAttribution?: string;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  onSelectPoi?: (poiId: string) => void;
  onToggleShortlist?: (poiId: string) => void;
  onTogglePin?: (poiId: string) => void;
};

const CATEGORY_LABELS: Record<POICategory, string> = {
  museum: "Museum",
  landmark: "Landmark",
  park: "Park",
  restaurant: "Restaurant",
  cafe: "Cafe",
  nature: "Nature",
  adventure: "Adventure",
  entertainment: "Entertainment",
  nightlife: "Nightlife",
  other: "Other",
};

function formatCost(poi: RecommendedPOI): string {
  if (poi.admission_fee_status === "free" || poi.estimated_cost_eur === 0) return "Free";
  if (poi.admission_fee_status === "known_amount" && poi.estimated_cost_eur !== null) {
    return `€${poi.estimated_cost_eur}`;
  }
  if (poi.admission_fee_status === "paid_unknown_amount") return "Paid (amount unconfirmed)";
  return "Cost unconfirmed";
}

export function RecommendedPoiList({
  items,
  selectedPoiId = null,
  shortlistedIds,
  pinnedIds,
  sourceAttribution,
  loading = false,
  error = null,
  onRetry,
  onSelectPoi,
  onToggleShortlist,
  onTogglePin,
}: RecommendedPoiListProps) {
  const [activeCategory, setActiveCategory] = useState<POICategory | "all">("all");

  const categories = useMemo(() => {
    const seen = new Set<POICategory>();
    for (const item of items) seen.add(item.category);
    return Array.from(seen).sort();
  }, [items]);

  const filteredItems = useMemo(() => {
    if (activeCategory === "all") return items;
    return items.filter((item) => item.category === activeCategory);
  }, [items, activeCategory]);

  const topCount = useMemo(
    () => items.filter((item) => item.is_top_recommendation).length,
    [items],
  );

  if (loading) {
    return (
      <p role="status" className="text-ink/75 text-base">
        Finding the best matching places…
      </p>
    );
  }

  if (error) {
    return (
      <div
        className={
          "rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-4 border p-6"
        }
      >
        <StatusMessage tone="error">{error}</StatusMessage>
        {onRetry && (
          <div>
            <Button variant="primary" onClick={onRetry}>
              Try again
            </Button>
          </div>
        )}
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <StatusMessage tone="info">
        No points of interest are available for this destination yet.
      </StatusMessage>
    );
  }

  return (
    <section aria-labelledby="recommended-pois-heading" className="flex flex-col gap-5">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 id="recommended-pois-heading" className="text-ink font-serif text-2xl">
            Places matched to you
          </h2>
          <p className="text-ink/75 text-sm">
            {topCount > 0
              ? `Top ${topCount} balanced recommendations from ${items.length} places.`
              : `${items.length} places evaluated.`}
          </p>
        </div>
        {sourceAttribution && <p className="text-ink/60 text-xs">{sourceAttribution}</p>}
      </header>

      {categories.length > 1 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter places by category">
          <Button
            size="md"
            variant={activeCategory === "all" ? "primary" : "secondary"}
            aria-pressed={activeCategory === "all"}
            onClick={() => setActiveCategory("all")}
          >
            All ({items.length})
          </Button>
          {categories.map((category) => (
            <Button
              key={category}
              size="md"
              variant={activeCategory === category ? "primary" : "secondary"}
              aria-pressed={activeCategory === category}
              onClick={() => setActiveCategory(category)}
            >
              {CATEGORY_LABELS[category]}
            </Button>
          ))}
        </div>
      )}

      {filteredItems.length === 0 ? (
        <StatusMessage tone="info">No places match the selected category filter.</StatusMessage>
      ) : (
        <ol className="flex flex-col gap-4">
          {filteredItems.map((poi) => {
            const isSelected = selectedPoiId === poi.poi_id;
            const isShortlisted = shortlistedIds?.has(poi.poi_id) ?? false;
            const isPinned = pinnedIds?.has(poi.poi_id) ?? false;

            return (
              <li
                key={poi.poi_id}
                data-top-recommendation={poi.is_top_recommendation ? "true" : "false"}
                className={cn(
                  "rounded-card bg-ivory shadow-soft border p-5 transition-colors",
                  isSelected
                    ? "border-lagoon ring-lagoon/30 ring-2"
                    : poi.is_top_recommendation
                      ? "border-lagoon/40"
                      : "border-ink/12",
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {poi.is_top_recommendation && (
                        <span
                          className={
                            "rounded-control bg-sun/70 text-ink px-2.5 py-0.5 text-xs font-semibold"
                          }
                        >
                          {poi.top_rank ? `Top #${poi.top_rank}` : "Top match"}
                        </span>
                      )}
                      <span
                        className={
                          "rounded-control bg-sky/40 text-ink px-2.5 py-0.5 text-xs font-semibold"
                        }
                      >
                        {CATEGORY_LABELS[poi.category]}
                      </span>
                      <span className="text-ink/75 text-xs font-semibold tabular-nums">
                        Match {Math.round(poi.recommendation_score)}/100
                      </span>
                    </div>

                    <h3 className="text-ink text-lg font-semibold">{poi.name}</h3>

                    <p className="text-ink/75 text-sm">
                      {poi.estimated_duration_minutes
                        ? `${poi.estimated_duration_minutes} min`
                        : "Duration unconfirmed"}{" "}
                      · {formatCost(poi)}
                      {poi.opening_hours ? ` · Hours: ${poi.opening_hours}` : ""}
                    </p>

                    {poi.recommendation_reasons.length > 0 && (
                      <p className="text-ink/80 text-sm">
                        {poi.recommendation_reasons.join(" · ")}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {onSelectPoi && (
                      <Button
                        size="md"
                        variant={isSelected ? "primary" : "secondary"}
                        aria-pressed={isSelected}
                        onClick={() => onSelectPoi(poi.poi_id)}
                      >
                        {isSelected ? "Selected on map" : "Focus on map"}
                      </Button>
                    )}
                    {onToggleShortlist && (
                      <Button
                        size="md"
                        variant={isShortlisted ? "primary" : "secondary"}
                        aria-pressed={isShortlisted}
                        onClick={() => onToggleShortlist(poi.poi_id)}
                      >
                        {isShortlisted ? "In shortlist" : "Add to shortlist"}
                      </Button>
                    )}
                    {onTogglePin && (
                      <Button
                        size="md"
                        variant={isPinned ? "primary" : "secondary"}
                        aria-pressed={isPinned}
                        onClick={() => onTogglePin(poi.poi_id)}
                      >
                        {isPinned ? "Pinned" : "Pin"}
                      </Button>
                    )}
                  </div>
                </div>

                {poi.website && (
                  <p className="mt-3 text-sm">
                    <a
                      href={poi.website}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-lagoon font-semibold underline underline-offset-4"
                    >
                      Visit website
                    </a>
                  </p>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
