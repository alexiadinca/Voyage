"use client";

import { useId, useMemo, useState, type ComponentType, type ReactNode } from "react";

import type { MarkerColor } from "@/components/map/types";
import { cn } from "@/lib/cn";
import { DESTINATION_CATEGORIES } from "@/features/destinations/categories";
import { CheckIcon, PinIcon, SparkIcon } from "@/features/home/icons";
import type { Destination } from "@/types/destination";

import { CityIcon, MountainIcon, SearchIcon, SeasideIcon } from "./icons";
import { TRIP_TYPES, type StartingPoint, type TripType } from "./trip-plan";

/* ----------------------------------------------------------------- shared */

export const choiceBase =
  "rounded-control text-ink focus-visible:outline-ink border text-left transition-[background-color,border-color] duration-150 ease-out focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none";

export const choiceState = (selected: boolean) =>
  selected
    ? "border-lagoon bg-sky/35"
    : "border-ink/18 bg-ivory hover:border-lagoon/60 hover:bg-sky/15";

/** The round marker the onboarding questions use, so a choice looks the same everywhere. */
export function RadioDot({ selected }: { selected: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-5 shrink-0 items-center justify-center rounded-full border-2",
        selected ? "border-lagoon bg-lagoon" : "border-ink/40 bg-ivory",
      )}
    >
      {selected && <span className="bg-ivory size-2 rounded-full" />}
    </span>
  );
}

/**
 * Arrow keys move the choice between the options of a radio group, as in a native one.
 * Each option is a button with role="radio"; only the chosen one (or the first) is tabbable.
 */
export function useRadioKeys<T extends string>(
  ids: T[],
  value: T | null,
  onChange: (id: T) => void,
) {
  return (event: React.KeyboardEvent<HTMLElement>) => {
    const keys: Record<string, number> = {
      ArrowDown: 1,
      ArrowRight: 1,
      ArrowUp: -1,
      ArrowLeft: -1,
    };
    const step = keys[event.key];
    if (!step || ids.length === 0) return;
    event.preventDefault();
    const current = value ? ids.indexOf(value) : -1;
    const next = ids[(current + step + ids.length) % ids.length];
    onChange(next);
    event.currentTarget.querySelector<HTMLElement>(`[data-option="${next}"]`)?.focus();
  };
}

type StepProps = { headingId: string; heading: ReactNode; hint?: ReactNode; children: ReactNode };

/** A step's heading and hint. The heading receives focus when the step opens. */
export function StepFrame({ headingId, heading, hint, children }: StepProps) {
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-6">
      <div className="flex flex-col gap-1.5">
        <h2
          id={headingId}
          tabIndex={-1}
          className="text-ink text-lg leading-snug font-semibold outline-none sm:text-[1.25rem]"
        >
          {heading}
        </h2>
        {hint && <p className="text-ink/75 text-[0.9375rem]">{hint}</p>}
      </div>
      {children}
    </section>
  );
}

/* -------------------------------------------------------- starting point */

const STARTING_POINTS: {
  id: StartingPoint;
  title: string;
  body: string;
  icon: ComponentType<{ className?: string }>;
  tone: string;
}[] = [
  {
    id: "known",
    title: "I know where I want to go",
    body: "Choose one of the cities Voyage can plan, and your itinerary follows your travel profile.",
    icon: PinIcon,
    tone: "bg-apricot",
  },
  {
    id: "suggest",
    title: "Help me choose",
    body: "Pick the kind of trip you want. Voyage suggests the cities that fit you best.",
    icon: SparkIcon,
    tone: "bg-blush",
  },
];

