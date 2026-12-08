"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { MapView } from "@/components/map/MapView";
import type { MapMarker, MarkerColor } from "@/components/map/types";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import {
  DestinationNotFoundError,
  fetchDestinationBySlug,
  fetchDestinationPois,
} from "@/lib/destinations/api";
import { getAccessToken } from "@/lib/profile/api";
import { fetchPoiRecommendations } from "@/lib/recommendations/api";
import { useSession } from "@/lib/session/SessionProvider";
import type { Destination } from "@/types/destination";
import type { DestinationPOIsResponse, POICategory, POIItem } from "@/types/poi";
import type { POIRecommendationItem } from "@/types/recommendation";

import { formatPlaceTag, POI_CATEGORIES, POI_CATEGORY_ORDER } from "./poi-categories";

type ExplorerState =
  | { status: "loading" }
  | { status: "not_found" }
  | { status: "error" }
  | { status: "ready"; destination: Destination; catalog: DestinationPOIsResponse };

type CategoryFilter = POICategory | "all";

const swatches: Record<MarkerColor, string> = {
  lagoon: "bg-lagoon",
  sky: "bg-sky",
  aqua: "bg-aqua",
  sun: "bg-sun",
  sage: "bg-sage",
  apricot: "bg-apricot",
  blush: "bg-blush",
};

