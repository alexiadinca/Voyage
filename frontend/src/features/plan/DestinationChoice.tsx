"use client";

import { useId, useMemo, useRef, useState } from "react";

import { MapView } from "@/components/map/MapView";
import type { MapMarker, MarkerColor } from "@/components/map/types";
import { cn } from "@/lib/cn";
import { DESTINATION_CATEGORIES } from "@/features/destinations/categories";
import { CheckIcon } from "@/features/home/icons";
import type { Destination } from "@/types/destination";

import { fitsMood, MOODS, pickRandom } from "./destination-match";
import { DiceIcon, MapIcon, SearchIcon } from "./icons";
import { choiceBase, choiceState, RadioDot, useRadioKeys } from "./steps";

const swatches: Record<MarkerColor, string> = {
  lagoon: "bg-lagoon",
  sky: "bg-sky",
  aqua: "bg-aqua",
  sun: "bg-sun",
  sage: "bg-sage",
  apricot: "bg-apricot",
  blush: "bg-blush",
};

const ALL = "all";
const BEST = "best";

const focusRing =
  "focus-visible:outline-ink focus-visible:outline-2 focus-visible:outline-offset-2";

function normalize(text: string) {
  return text
    .trim()
    .toLocaleLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "");
}

function matchesQuery(destination: Destination, query: string) {
  const needle = normalize(query);
  return !needle || normalize(`${destination.city} ${destination.country}`).includes(needle);
}

type DestinationChoiceProps = {
  destinations: Destination[];
  value: string | null;
  onChange: (id: string) => void;
  labelledBy: string;
  /**
   * The cities that fit the traveler best, best first, from their questionnaire and their
   * destination picks. These carry the "Matches your traveler profile" label.
   */
  matchIds: string[];
  /** The traveler's least favorite cities, which "Surprise me" leaves out. */
  avoidIds: string[];
  onSuggestInstead: () => void;
};

/**
 * Every city Voyage plans, in one list. A search, a short "how should it feel" filter and a
 * random pick help narrow it down; the cities closest to the traveler's profile are marked.
 */