export function StartingPointChoice({
  value,
  onChange,
  labelledBy,
}: {
  value: StartingPoint | null;
  onChange: (value: StartingPoint) => void;
  labelledBy: string;
}) {
  const onKeyDown = useRadioKeys(
    STARTING_POINTS.map((p) => p.id),
    value,
    onChange,
  );

  return (
    <div
      role="radiogroup"
      aria-labelledby={labelledBy}
      onKeyDown={onKeyDown}
      className="grid gap-4 sm:grid-cols-2"
    >
      {STARTING_POINTS.map(({ id, title, body, icon: Icon, tone }, i) => {
        const selected = value === id;
        return (
          <button
            key={id}
            type="button"
            role="radio"
            data-option={id}
            aria-checked={selected}
            tabIndex={selected || (value === null && i === 0) ? 0 : -1}
            onClick={() => onChange(id)}
            className={cn(choiceBase, choiceState(selected), "flex flex-col gap-4 p-5 sm:p-6")}
          >
            <span className="flex w-full items-start justify-between gap-3">
              <span
                className={cn(
                  "text-lagoon flex size-12 shrink-0 items-center justify-center rounded-full",
                  tone,
                )}
              >
                <Icon className="size-6" />
              </span>
              <RadioDot selected={selected} />
            </span>
            <span className="flex flex-col gap-1.5">
              <span className="text-lg leading-snug font-semibold">{title}</span>
              <span className="text-ink/75 text-[0.9375rem] leading-relaxed">{body}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------- destination */

const swatches: Record<MarkerColor, string> = {
  lagoon: "bg-lagoon",
  sky: "bg-sky",
  aqua: "bg-aqua",
  sun: "bg-sun",
  sage: "bg-sage",
  apricot: "bg-apricot",
  blush: "bg-blush",
};

function matches(destination: Destination, query: string) {
  const needle = query
    .trim()
    .toLocaleLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "");
  if (!needle) return true;
  const haystack = `${destination.city} ${destination.country}`
    .toLocaleLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "");
  return haystack.includes(needle);
}

export function DestinationChoice({
  destinations,
  value,
  onChange,
  labelledBy,
  onSuggestInstead,
}: {
  destinations: Destination[];
  value: string | null;
  onChange: (id: string) => void;
  labelledBy: string;
  onSuggestInstead: () => void;
}) {
  const searchId = useId();
  const countId = useId();
  const [query, setQuery] = useState("");

  const sorted = useMemo(
    () => [...destinations].sort((a, b) => a.city.localeCompare(b.city)),
    [destinations],
  );
  const visible = sorted.filter((d) => matches(d, query));
  const selected = destinations.find((d) => d.id === value) ?? null;
  const onKeyDown = useRadioKeys(
    visible.map((d) => d.id),
    value,
    onChange,
  );
  const selectedVisible = visible.some((d) => d.id === value);

  return (
    <div className="flex flex-col gap-4">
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
        <p id={countId} role="status" className="text-ink/70 text-sm">
          {visible.length === sorted.length
            ? `${sorted.length} cities you can plan`
            : visible.length === 1
              ? "1 city matches"
              : `${visible.length} cities match`}
          {selected && !selectedVisible && `. Selected: ${selected.city}.`}
        </p>
      </div>

      {visible.length === 0 ? (
        <div className="rounded-control border-ink/15 bg-sky/15 flex flex-col items-start gap-3 border px-4 py-4">
          <p className="text-ink text-[0.9375rem]">
            No city Voyage plans matches &ldquo;{query.trim()}&rdquo;. Check the spelling, or let
            Voyage suggest a city for the kind of trip you want.
          </p>
          <button
            type="button"
            onClick={onSuggestInstead}
            className="text-lagoon focus-visible:outline-ink rounded-control -mx-1 min-h-11 px-1 font-semibold underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            Help me choose instead
          </button>
        </div>
      ) : (
        <div
          role="radiogroup"
          aria-labelledby={labelledBy}
          onKeyDown={onKeyDown}
          className="border-ink/12 -mx-1 flex max-h-[26rem] flex-col gap-2 overflow-y-auto overscroll-contain border-y px-1 py-3"
        >
          {visible.map((destination, i) => {
            const isSelected = destination.id === value;
            const category = DESTINATION_CATEGORIES[destination.primary_category];
            return (
              <button
                key={destination.id}
                type="button"
                role="radio"
                data-option={destination.id}
                aria-checked={isSelected}
                tabIndex={isSelected || (!selectedVisible && i === 0) ? 0 : -1}
                onClick={() => onChange(destination.id)}
                className={cn(
                  choiceBase,
                  choiceState(isSelected),
                  "flex min-h-14 w-full items-center gap-3 px-4 py-2.5",
                )}
              >
                <RadioDot selected={isSelected} />
                <span className="flex min-w-0 flex-1 flex-col sm:flex-row sm:items-baseline sm:gap-2">
                  <span className={cn("text-base", isSelected && "font-semibold")}>
                    {destination.city}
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

/* ---------------------------------------------------------------- trip type */

const TRIP_TYPE_ICONS: Record<TripType, ComponentType<{ className?: string }>> = {
  mountain_ski: MountainIcon,
  beach_seaside: SeasideIcon,
  city_break_cultural: CityIcon,
};

/** The icon disc takes the category's map color, so a trip type looks the same on the map. */
const TRIP_TYPE_DISCS: Record<TripType, string> = {
  mountain_ski: "bg-sky text-lagoon",
  beach_seaside: "bg-sun text-lagoon",
  city_break_cultural: "bg-lagoon text-ivory",
};

export function TripTypeChoice({
  value,
  onChange,
  labelledBy,
  cityCounts,
}: {
  value: TripType | null;
  onChange: (value: TripType) => void;
  labelledBy: string;
  cityCounts: Partial<Record<TripType, number>>;
}) {
  const onKeyDown = useRadioKeys(
    TRIP_TYPES.map((t) => t.id),
    value,
    onChange,
  );

  return (
    <div
      role="radiogroup"
      aria-labelledby={labelledBy}
      onKeyDown={onKeyDown}
      className="grid gap-4 sm:grid-cols-3"
    >
      {TRIP_TYPES.map(({ id, label, description }, i) => {
        const selected = value === id;
        const Icon = TRIP_TYPE_ICONS[id];
        const count = cityCounts[id];
        return (
          <button
            key={id}
            type="button"
            role="radio"
            data-option={id}
            aria-checked={selected}
            tabIndex={selected || (value === null && i === 0) ? 0 : -1}
            onClick={() => onChange(id)}
            className={cn(
              choiceBase,
              choiceState(selected),
              "flex gap-4 p-5 max-sm:items-start sm:flex-col",
            )}
          >
            <span className="flex items-start justify-between gap-3 sm:w-full">
              <span
                className={cn(
                  "flex size-14 shrink-0 items-center justify-center rounded-full",
                  TRIP_TYPE_DISCS[id],
                )}
              >
                <Icon className="size-8" />
              </span>
              <span
                aria-hidden="true"
                className={cn(
                  "hidden size-6 items-center justify-center rounded-full sm:flex",
                  selected ? "bg-lagoon text-ivory" : "border-ink/25 border",
                )}
              >
                {selected && <CheckIcon className="size-4" />}
              </span>
            </span>
            <span className="flex flex-col gap-1">
              <span className="text-lg leading-snug font-semibold">{label}</span>
              <span className="text-ink/75 text-[0.9375rem] leading-relaxed">{description}</span>
              {count !== undefined && (
                <span className="text-lagoon mt-1 text-sm font-semibold">
                  {count === 1 ? "1 city" : `${count} cities`}
                </span>
              )}
            </span>
          </button>
        );
      })}
    </div>
  );
}
