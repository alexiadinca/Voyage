"use client";

import { type ComponentType, type ReactNode } from "react";

import { ButtonLink } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { CheckIcon, PinIcon, SparkIcon } from "@/features/home/icons";

import { CityIcon, MountainIcon, SeasideIcon } from "./icons";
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
  suggestDisabled = false,
  placeTagsHref = "/profile/place-tags?next=%2Fplan",
}: {
  value: StartingPoint | null;
  onChange: (value: StartingPoint) => void;
  labelledBy: string;
  suggestDisabled?: boolean;
  placeTagsHref?: string;
}) {
  const enabledIds = STARTING_POINTS.filter((p) => !(p.id === "suggest" && suggestDisabled)).map(
    (p) => p.id,
  );
  const onKeyDown = useRadioKeys(enabledIds, value, onChange);

  return (
    <div
      role="radiogroup"
      aria-labelledby={labelledBy}
      onKeyDown={onKeyDown}
      className="grid gap-4 sm:grid-cols-2"
    >
      {STARTING_POINTS.map(({ id, title, body, icon: Icon, tone }, i) => {
        const disabled = id === "suggest" && suggestDisabled;
        const selected = !disabled && value === id;

        if (disabled) {
          return (
            <div
              key={id}
              data-option={id}
              aria-disabled="true"
              className="rounded-control border-ink/15 bg-ink/[0.03] text-ink/70 flex flex-col justify-between gap-4 border border-dashed p-5 text-left sm:p-6"
            >
              <div className="flex flex-col gap-4">
                <span className="flex w-full items-start justify-between gap-3">
                  <span
                    className={cn(
                      "text-lagoon/60 flex size-12 shrink-0 items-center justify-center rounded-full opacity-75",
                      tone,
                    )}
                  >
                    <Icon className="size-6" />
                  </span>
                  <span className="bg-sun/55 text-ink rounded-full px-2.5 py-1 text-xs font-semibold">
                    Place tags required
                  </span>
                </span>
                <span className="flex flex-col gap-1.5">
                  <span className="text-ink/75 text-lg leading-snug font-semibold">{title}</span>
                  <span className="text-ink/70 text-[0.9375rem] leading-relaxed">
                    Complete your place tags (at least 3) so Voyage can personalize recommendations
                    and help you choose.
                  </span>
                </span>
              </div>
              <div className="pt-1">
                <ButtonLink href={placeTagsHref} size="md" variant="primary">
                  Complete place tags
                </ButtonLink>
              </div>
            </div>
          );
        }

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