export function DestinationChoice({
  destinations,
  value,
  onChange,
  labelledBy,
  matchIds,
  avoidIds,
  onSuggestInstead,
}: DestinationChoiceProps) {
  const searchId = useId();
  const countId = useId();
  const moodLabelId = useId();
  const listRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [mood, setMood] = useState<string>(ALL);
  const [surprise, setSurprise] = useState<string | null>(null);
  const [showMap, setShowMap] = useState(false);

  const sorted = useMemo(
    () => [...destinations].sort((a, b) => a.city.localeCompare(b.city)),
    [destinations],
  );

  const activeMood = MOODS.find((m) => m.id === mood) ?? null;
  const inFilter =
    mood === BEST
      ? matchIds.flatMap((id) => destinations.find((d) => d.id === id) ?? [])
      : activeMood
        ? sorted.filter((d) => fitsMood(d, activeMood))
        : sorted;
  const visible = inFilter.filter((d) => matchesQuery(d, query));
  const selected = destinations.find((d) => d.id === value) ?? null;
  const selectedVisible = visible.some((d) => d.id === value);
  const onKeyDown = useRadioKeys(
    visible.map((d) => d.id),
    value,
    (id) => {
      setSurprise(null);
      onChange(id);
    },
  );

  const filters = [
    { id: ALL, label: "All cities" },
    ...(matchIds.length > 0 ? [{ id: BEST, label: "Best for you" }] : []),
    ...MOODS.map(({ id, label }) => ({ id, label })),
  ];

  function choose(id: string) {
    setSurprise(null);
    onChange(id);
  }

  function surpriseMe() {
    // A least favorite is only drawn when the filter leaves nothing else.
    const ids = visible.map((d) => d.id);
    const wanted = ids.filter((id) => !avoidIds.includes(id));
    const pick = pickRandom(wanted.length > 0 ? wanted : ids, value);
    if (!pick) return;
    onChange(pick);
    setSurprise(pick);
    const option = listRef.current?.querySelector<HTMLElement>(`[data-option="${pick}"]`);
    option?.scrollIntoView({ block: "nearest" });
    option?.focus({ preventScroll: true });
  }

  const markers: MapMarker[] = visible.map((d) => ({
    id: d.id,
    latitude: d.latitude,
    longitude: d.longitude,
    title: d.city,
    subtitle: d.country,
    category: d.primary_category,
  }));

  const surprised = surprise ? destinations.find((d) => d.id === surprise) : null;
  const countText =
    visible.length === sorted.length
      ? `${sorted.length} cities you can plan`
      : visible.length === 1
        ? "1 city fits"
        : `${visible.length} cities fit`;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <label htmlFor={searchId} className="text-ink text-[0.9375rem] font-semibold">
          Search cities
        </label>
        <div className="relative">
          <SearchIcon className="text-ink/55 pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2" />
          <input
            id={searchId}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="City or country"
            autoComplete="off"
            aria-describedby={countId}
            className="rounded-control border-ink/25 bg-ivory text-ink placeholder:text-ink/45 hover:border-ink/45 focus:border-lagoon focus:outline-ink block min-h-12 w-full border pr-4 pl-11 text-base transition-[border-color] duration-150 focus:outline-2 focus:outline-offset-2 motion-reduce:transition-none"
          />
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <p id={moodLabelId} className="text-ink text-[0.9375rem] font-semibold">
          How should it feel?
        </p>
        <div
          role="group"
          aria-labelledby={moodLabelId}
          className="-m-1 flex gap-2 overflow-x-auto p-1 sm:flex-wrap sm:overflow-visible"
        >
          {filters.map((filter) => {
            const pressed = mood === filter.id;
            return (
              <button
                key={filter.id}
                type="button"
                aria-pressed={pressed}
                onClick={() => {
                  setMood(filter.id);
                  setSurprise(null);
                }}
                className={cn(
                  "inline-flex min-h-10 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-sm font-semibold whitespace-nowrap transition-colors duration-150 motion-reduce:transition-none",
                  focusRing,
                  pressed
                    ? "border-lagoon bg-lagoon text-ivory"
                    : "border-ink/20 bg-ivory text-ink hover:border-lagoon/60 hover:bg-sky/20",
                )}
              >
                {filter.id === BEST && (
                  <span
                    aria-hidden="true"
                    className={cn(
                      "size-2 rounded-full",
                      pressed ? "bg-sage" : "bg-sage border-ink/20 border",
                    )}
                  />
                )}
                {filter.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p id={countId} role="status" className="text-ink/75 text-sm">
          {surprised
            ? `Surprise pick: ${surprised.city}, ${surprised.country}.`
            : `${countText}${selected && !selectedVisible ? `. Selected: ${selected.city}.` : "."}`}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowMap((open) => !open)}
            aria-expanded={showMap}
            className={cn(
              "rounded-control border-ink/20 text-ink hover:border-lagoon/60 hover:bg-sky/25 inline-flex min-h-11 items-center gap-2 border px-4 text-[0.9375rem] font-semibold transition-colors duration-150 motion-reduce:transition-none",
              focusRing,
            )}
          >
            <MapIcon className="size-5" />
            {showMap ? "Hide map" : "Show on map"}
          </button>
          <button
            type="button"
            onClick={surpriseMe}
            disabled={visible.length === 0}
            className={cn(
              "rounded-control border-ink/20 text-ink hover:border-lagoon/60 hover:bg-sky/25 inline-flex min-h-11 items-center gap-2 border px-4 text-[0.9375rem] font-semibold transition-colors duration-150 disabled:pointer-events-none disabled:opacity-50 motion-reduce:transition-none",
              focusRing,
            )}
          >
            <DiceIcon className="size-5" />
            Surprise me
          </button>
        </div>
      </div>

      {showMap && visible.length > 0 && (
        <MapView
          label="Map of the cities in the list"
          markers={markers}
          categories={DESTINATION_CATEGORIES}
          selectedId={value}
          onSelect={(id) => id && choose(id)}
          className="h-72 sm:h-80"
        />
      )}

      {visible.length === 0 ? (
        <div className="rounded-control border-ink/15 bg-sky/15 flex flex-col items-start gap-3 border px-4 py-4">
          <p className="text-ink text-[0.9375rem]">
            {query.trim()
              ? `No city ${mood === ALL ? "Voyage plans" : "with this feeling"} matches “${query.trim()}”. Check the spelling or try another feeling.`
              : "No city fits this feeling yet. Try another one."}{" "}
            Voyage can also suggest a city for the kind of trip you want.
          </p>
          <button
            type="button"
            onClick={onSuggestInstead}
            className={cn(
              "text-lagoon rounded-control -mx-1 min-h-11 px-1 font-semibold underline underline-offset-4",
              focusRing,
            )}
          >
            Help me choose instead
          </button>
        </div>
      ) : (
        <div
          ref={listRef}
          role="radiogroup"
          aria-labelledby={labelledBy}
          onKeyDown={onKeyDown}
          className="border-ink/12 -mx-1 flex max-h-[26rem] flex-col gap-2 overflow-y-auto overscroll-contain border-y px-1 py-3"
        >
          {visible.map((destination, i) => {
            const isSelected = destination.id === value;
            const isMatch = matchIds.includes(destination.id);
            const category = DESTINATION_CATEGORIES[destination.primary_category];
            return (
              <button
                key={destination.id}
                type="button"
                role="radio"
                data-option={destination.id}
                aria-checked={isSelected}
                tabIndex={isSelected || (!selectedVisible && i === 0) ? 0 : -1}
                onClick={() => choose(destination.id)}
                className={cn(
                  choiceBase,
                  choiceState(isSelected),
                  "flex min-h-14 w-full shrink-0 items-center gap-3 px-4 py-2.5",
                )}
              >
                <RadioDot selected={isSelected} />
                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className={cn("text-base", isSelected && "font-semibold")}>
                      {destination.city}
                    </span>
                    {isMatch && (
                      <span className="border-ink/15 bg-sage text-ink inline-flex items-center gap-1 rounded-full border py-0.5 pr-2.5 pl-1.5 text-xs font-semibold">
                        <CheckIcon className="size-3.5" />
                        Matches your traveler profile
                      </span>
                    )}
                  </span>
                  <span className="text-ink/70 text-sm">{destination.country}</span>
                </span>
                {category && (
                  <span className="text-ink/75 hidden shrink-0 items-center gap-1.5 text-sm sm:inline-flex">
                    <span
                      aria-hidden="true"
                      className={cn(
                        "border-ink/20 size-2.5 rounded-full border",
                        swatches[category.color],
                      )}
                    />
                    {category.label}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
