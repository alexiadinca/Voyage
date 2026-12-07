"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { MapView } from "@/components/map/MapView";
import type { MapBounds, MapMarker, MarkerColor } from "@/components/map/types";
import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import { fetchDestinations } from "@/lib/destinations/api";
import type { Destination, DestinationCategory } from "@/types/destination";

import { DESTINATION_CATEGORIES } from "./categories";

type Catalog =
  { status: "loading" } | { status: "error" } | { status: "ready"; items: Destination[] };

type Filter = DestinationCategory | "all";

// Written out in full so Tailwind can find the class names.
const swatches: Record<MarkerColor, string> = {
  lagoon: "bg-lagoon",
  sky: "bg-sky",
  aqua: "bg-aqua",
  sun: "bg-sun",
  sage: "bg-sage",
  apricot: "bg-apricot",
  blush: "bg-blush",
};

// Most cities are in Europe, so the full catalog opens there. Zooming out shows the rest.
const EUROPE: MapBounds = [
  [35, -11],
  [61, 32],
];

// On wide screens the map and the list fill what is left under the header and the filters.
const PANEL_HEIGHT = "lg:h-[calc(100dvh-13rem)] lg:min-h-[34rem]";

const focusStyles =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

function toMarker(destination: Destination): MapMarker {
  return {
    id: destination.slug,
    latitude: destination.latitude,
    longitude: destination.longitude,
    title: destination.city,
    category: destination.primary_category,
    subtitle: destination.country,
    description: destination.description,
    link: { href: `/destinations/${destination.slug}`, label: "Explore places" },
  };
}

