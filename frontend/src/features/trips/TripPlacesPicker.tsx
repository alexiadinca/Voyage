"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import type { MarkerColor } from "@/components/map/types";
import { StatusMessage } from "@/components/ui/StatusMessage";
import {
  formatPlaceTag,
  POI_CATEGORIES,
  POI_CATEGORY_ORDER,
} from "@/features/destinations/poi-categories";
import { cn } from "@/lib/cn";
import { fetchDestinationPois } from "@/lib/destinations/api";
import { getAccessToken } from "@/lib/profile/api";
import { fetchPoiRecommendations } from "@/lib/recommendations/api";
import { replaceTripShortlist } from "@/lib/trips/api";
import type { POICategory, POIItem } from "@/types/poi";
import type { POIRecommendationItem } from "@/types/recommendation";
import type { TripShortlistItemInput, TripStatus } from "@/types/trip";

import { formatApiError } from "./editor-utils";

type CategoryFilter = POICategory | "all";

type TripPlacesPickerProps = {
  tripId: string;
  tripStatus: TripStatus;
  destinationSlug: string;
  cityName: string;
  pois?: POIItem[];
  shortlist: TripShortlistItemInput[];
  onShortlistChange: (next: TripShortlistItemInput[]) => void;
  onHighlightPoi?: (poiId: string) => void;
};

const fallbackSurfaces: Record<MarkerColor, string> = {
  lagoon: "bg-lagoon/15 text-lagoon",
  sky: "bg-sky/35 text-ink",
  aqua: "bg-aqua/35 text-ink",
  sun: "bg-sun/35 text-ink",
  sage: "bg-sage/40 text-ink",
  apricot: "bg-apricot/35 text-ink",
  blush: "bg-blush/35 text-ink",
};

function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return remainder > 0 ? `${hours}h ${remainder}m` : `${hours}h`;
}

function formatReviewCount(count: number): string {
  if (count >= 1000) return `${(count / 1000).toFixed(1)}k`;
  return String(count);
}

function PinIcon({ filled }: { filled: boolean }) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      focusable="false"
      className="size-4 shrink-0"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12.5 3.5 16.5 7.5l-2 2-.5 3-3.5-3.5-3.5 3.5-.5-3-2-2 4-4z" />
      <path d="M10 13.5v4" />
    </svg>
  );
}

function CheckIcon({ checked }: { checked: boolean }) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      focusable="false"
      className="size-4 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {checked ? <path d="m4.5 10.5 3.5 3.5 7.5-7.5" /> : <path d="M10 4.5v11M4.5 10h11" />}
    </svg>
  );
}

function PlaceThumbnail({ poi }: { poi: POIItem }) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const meta = POI_CATEGORIES[poi.category] ?? POI_CATEGORIES.other;
  const canShowImage = Boolean(poi.image_url) && poi.image_url !== failedUrl;

  if (!canShowImage) {
    return (
      <span
        aria-hidden="true"
        className={cn(
          "rounded-control border-ink/10 flex size-16 shrink-0 items-center justify-center border text-center text-[0.6875rem] font-semibold",
          fallbackSurfaces[meta.color],
        )}
      >
        {meta.label}
      </span>
    );
  }

  return (
    <span className="rounded-control border-ink/10 bg-ink/5 block size-16 shrink-0 overflow-hidden border">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={poi.image_url ?? undefined}
        alt={poi.name}
        loading="lazy"
        onError={() => setFailedUrl(poi.image_url)}
        className="h-full w-full object-cover"
      />
    </span>
  );
}