const badgeSurfaces: Record<MarkerColor, string> = {
  lagoon: "bg-lagoon text-ivory",
  sky: "bg-sky text-ink",
  aqua: "bg-aqua text-ink",
  sun: "bg-sun text-ink",
  sage: "bg-sage text-ink",
  apricot: "bg-apricot text-ink",
  blush: "bg-blush text-ink",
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

const focusStyles =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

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

function toMarker(poi: POIItem, rec?: POIRecommendationItem): MapMarker {
  const parts: string[] = [];
  if (rec?.is_top_pick && rec.top_pick_rank !== null) {
    parts.push(`Top #${rec.top_pick_rank} for you · ${Math.round(rec.compatibility_score)}%`);
  } else if (rec) {
    parts.push(`${Math.round(rec.compatibility_score)}% match`);
  }
  if (poi.rating !== null) {
    parts.push(
      poi.review_count !== null
        ? `★ ${poi.rating.toFixed(1)} (${formatReviewCount(poi.review_count)})`
        : `★ ${poi.rating.toFixed(1)}`,
    );
  }
  if (poi.is_hidden_gem) parts.push("Hidden gem");

  return {
    id: poi.id,
    latitude: poi.latitude,
    longitude: poi.longitude,
    title: poi.name,
    category: poi.category,
    subtitle: parts.length > 0 ? parts.join(" · ") : undefined,
    description:
      rec?.recommendation_reasons[0] ?? poi.opening_hours ?? poi.description ?? undefined,
  };
}

/** Curated places for a single destination: split map and searchable card list. */
export function DestinationPlacesExplorer({ slug }: { slug: string }) {
  const session = useSession();
  const [state, setState] = useState<ExplorerState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [category, setCategory] = useState<CategoryFilter>("all");
  const [search, setSearch] = useState("");
  const [hiddenGemsOnly, setHiddenGemsOnly] = useState(false);
  const [topPicksOnly, setTopPicksOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [recsState, setRecsState] = useState<{
    slug: string;
    modelVersion: string;
    items: POIRecommendationItem[];
  } | null>(null);
  const mapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      fetchDestinationBySlug(slug, controller.signal),
      fetchDestinationPois(slug, { limit: 200 }, controller.signal),
    ])
      .then(([destination, catalog]) => {
        setState({ status: "ready", destination, catalog });
        setSelectedId(catalog.items[0]?.id ?? null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof DestinationNotFoundError) {
          setState({ status: "not_found" });
        } else {
          setState({ status: "error" });
        }
      });

    return () => controller.abort();
  }, [slug, attempt]);

  useEffect(() => {
    if (session.status !== "signed-in" || state.status !== "ready") return;
    const controller = new AbortController();
    let cancelled = false;

    async function loadRecommendations() {
      try {
        const token = await getAccessToken();
        if (cancelled || !token) return;
        const response = await fetchPoiRecommendations(
          token,
          { destination_slug: slug, top_k: 15, include_all: true },
          controller.signal,
        );
        if (!cancelled) {
          setRecsState({
            slug,
            modelVersion: response.model_version,
            items: response.items,
          });
        }
      } catch {
        // Explorer remains fully functional in unranked public mode if ranking fails or onboarding is incomplete.
      }
    }

    void loadRecommendations();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [session.status, state.status, slug]);

  const allItems = useMemo(() => (state.status === "ready" ? state.catalog.items : []), [state]);

  const recsByPoiId = useMemo(() => {
    const map = new Map<string, POIRecommendationItem>();
    if (recsState?.slug === slug) {
      for (const item of recsState.items) {
        map.set(item.poi_id, item);
      }
    }
    return map;
  }, [recsState, slug]);

  const recOrderByPoiId = useMemo(() => {
    const map = new Map<string, number>();
    if (recsState?.slug === slug) {
      recsState.items.forEach((item, index) => {
        map.set(item.poi_id, index);
      });
    }
    return map;
  }, [recsState, slug]);

  const topPickCount = useMemo(() => {
    let count = 0;
    for (const poi of allItems) {
      if (recsByPoiId.get(poi.id)?.is_top_pick) count += 1;
    }
    return count;
  }, [allItems, recsByPoiId]);

  const activeModelVersion = recsState?.slug === slug ? recsState.modelVersion : null;

  const visible = useMemo(() => {
    const query = search.trim().toLowerCase();
    const matched = allItems.filter((poi) => {
      if (category !== "all" && poi.category !== category) return false;
      if (hiddenGemsOnly && !poi.is_hidden_gem) return false;
      if (topPicksOnly && !recsByPoiId.get(poi.id)?.is_top_pick) return false;
      if (query.length > 0) {
        const haystack = [
          poi.name,
          POI_CATEGORIES[poi.category].label,
          POI_CATEGORIES[poi.category].pluralLabel,
          ...poi.interest_tags.map(formatPlaceTag),
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });

    if (recOrderByPoiId.size === 0) return matched;

    return [...matched].sort((a, b) => {
      const orderA = recOrderByPoiId.get(a.id) ?? Number.MAX_SAFE_INTEGER;
      const orderB = recOrderByPoiId.get(b.id) ?? Number.MAX_SAFE_INTEGER;
      return orderA - orderB;
    });
  }, [allItems, category, hiddenGemsOnly, topPicksOnly, recsByPoiId, recOrderByPoiId, search]);

  const activeSelectedId = useMemo(() => {
    if (selectedId && visible.some((poi) => poi.id === selectedId)) return selectedId;
    return visible[0]?.id ?? null;
  }, [selectedId, visible]);

  const selectedPoi = useMemo(
    () => visible.find((poi) => poi.id === activeSelectedId) ?? null,
    [visible, activeSelectedId],
  );

  const markers = useMemo(
    () => visible.map((poi) => toMarker(poi, recsByPoiId.get(poi.id))),
    [visible, recsByPoiId],
  );

  const categoryEntries = useMemo(() => {
    if (state.status !== "ready") return [];
    const counts = state.catalog.available_categories;
    return POI_CATEGORY_ORDER.filter((key) => (counts[key] ?? 0) > 0).map((key) => ({
      key,
      meta: POI_CATEGORIES[key],
      count: counts[key] ?? 0,
    }));
  }, [state]);

  const photoCount = useMemo(
    () => allItems.filter((poi) => Boolean(poi.image_url)).length,
    [allItems],
  );
  const hiddenGemCount = useMemo(
    () => allItems.filter((poi) => poi.is_hidden_gem).length,
    [allItems],
  );

  function retry() {
    setState({ status: "loading" });
    setAttempt((count) => count + 1);
  }

  function resetFilters() {
    setCategory("all");
    setSearch("");
    setHiddenGemsOnly(false);
    setTopPicksOnly(false);
  }

  function chooseFromList(id: string) {
    setSelectedId(id);
    mapRef.current?.scrollIntoView?.({ block: "nearest" });
  }

  if (state.status === "loading") {
    return (
      <p role="status" className="text-ink/75 py-16 text-center">
        Loading places…
      </p>
    );
  }

  if (state.status === "not_found") {
    return (
      <div className="flex max-w-prose flex-col items-start gap-4">
        <BackToCitiesLink />
        <StatusMessage tone="info">
          We could not find a city with the address “{slug}”.
        </StatusMessage>
      </div>
    );
  }

  if (state.status === "error") {
    return (
      <div className="flex max-w-prose flex-col items-start gap-4">
        <BackToCitiesLink />
        <StatusMessage tone="error">
          We could not load places for this city. Check your connection and try again.
        </StatusMessage>
        <Button onClick={retry}>Try again</Button>
      </div>
    );
  }

  const { destination, catalog } = state;

  return (
    <div className="flex flex-col gap-4">
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="space-y-1">
          <BackToCitiesLink />
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h1 className="text-ink text-[1.75rem] leading-tight font-semibold">
              {destination.city}
            </h1>
            <span className="text-ink/70 text-base">{destination.country}</span>
            {catalog.eligible_for_full_planning && (
              <span className="border-ink/15 bg-sage text-ink inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold">
                <span aria-hidden="true" className="bg-lagoon size-2 rounded-full" />
                Ready for planning
              </span>
            )}
          </div>
          {destination.description && (
            <p className="text-ink/75 max-w-2xl text-sm">{destination.description}</p>
          )}
        </div>

        <div className="flex flex-col gap-3 lg:items-end">
          <ButtonLink
            href={`/plan?destination=${encodeURIComponent(destination.slug)}`}
            className="self-start lg:self-end"
          >
            Plan a trip to {destination.city}
          </ButtonLink>
          {allItems.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <StatPill label="Curated" value={`${catalog.total} places`} />
              <StatPill label="With photos" value={`${photoCount} / ${allItems.length}`} />
              {hiddenGemCount > 0 && (
                <StatPill
                  label="Hidden gems"
                  value={String(hiddenGemCount)}
                  className="bg-sun/35"
                />
              )}
            </div>
          )}
        </div>
      </div>

      {allItems.length === 0 ? (
        <StatusMessage tone="info">
          No curated places have been imported for {destination.city} yet.
        </StatusMessage>
      ) : (
        <>
          {/* Filter controls */}
          <div className="space-y-2.5">
            <div
              role="group"
              aria-label="Filter by category"
              className="-m-1 flex gap-2 overflow-x-auto p-1 sm:flex-wrap"
            >
              <FilterChip pressed={category === "all"} onClick={() => setCategory("all")}>
                <span>All places</span>
                <span className="text-ink/70 text-xs">{catalog.total}</span>
              </FilterChip>
              {categoryEntries.map(({ key, meta, count }) => (
                <FilterChip key={key} pressed={category === key} onClick={() => setCategory(key)}>
                  <Swatch color={meta.color} />
                  <span>{meta.pluralLabel}</span>
                  <span className="text-ink/70 text-xs">{count}</span>
                </FilterChip>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <div className="relative min-w-52 flex-1 sm:max-w-sm">
                <label htmlFor="poi-search" className="sr-only">
                  Search places or tags
                </label>
                <input
                  id="poi-search"
                  type="search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search places or tags…"
                  className={cn(
                    "rounded-control border-ink/20 bg-ivory text-ink placeholder:text-ink/50 min-h-11 w-full border px-3.5 text-sm",
                    focusStyles,
                  )}
                />
              </div>

              {topPickCount > 0 && (
                <button
                  type="button"
                  aria-pressed={topPicksOnly}
                  onClick={() => setTopPicksOnly((current) => !current)}
                  className={cn(
                    "rounded-control flex min-h-11 items-center gap-2 border px-3.5 text-sm font-semibold",
                    topPicksOnly
                      ? "border-lagoon bg-lagoon text-ivory"
                      : "border-lagoon/40 bg-sky/25 text-ink hover:bg-sky/40",
                    focusStyles,
                  )}
                >
                  Top {topPickCount} for you
                </button>
              )}

              <button
                type="button"
                aria-pressed={hiddenGemsOnly}
                onClick={() => setHiddenGemsOnly((current) => !current)}
                className={cn(
                  "rounded-control border-ink/20 flex min-h-11 items-center gap-2 border px-3.5 text-sm font-semibold",
                  hiddenGemsOnly ? "bg-sun border-ink/40" : "bg-ivory hover:bg-sun/25",
                  focusStyles,
                )}
              >
                <Swatch color="sun" />
                Hidden gems only
              </button>

              <p role="status" className="text-ink/75 text-sm sm:ml-auto">
                {visible.length === 1
                  ? `1 of ${allItems.length} places`
                  : `${visible.length} of ${allItems.length} places`}
              </p>
            </div>
          </div>

          {/* Split Map + List */}
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[26rem_1fr]">
            <div
              ref={mapRef}
              className="flex scroll-mt-20 flex-col gap-3 lg:order-2 lg:scroll-mt-24"
            >
              <MapView
                label={`Map of places in ${destination.city}`}
                markers={markers}
                categories={POI_CATEGORIES}
                selectedId={activeSelectedId}
                selectedZoom={15}
                onSelect={setSelectedId}
                className="h-[52dvh] min-h-80 lg:h-[30rem]"
              />
              {selectedPoi && (
                <SelectedPlaceCard poi={selectedPoi} rec={recsByPoiId.get(selectedPoi.id)} />
              )}
            </div>

            <PlacesList
              pois={visible}
              recsByPoiId={recsByPoiId}
              selectedId={activeSelectedId}
              onSelect={chooseFromList}
              onResetFilters={resetFilters}
            />
          </div>

          <footer className="border-ink/10 text-ink/70 flex flex-wrap items-center justify-between gap-2 border-t pt-3 text-xs">
            <span>{catalog.source_attribution}</span>
            <span>
              {activeModelVersion
                ? `Personalized match (${activeModelVersion})`
                : "Sorted by curated popularity"}
            </span>
          </footer>
        </>
      )}
    </div>
  );
}

function PlacesList({
  pois,
  recsByPoiId,
  selectedId,
  onSelect,
  onResetFilters,
}: {
  pois: POIItem[];
  recsByPoiId: Map<string, POIRecommendationItem>;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onResetFilters: () => void;
}) {
  const listRef = useRef<HTMLUListElement>(null);

  useEffect(() => {
    const list = listRef.current;
    const item = list?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!list || !item) return;
    const above = item.offsetTop < list.scrollTop;
    const below = item.offsetTop + item.offsetHeight > list.scrollTop + list.clientHeight;
    if (above || below) list.scrollTop = item.offsetTop - list.clientHeight / 3;
  }, [selectedId]);

  if (pois.length === 0) {
    return (
      <div className="rounded-card border-ink/10 bg-ivory flex flex-col items-start gap-3 border p-6 lg:order-1">
        <p className="font-semibold">No places match those filters.</p>
        <p className="text-ink/75 text-sm">
          Try clearing the search box or switching off a filter.
        </p>
        <Button variant="secondary" onClick={onResetFilters}>
          Reset filters
        </Button>
      </div>
    );
  }

  return (
    <ul
      ref={listRef}
      aria-label="Places"
      className="rounded-card border-ink/10 bg-ivory relative max-h-[34rem] space-y-2 overflow-y-auto border p-2.5 lg:order-1 lg:max-h-[44rem]"
    >
      {pois.map((poi) => {
        const meta = POI_CATEGORIES[poi.category];
        const selected = poi.id === selectedId;
        const rec = recsByPoiId.get(poi.id);

        return (
          <li key={poi.id}>
            <button
              type="button"
              aria-pressed={selected}
              onClick={() => onSelect(poi.id)}
              className={cn(
                "rounded-control flex w-full gap-3 border p-2.5 text-left transition-colors",
                selected
                  ? "bg-sky/45 border-lagoon/40"
                  : rec?.is_top_pick
                    ? "bg-sky/12 border-lagoon/25 hover:bg-sky/25"
                    : "bg-ivory hover:bg-sky/20 border-transparent",
                focusStyles,
              )}
            >
              <PlacePhoto poi={poi} className="h-24 w-28 shrink-0" />
              <span className="flex min-w-0 flex-1 flex-col justify-between gap-1">
                <span className="space-y-1">
                  <span className="flex items-start justify-between gap-2">
                    <span className="line-clamp-2 text-sm leading-snug font-semibold">
                      {poi.name}
                    </span>
                    <span className="flex shrink-0 items-center gap-1">
                      {rec?.is_top_pick && rec.top_pick_rank !== null ? (
                        <span className="bg-lagoon text-ivory rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums">
                          Top #{rec.top_pick_rank} · {Math.round(rec.compatibility_score)}%
                        </span>
                      ) : rec ? (
                        <span className="bg-sky/45 text-ink rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums">
                          {Math.round(rec.compatibility_score)}%
                        </span>
                      ) : null}
                      {poi.is_hidden_gem && (
                        <span className="bg-sun text-ink rounded-full px-2 py-0.5 text-xs font-semibold">
                          Gem
                        </span>
                      )}
                    </span>
                  </span>

                  <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
                    <span className="text-ink/80 inline-flex items-center gap-1.5 font-medium">
                      <Swatch color={meta.color} size="sm" />
                      {meta.label}
                    </span>
                    {poi.rating !== null ? (
                      <>
                        <span aria-hidden="true" className="text-ink/35">
                          ·
                        </span>
                        <span className="font-semibold">
                          ★ {poi.rating.toFixed(1)}
                          {poi.review_count !== null && (
                            <span className="text-ink/65 font-normal">
                              {" "}
                              ({formatReviewCount(poi.review_count)})
                            </span>
                          )}
                        </span>
                      </>
                    ) : (
                      poi.popularity_score !== null && (
                        <>
                          <span aria-hidden="true" className="text-ink/35">
                            ·
                          </span>
                          <span className="text-ink/70">
                            {Math.round(poi.popularity_score * 100)}% popularity
                          </span>
                        </>
                      )
                    )}
                  </span>
                </span>

                {rec && rec.recommendation_reasons.length > 0 && (
                  <span className="text-lagoon line-clamp-1 text-xs font-medium">
                    {rec.recommendation_reasons[0]}
                  </span>
                )}

                <span className="flex flex-wrap items-center justify-between gap-1.5 pt-0.5">
                  <span className="flex flex-wrap gap-1">
                    {poi.interest_tags.slice(0, 2).map((tag) => (
                      <span
                        key={tag}
                        className="bg-ink/10 text-ink/85 rounded-full px-2 py-0.5 text-xs font-medium"
                      >
                        {formatPlaceTag(tag)}
                      </span>
                    ))}
                  </span>
                  <span className="text-ink/65 text-xs whitespace-nowrap">
                    {formatDuration(poi.visit_duration_minutes)}
                  </span>
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function SelectedPlaceCard({ poi, rec }: { poi: POIItem; rec?: POIRecommendationItem }) {
  const meta = POI_CATEGORIES[poi.category];

  return (
    <section
      aria-label={`Details for ${poi.name}`}
      className="rounded-card border-ink/15 bg-ivory border p-4"
    >
      <div className="flex flex-col gap-4 sm:flex-row">
        <PlacePhoto poi={poi} className="h-40 w-full shrink-0 sm:h-36 sm:w-44" />

        <div className="min-w-0 flex-1 space-y-2.5">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span
                className={cn(
                  "rounded-full px-2.5 py-0.5 font-semibold",
                  badgeSurfaces[meta.color],
                )}
              >
                {meta.label}
              </span>
              {rec?.is_top_pick && rec.top_pick_rank !== null ? (
                <span className="bg-lagoon text-ivory rounded-full px-2.5 py-0.5 font-semibold tabular-nums">
                  Top #{rec.top_pick_rank} for you · {Math.round(rec.compatibility_score)}%
                </span>
              ) : rec ? (
                <span className="bg-sky/45 text-ink rounded-full px-2.5 py-0.5 font-semibold tabular-nums">
                  {Math.round(rec.compatibility_score)}% match
                </span>
              ) : null}
              {poi.is_hidden_gem && (
                <span className="bg-sun text-ink rounded-full px-2.5 py-0.5 font-semibold">
                  Hidden gem
                </span>
              )}
              {poi.rating !== null && (
                <span className="font-semibold">
                  ★ {poi.rating.toFixed(1)}
                  {poi.review_count !== null && (
                    <span className="text-ink/70 font-normal">
                      {" "}
                      ({poi.review_count.toLocaleString()} reviews)
                    </span>
                  )}
                </span>
              )}
            </div>

            <h2 className="text-ink text-lg leading-snug font-semibold">{poi.name}</h2>
          </div>

          {rec && rec.recommendation_reasons.length > 0 && (
            <ul
              aria-label="Why this place fits you"
              className="text-lagoon flex flex-wrap gap-x-3 gap-y-1 text-xs font-medium"
            >
              {rec.recommendation_reasons.map((reason) => (
                <li key={reason}>• {reason}</li>
              ))}
            </ul>
          )}

          {poi.description && <p className="text-ink/80 text-sm">{poi.description}</p>}

          <dl className="text-ink/80 flex flex-wrap gap-x-5 gap-y-1 text-xs">
            <div className="flex gap-1">
              <dt className="font-semibold">Typical visit:</dt>
              <dd>~{formatDuration(poi.visit_duration_minutes)}</dd>
            </div>
            <div className="flex gap-1">
              <dt className="font-semibold">Hours:</dt>
              <dd>{poi.opening_hours ?? "Not listed"}</dd>
            </div>
          </dl>

          {poi.interest_tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {poi.interest_tags.map((tag) => (
                <span
                  key={tag}
                  className="border-ink/15 bg-ivory text-ink rounded-full border px-2.5 py-0.5 text-xs font-medium"
                >
                  {formatPlaceTag(tag)}
                </span>
              ))}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex flex-wrap gap-2">
              {poi.google_maps_url && (
                <ExternalLinkButton href={poi.google_maps_url} primary>
                  Google Maps
                </ExternalLinkButton>
              )}
              {poi.wikipedia_url && (
                <ExternalLinkButton href={poi.wikipedia_url} primary={!poi.google_maps_url}>
                  Wikipedia
                </ExternalLinkButton>
              )}
              {poi.website && <ExternalLinkButton href={poi.website}>Website</ExternalLinkButton>}
            </div>
            {poi.image_attribution && (
              <p className="text-ink/60 text-xs">{poi.image_attribution}</p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

function PlacePhoto({ poi, className }: { poi: POIItem; className?: string }) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const meta = POI_CATEGORIES[poi.category];
  const canShowImage = Boolean(poi.image_url) && poi.image_url !== failedUrl;

  if (!canShowImage) {
    return (
      <span
        aria-hidden="true"
        className={cn(
          "rounded-control border-ink/10 flex flex-col items-center justify-center gap-1 border px-2 text-center text-xs font-medium",
          fallbackSurfaces[meta.color],
          className,
        )}
      >
        <Swatch color={meta.color} />
        <span>{meta.label}</span>
      </span>
    );
  }

  return (
    <span
      className={cn(
        "rounded-control border-ink/10 bg-ink/5 block overflow-hidden border",
        className,
      )}
    >
      {/* Pre-resized <=640px WebP files hosted on Supabase Storage; native lazy img avoids host allowlist coupling. */}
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

function ExternalLinkButton({
  href,
  primary = false,
  children,
}: {
  href: string;
  primary?: boolean;
  children: React.ReactNode;
}) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={cn(
        "rounded-control inline-flex min-h-9 items-center gap-1 border px-3 text-xs font-semibold transition-colors",
        primary
          ? "bg-lagoon text-ivory hover:bg-lagoon/90 border-transparent"
          : "border-ink/20 bg-ivory text-ink hover:bg-sky/25",
        focusStyles,
      )}
    >
      {children}
      <span aria-hidden="true">↗</span>
    </a>
  );
}

function BackToCitiesLink() {
  return (
    <Link
      href="/destinations"
      className={cn(
        "text-lagoon inline-flex items-center gap-1.5 text-sm font-semibold hover:underline",
        focusStyles,
      )}
    >
      <span aria-hidden="true">←</span>
      All cities
    </Link>
  );
}

function StatPill({
  label,
  value,
  className,
}: {
  label: string;
  value: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-control border-ink/15 bg-ivory flex items-center gap-2 border px-3 py-2",
        className,
      )}
    >
      <span className="text-ink/70">{label}</span>
      <strong className="text-ink text-sm">{value}</strong>
    </div>
  );
}

function FilterChip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "rounded-control border-ink/20 flex min-h-11 shrink-0 items-center gap-2 border px-3.5 text-sm font-semibold",
        pressed ? "bg-sky border-ink/40" : "bg-ivory hover:bg-sky/25",
        focusStyles,
      )}
    >
      {children}
    </button>
  );
}

function Swatch({ color, size = "md" }: { color: MarkerColor; size?: "sm" | "md" }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "border-ink shrink-0 rounded-full border",
        size === "sm" ? "size-2.5" : "size-3.5",
        swatches[color],
      )}
    />
  );
}