/** Every supported city on a map, with a list that stays in step with it. */
export function DestinationsExplorer() {
  const [catalog, setCatalog] = useState<Catalog>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const mapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchDestinations(controller.signal)
      .then((items) => setCatalog({ status: "ready", items }))
      .catch(() => {
        if (!controller.signal.aborted) setCatalog({ status: "error" });
      });
    return () => controller.abort();
  }, [attempt]);

  const items = useMemo(() => (catalog.status === "ready" ? catalog.items : []), [catalog]);
  const visible = useMemo(
    () =>
      items
        .filter((item) => filter === "all" || item.primary_category === filter)
        .sort((a, b) => a.city.localeCompare(b.city)),
    [items, filter],
  );
  const markers = useMemo(() => visible.map(toMarker), [visible]);
  const selectedCity = useMemo(
    () => visible.find((city) => city.slug === selectedId) ?? null,
    [visible, selectedId],
  );

  function retry() {
    setCatalog({ status: "loading" });
    setAttempt((count) => count + 1);
  }

  function choose(next: Filter) {
    setFilter(next);
    setSelectedId(null);
  }

  // On narrow screens the list sits under the map, so bring the map back into view.
  function chooseFromList(id: string) {
    setSelectedId(id);
    mapRef.current?.scrollIntoView?.({ block: "nearest" });
  }

  if (catalog.status === "loading") {
    return (
      <p role="status" className="text-ink/75 py-16 text-center">
        Loading cities…
      </p>
    );
  }

  if (catalog.status === "error") {
    return (
      <div className="flex max-w-prose flex-col items-start gap-4">
        <StatusMessage tone="error">
          We could not load the cities. Check your connection and try again.
        </StatusMessage>
        <Button onClick={retry}>Try again</Button>
      </div>
    );
  }

  if (items.length === 0) {
    return <StatusMessage tone="info">There are no cities to show yet.</StatusMessage>;
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-4">
        {/* One scrollable row on phones, so the filters do not push the map down. */}
        <div
          role="group"
          aria-label="Filter by category"
          className="-m-1 flex gap-2 overflow-x-auto p-1 sm:flex-wrap"
        >
          <FilterButton pressed={filter === "all"} onClick={() => choose("all")}>
            All cities
          </FilterButton>
          {Object.entries(DESTINATION_CATEGORIES).map(([key, category]) => (
            <FilterButton
              key={key}
              pressed={filter === key}
              onClick={() => choose(key as DestinationCategory)}
            >
              <Swatch color={category.color} />
              {category.label}
            </FilterButton>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 sm:ml-auto">
          {selectedCity && (
            <Link
              href={`/destinations/${selectedCity.slug}`}
              className={cn(
                "rounded-control bg-lagoon text-ivory hover:bg-lagoon/90 inline-flex min-h-9 items-center gap-1.5 px-3.5 text-sm font-semibold",
                focusStyles,
              )}
            >
              Explore {selectedCity.city} places
              <span aria-hidden="true">→</span>
            </Link>
          )}
          {selectedCity && (
            <Link
              href={`/plan?destination=${encodeURIComponent(selectedCity.slug)}`}
              className={cn(
                "rounded-control bg-sky text-ink hover:bg-sky/85 inline-flex min-h-9 items-center px-3.5 text-sm font-semibold",
                focusStyles,
              )}
            >
              Plan a trip here
            </Link>
          )}
          <p role="status" className="text-ink/75">
            {visible.length === 1 ? "1 city" : `${visible.length} cities`}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[16rem_1fr]">
        <div ref={mapRef} className="scroll-mt-20 lg:order-2 lg:scroll-mt-24">
          <MapView
            label="Map of supported cities"
            markers={markers}
            categories={DESTINATION_CATEGORIES}
            focus={filter === "all" ? EUROPE : undefined}
            selectedId={selectedId}
            onSelect={setSelectedId}
            className={cn("h-[75dvh] min-h-96", PANEL_HEIGHT)}
          />
        </div>
        <CityList cities={visible} selectedId={selectedId} onSelect={chooseFromList} />
      </div>
    </div>
  );
}

function CityList({
  cities,
  selectedId,
  onSelect,
}: {
  cities: Destination[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const listRef = useRef<HTMLUListElement>(null);

  // A city picked on the map is scrolled into view inside the list, without moving the page.
  useEffect(() => {
    const list = listRef.current;
    const item = list?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!list || !item) return;
    const above = item.offsetTop < list.scrollTop;
    const below = item.offsetTop + item.offsetHeight > list.scrollTop + list.clientHeight;
    if (above || below) list.scrollTop = item.offsetTop - list.clientHeight / 3;
  }, [selectedId]);

  return (
    <ul
      ref={listRef}
      aria-label="Cities"
      className={cn(
        "rounded-card border-ink/10 bg-ivory relative max-h-96 overflow-y-auto border p-2 lg:order-1 lg:max-h-none",
        PANEL_HEIGHT,
      )}
    >
      {cities.map((city) => {
        const category = DESTINATION_CATEGORIES[city.primary_category];
        const selected = city.slug === selectedId;
        return (
          <li key={city.slug}>
            <button
              type="button"
              aria-pressed={selected}
              onClick={() => onSelect(city.slug)}
              className={cn(
                "rounded-control flex w-full items-center gap-3 px-3 py-2.5 text-left",
                selected ? "bg-sky/60" : "hover:bg-sky/25",
                focusStyles,
              )}
            >
              <Swatch color={category.color} />
              <span>
                <span className="block font-semibold">{city.city}</span>
                <span className="text-ink/75 block text-sm">
                  {city.country}
                  <span className="sr-only">, {category.label}</span>
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function FilterButton({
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
        "rounded-control border-ink/20 flex min-h-11 shrink-0 items-center gap-2 border px-4 text-[0.9375rem] font-semibold",
        pressed ? "bg-sky border-ink/40" : "bg-ivory hover:bg-sky/25",
        focusStyles,
      )}
    >
      {children}
    </button>
  );
}

function Swatch({ color }: { color: MarkerColor }) {
  return (
    <span
      aria-hidden="true"
      className={cn("border-ink size-3.5 shrink-0 rounded-full border", swatches[color])}
    />
  );
}