/** Searchable city POI catalog with Select and Pin controls for trip planning. */
export function TripPlacesPicker({
  tripId,
  tripStatus,
  destinationSlug,
  cityName,
  pois: externalPois,
  shortlist,
  onShortlistChange,
  onHighlightPoi,
}: TripPlacesPickerProps) {
  const [fetchState, setFetchState] = useState<{
    slug: string;
    items: POIItem[];
    error: string | null;
  } | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<CategoryFilter>("all");
  const [hiddenGemsOnly, setHiddenGemsOnly] = useState(false);
  const [selectedOnly, setSelectedOnly] = useState(false);
  const [topPicksOnly, setTopPicksOnly] = useState(false);
  const [recsState, setRecsState] = useState<{
    key: string;
    items: POIRecommendationItem[];
  } | null>(null);

  const requestCounterRef = useRef(0);
  const recKey = `${tripId}:${destinationSlug}`;

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function loadRecommendations() {
      try {
        const token = await getAccessToken();
        if (cancelled || !token) return;
        const response = await fetchPoiRecommendations(
          token,
          {
            destination_slug: destinationSlug,
            trip_id: tripId,
            top_k: 15,
            include_all: true,
          },
          controller.signal,
        );
        if (!cancelled) {
          setRecsState({ key: recKey, items: response.items });
        }
      } catch {
        // Picker stays usable even if personalized POI ranking is unavailable.
      }
    }

    void loadRecommendations();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [destinationSlug, tripId, recKey]);

  useEffect(() => {
    if (externalPois !== undefined) {
      return;
    }

    const controller = new AbortController();

    fetchDestinationPois(destinationSlug, { limit: 200 }, controller.signal)
      .then((catalog) => {
        setFetchState({ slug: destinationSlug, items: catalog.items, error: null });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setFetchState({
          slug: destinationSlug,
          items: [],
          error:
            error instanceof Error && error.message
              ? error.message
              : "We could not load places for this destination.",
        });
      });

    return () => controller.abort();
  }, [destinationSlug, externalPois]);

  const loading =
    externalPois === undefined && (fetchState === null || fetchState.slug !== destinationSlug);
  const loadError =
    externalPois === undefined && fetchState?.slug === destinationSlug ? fetchState.error : null;
  const pois = useMemo(
    () => externalPois ?? (fetchState?.slug === destinationSlug ? fetchState.items : []),
    [externalPois, fetchState, destinationSlug],
  );

  const shortlistByPoiId = useMemo(() => {
    const map = new Map<string, TripShortlistItemInput>();
    for (const entry of shortlist) {
      map.set(entry.poi_id, entry);
    }
    return map;
  }, [shortlist]);

  const selectedCount = useMemo(
    () => shortlist.filter((entry) => entry.selected_by_user).length,
    [shortlist],
  );
  const pinnedCount = useMemo(
    () => shortlist.filter((entry) => entry.selected_by_user && entry.pinned).length,
    [shortlist],
  );

  const availableCategories = useMemo(() => {
    const counts = new Map<POICategory, number>();
    for (const poi of pois) {
      counts.set(poi.category, (counts.get(poi.category) ?? 0) + 1);
    }
    return POI_CATEGORY_ORDER.filter((key) => (counts.get(key) ?? 0) > 0).map((key) => ({
      key,
      label: POI_CATEGORIES[key].pluralLabel,
      count: counts.get(key) ?? 0,
    }));
  }, [pois]);

  const recsByPoiId = useMemo(() => {
    const map = new Map<string, POIRecommendationItem>();
    if (recsState?.key === recKey) {
      for (const item of recsState.items) {
        map.set(item.poi_id, item);
      }
    }
    return map;
  }, [recsState, recKey]);

  const recOrderByPoiId = useMemo(() => {
    const map = new Map<string, number>();
    if (recsState?.key === recKey) {
      recsState.items.forEach((item, index) => {
        map.set(item.poi_id, index);
      });
    }
    return map;
  }, [recsState, recKey]);

  const topPickCount = useMemo(() => {
    let count = 0;
    for (const poi of pois) {
      if (recsByPoiId.get(poi.id)?.is_top_pick) count += 1;
    }
    return count;
  }, [pois, recsByPoiId]);

  const filteredPois = useMemo(() => {
    const query = search.trim().toLowerCase();
    const matched = pois.filter((poi) => {
      const entry = shortlistByPoiId.get(poi.id);
      const isSelected = Boolean(entry?.selected_by_user);

      if (selectedOnly && !isSelected) return false;
      if (topPicksOnly && !recsByPoiId.get(poi.id)?.is_top_pick) return false;
      if (category !== "all" && poi.category !== category) return false;
      if (hiddenGemsOnly && !poi.is_hidden_gem) return false;

      if (query.length > 0) {
        const meta = POI_CATEGORIES[poi.category] ?? POI_CATEGORIES.other;
        const haystack = [
          poi.name,
          poi.description ?? "",
          meta.label,
          meta.pluralLabel,
          ...poi.interest_tags.map(formatPlaceTag),
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(query)) return false;
      }

      return true;
    });

    if (recOrderByPoiId.size === 0) {
      return matched;
    }

    return [...matched].sort((a, b) => {
      const orderA = recOrderByPoiId.get(a.id) ?? Number.MAX_SAFE_INTEGER;
      const orderB = recOrderByPoiId.get(b.id) ?? Number.MAX_SAFE_INTEGER;
      return orderA - orderB;
    });
  }, [
    pois,
    shortlistByPoiId,
    selectedOnly,
    topPicksOnly,
    recsByPoiId,
    recOrderByPoiId,
    category,
    hiddenGemsOnly,
    search,
  ]);

  async function applyShortlistUpdate(next: TripShortlistItemInput[]) {
    const previous = shortlist;
    setSaveError(null);
    onShortlistChange(next);

    if (tripStatus !== "draft") {
      return;
    }

    const requestId = ++requestCounterRef.current;
    setSaving(true);
    try {
      const token = await getAccessToken();
      if (!token) {
        throw new Error("Please sign in again to save your selected places.");
      }
      await replaceTripShortlist(token, tripId, next);
      if (requestId === requestCounterRef.current) {
        setSaving(false);
      }
    } catch (error) {
      if (requestId === requestCounterRef.current) {
        onShortlistChange(previous);
        setSaveError(
          formatApiError(error, "Could not save your place selection. Please try again."),
        );
        setSaving(false);
      }
    }
  }

  function handleToggleSelect(poiId: string) {
    const current = shortlistByPoiId.get(poiId);
    const currentlySelected = Boolean(current?.selected_by_user);
    const without = shortlist.filter((item) => item.poi_id !== poiId);
    const next = currentlySelected
      ? without
      : [...without, { poi_id: poiId, selected_by_user: true, pinned: false }];
    void applyShortlistUpdate(next);
  }

  function handleTogglePin(poiId: string) {
    const current = shortlistByPoiId.get(poiId);
    const currentlyPinned = Boolean(current?.selected_by_user && current?.pinned);
    const without = shortlist.filter((item) => item.poi_id !== poiId);
    const next = currentlyPinned
      ? [...without, { poi_id: poiId, selected_by_user: true, pinned: false }]
      : [...without, { poi_id: poiId, selected_by_user: true, pinned: true }];
    void applyShortlistUpdate(next);
  }

  if (loading) {
    return (
      <p role="status" className="text-ink/75 py-6 text-sm">
        Loading places in {cityName}…
      </p>
    );
  }

  if (loadError) {
    return <StatusMessage tone="error">{loadError}</StatusMessage>;
  }

  return (
    <section
      aria-labelledby="trip-places-picker-heading"
      className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-4 border p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 id="trip-places-picker-heading" className="text-ink text-lg font-semibold">
            Pick &amp; pin places in {cityName}
          </h3>
          <p className="text-ink/75 text-sm">
            Pinned places get top priority. Or generate straight away and let Voyage choose.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="bg-sky/40 text-ink rounded-full px-3 py-1 font-semibold tabular-nums">
            Selected ({selectedCount}) · Pinned ({pinnedCount})
          </span>
          {saving && (
            <span role="status" className="text-ink/65 text-xs">
              Saving…
            </span>
          )}
        </div>
      </div>

      {saveError && <StatusMessage tone="error">{saveError}</StatusMessage>}

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search places"
            placeholder={`Search ${cityName} places or tags…`}
            className="rounded-control border-ink/20 bg-ivory text-ink placeholder:text-ink/50 focus-visible:outline-ink min-w-[14rem] flex-1 border px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
          />
          {topPickCount > 0 && (
            <button
              type="button"
              aria-pressed={topPicksOnly}
              onClick={() => setTopPicksOnly((prev) => !prev)}
              className={cn(
                "rounded-control focus-visible:outline-ink border px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
                topPicksOnly
                  ? "border-lagoon bg-lagoon text-ivory"
                  : "border-lagoon/40 bg-sky/25 text-ink hover:bg-sky/40",
              )}
            >
              Top {topPickCount} for you
            </button>
          )}
          <button
            type="button"
            aria-pressed={hiddenGemsOnly}
            onClick={() => setHiddenGemsOnly((prev) => !prev)}
            className={cn(
              "rounded-control focus-visible:outline-ink border px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
              hiddenGemsOnly
                ? "border-lagoon bg-lagoon text-ivory"
                : "border-ink/20 bg-ivory text-ink hover:bg-sky/20",
            )}
          >
            Hidden gems
          </button>
          <button
            type="button"
            aria-pressed={selectedOnly}
            onClick={() => setSelectedOnly((prev) => !prev)}
            className={cn(
              "rounded-control focus-visible:outline-ink border px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
              selectedOnly
                ? "border-lagoon bg-lagoon text-ivory"
                : "border-ink/20 bg-ivory text-ink hover:bg-sky/20",
            )}
          >
            Selected only ({selectedCount})
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by category">
          <button
            type="button"
            aria-pressed={category === "all"}
            onClick={() => setCategory("all")}
            className={cn(
              "focus-visible:outline-ink rounded-full border px-3 py-1 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
              category === "all"
                ? "border-lagoon bg-lagoon text-ivory"
                : "border-ink/15 bg-ivory text-ink hover:bg-sky/20",
            )}
          >
            All ({pois.length})
          </button>
          {availableCategories.map((cat) => (
            <button
              key={cat.key}
              type="button"
              aria-pressed={category === cat.key}
              onClick={() => setCategory(cat.key)}
              className={cn(
                "focus-visible:outline-ink rounded-full border px-3 py-1 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
                category === cat.key
                  ? "border-lagoon bg-lagoon text-ivory"
                  : "border-ink/15 bg-ivory text-ink hover:bg-sky/20",
              )}
            >
              {cat.label} ({cat.count})
            </button>
          ))}
        </div>
      </div>

      {filteredPois.length === 0 ? (
        <p className="text-ink/75 rounded-control border-ink/10 border p-4 text-sm">
          No places match your current filters.
        </p>
      ) : (
        <ul className="grid max-h-[34rem] gap-3 overflow-y-auto pr-1 sm:grid-cols-2">
          {filteredPois.map((poi) => {
            const entry = shortlistByPoiId.get(poi.id);
            const isSelected = Boolean(entry?.selected_by_user);
            const isPinned = Boolean(entry?.selected_by_user && entry?.pinned);
            const catMeta = POI_CATEGORIES[poi.category] ?? POI_CATEGORIES.other;
            const rec = recsByPoiId.get(poi.id);

            return (
              <li
                key={poi.id}
                onMouseEnter={() => onHighlightPoi?.(poi.id)}
                className={cn(
                  "rounded-control flex flex-col justify-between gap-3 border p-3.5 transition-colors",
                  isPinned
                    ? "border-lagoon bg-sky/15"
                    : isSelected
                      ? "border-lagoon/60 bg-sage/20"
                      : rec?.is_top_pick
                        ? "border-lagoon/35 bg-sky/10"
                        : "border-ink/12 bg-ivory",
                )}
              >
                <div className="flex gap-3">
                  <PlaceThumbnail poi={poi} />
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="text-ink truncate text-sm font-semibold">{poi.name}</p>
                      {rec?.is_top_pick && rec.top_pick_rank !== null ? (
                        <span className="bg-lagoon text-ivory rounded-full px-2 py-0.5 text-[0.6875rem] font-semibold tabular-nums">
                          Top #{rec.top_pick_rank} · {Math.round(rec.compatibility_score)}%
                        </span>
                      ) : rec ? (
                        <span className="bg-sky/45 text-ink rounded-full px-2 py-0.5 text-[0.6875rem] font-semibold tabular-nums">
                          {Math.round(rec.compatibility_score)}% match
                        </span>
                      ) : null}
                      {poi.is_hidden_gem && (
                        <span className="bg-sun/60 text-ink rounded-full px-2 py-0.5 text-[0.6875rem] font-semibold">
                          Hidden gem
                        </span>
                      )}
                    </div>
                    <p className="text-ink/70 text-xs">
                      {catMeta.label} · {formatDuration(poi.visit_duration_minutes)}
                      {poi.rating !== null && (
                        <>
                          {" "}
                          · ★ {poi.rating.toFixed(1)}
                          {poi.review_count !== null
                            ? ` (${formatReviewCount(poi.review_count)})`
                            : ""}
                        </>
                      )}
                    </p>
                    {rec && rec.recommendation_reasons.length > 0 && (
                      <p className="text-lagoon line-clamp-1 text-xs font-medium">
                        {rec.recommendation_reasons[0]}
                      </p>
                    )}
                    {poi.interest_tags.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-0.5">
                        {poi.interest_tags.slice(0, 3).map((tag) => (
                          <span
                            key={tag}
                            className="border-ink/12 bg-ivory text-ink/80 rounded-full border px-2 py-0.5 text-[0.6875rem]"
                          >
                            {formatPlaceTag(tag)}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2">
                  <button
                    type="button"
                    aria-pressed={isSelected}
                    aria-label={
                      isSelected
                        ? `Remove ${poi.name} from shortlist`
                        : `Add ${poi.name} to shortlist`
                    }
                    onClick={() => handleToggleSelect(poi.id)}
                    className={cn(
                      "rounded-control focus-visible:outline-ink inline-flex items-center gap-1.5 border px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
                      isSelected
                        ? "border-sage bg-sage text-ink"
                        : "border-ink/20 bg-ivory text-ink hover:bg-sky/20",
                    )}
                  >
                    <CheckIcon checked={isSelected} />
                    {isSelected ? "Selected" : "Add"}
                  </button>
                  <button
                    type="button"
                    aria-pressed={isPinned}
                    aria-label={isPinned ? `Unpin ${poi.name}` : `Pin ${poi.name} as must-visit`}
                    onClick={() => handleTogglePin(poi.id)}
                    className={cn(
                      "rounded-control focus-visible:outline-ink inline-flex items-center gap-1.5 border px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
                      isPinned
                        ? "border-lagoon bg-lagoon text-ivory"
                        : "border-ink/20 bg-ivory text-ink hover:bg-sky/20",
                    )}
                  >
                    <PinIcon filled={isPinned} />
                    {isPinned ? "Pinned" : "Pin"}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
