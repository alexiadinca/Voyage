"use client";

import { useState } from "react";

import { WeatherIcon } from "@/components/weather/WeatherIcon";
import { cn } from "@/lib/cn";
import { CheckIcon } from "@/features/home/icons";

import { choiceBase, choiceState, RadioDot, useRadioKeys } from "./steps";
import { dailyCost, type Suggestion } from "./trip-fit";
import { formatMarineChips, formatSnowChips, weatherCoverageMeta } from "./WeatherPreviewCard";

/** How many suggestions show before "Show more". */
const FIRST_PAGE = 5;

type SuggestionsStepProps = {
  suggestions: Suggestion[];
  value: string | null;
  onChange: (id: string) => void;
  labelledBy: string;
  /** Cities closest to the traveler profile, as on the city step. */
  matchIds: string[];
  days?: number | null;
  travelerCount?: number;
  weatherLoading?: boolean;
  rankingLoading?: boolean;
  modelVersion?: string | null;
  isFallbackRanking?: boolean;
};

/** The cities of the chosen trip type, best fit first, each with the reasons it fits. */
export function SuggestionsStep({
  suggestions,
  value,
  onChange,
  labelledBy,
  matchIds,
  days,
  travelerCount,
  weatherLoading = false,
  rankingLoading = false,
  modelVersion = null,
  isFallbackRanking = false,
}: SuggestionsStepProps) {
  const [showAll, setShowAll] = useState(false);
  const selectedIndex = suggestions.findIndex((s) => s.destination.id === value);
  // A choice further down the list stays visible.
  const shown =
    showAll || selectedIndex >= FIRST_PAGE ? suggestions : suggestions.slice(0, FIRST_PAGE);
  const onKeyDown = useRadioKeys(
    shown.map((s) => s.destination.id),
    value,
    onChange,
  );

  if (suggestions.length === 0) {
    return (
      <p className="text-ink/80 text-[0.9375rem]">
        Voyage has no cities of this kind yet. Go back and choose another kind of trip.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-4" data-model-version={modelVersion ?? undefined}>
      {rankingLoading && (
        <p role="status" className="text-ink/70 text-sm">
          Updating personalized rankings…
        </p>
      )}
      <div
        role="radiogroup"
        aria-labelledby={labelledBy}
        onKeyDown={onKeyDown}
        className="flex flex-col gap-3"
      >
        {shown.map(
          (
            { destination, fitScore, budget, weather, climateSuits, reasons, estimatedCostEur },
            i,
          ) => {
            const selected = destination.id === value;
            const cost = dailyCost(destination);
            const groupTotal =
              estimatedCostEur !== undefined
                ? Math.round(estimatedCostEur)
                : cost !== null && days && travelerCount
                  ? Math.round(cost * days * travelerCount)
                  : null;
            const visibleReasons = (reasons ?? []).filter(
              (reason) =>
                !reason.toLowerCase().includes("indicative trip budget") &&
                !reason.toLowerCase().includes("exceed your stated budget"),
            );
            const meta = weather ? weatherCoverageMeta(weather.coverage) : null;
            const conditionChips = weather
              ? [...formatMarineChips(weather.marine), ...formatSnowChips(weather.snow)]
              : [];
            const weatherChips =
              conditionChips.length > 0
                ? conditionChips
                : weather?.highlights[0]
                  ? [weather.highlights[0]]
                  : [];
            return (
              <button
                key={destination.id}
                type="button"
                role="radio"
                data-option={destination.id}
                aria-checked={selected}
                tabIndex={selected || (selectedIndex === -1 && i === 0) ? 0 : -1}
                onClick={() => onChange(destination.id)}
                className={cn(choiceBase, choiceState(selected), "flex w-full gap-3 p-4 sm:p-5")}
              >
                <span className="pt-1">
                  <RadioDot selected={selected} />
                </span>
                <span className="flex min-w-0 flex-1 flex-col gap-2">
                  <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                    <span className="text-lagoon text-sm font-bold tabular-nums">#{i + 1}</span>
                    <span className={cn("text-lg leading-snug", selected && "font-semibold")}>
                      {destination.city}
                    </span>
                    <span className="text-ink/70 text-sm">{destination.country}</span>
                    <span className="border-ink/15 bg-sky/30 text-ink rounded-full border px-2.5 py-0.5 text-xs font-semibold tabular-nums">
                      {fitScore}/100 fit
                    </span>
                    {i === 0 && (
                      <span className="bg-lagoon text-ivory rounded-full px-2.5 py-0.5 text-xs font-semibold">
                        Best fit
                      </span>
                    )}
                  </span>
                  <span className="flex flex-wrap gap-2">
                    {matchIds.includes(destination.id) && (
                      <Reason tone="good">Matches your traveler profile</Reason>
                    )}
                    {budget === "within" && <Reason tone="good">Fits your budget</Reason>}
                    {budget === "above" && <Reason tone="warn">Above your budget</Reason>}
                    {climateSuits && <Reason tone="good">Weather you like</Reason>}
                  </span>
                  <span className="text-ink/75 flex flex-col gap-1 text-sm">
                    {visibleReasons.length > 0 && <span>{visibleReasons.join(" · ")}.</span>}
                    {weather && meta ? (
                      <span className="flex flex-col gap-1">
                        <span className="flex flex-wrap items-center gap-1.5">
                          <WeatherIcon
                            condition={weather.dominant_condition}
                            className="text-lagoon size-4 shrink-0"
                          />
                          <span
                            className={cn(
                              "border-ink/15 inline-flex items-center rounded-full border px-2 py-0.5 text-[0.7rem] leading-none font-semibold",
                              meta.badgeClass,
                            )}
                          >
                            {meta.compactBadge}
                          </span>
                          <span>{weather.summary_text}</span>
                        </span>
                        {weatherChips.length > 0 && (
                          <span className="flex flex-wrap gap-1.5">
                            {weatherChips.map((chip) => (
                              <span
                                key={chip}
                                className="border-ink/15 bg-aqua/25 text-ink rounded-full border px-2 py-0.5 text-xs font-medium"
                              >
                                {chip}
                              </span>
                            ))}
                          </span>
                        )}
                      </span>
                    ) : (
                      weatherLoading && (
                        <span className="text-ink/60">Checking weather for your dates…</span>
                      )
                    )}
                    {cost !== null && (
                      <span>
                        Affordability: about €{Math.round(cost)}/day per person
                        {groupTotal !== null &&
                          ` (~€${groupTotal.toLocaleString("en-GB")} for ${travelerCount} ${
                            travelerCount === 1 ? "traveler" : "travelers"
                          } over ${days} ${days === 1 ? "day" : "days"})`}
                        .
                      </span>
                    )}
                  </span>
                </span>
              </button>
            );
          },
        )}
      </div>
      {!showAll && shown.length < suggestions.length && (
        <div>
          <button
            type="button"
            onClick={() => setShowAll(true)}
            className="rounded-control text-lagoon hover:bg-sky/30 focus-visible:outline-ink min-h-11 px-3 text-[0.9375rem] font-semibold transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none"
          >
            Show {suggestions.length - shown.length} more{" "}
            {suggestions.length - shown.length === 1 ? "city" : "cities"}
          </button>
        </div>
      )}
      {modelVersion && (
        <p className="text-ink/55 text-xs">
          {isFallbackRanking
            ? "Ranked with Voyage's baseline profile matcher."
            : "Personalized with Voyage destination model"}{" "}
          ({modelVersion}).
        </p>
      )}
    </div>
  );
}

function Reason({ tone, children }: { tone: "good" | "warn"; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        "border-ink/15 text-ink inline-flex items-center gap-1 rounded-full border py-0.5 text-xs font-semibold",
        tone === "good" ? "bg-sage pr-2.5 pl-1.5" : "bg-apricot/70 px-2.5",
      )}
    >
      {tone === "good" && <CheckIcon className="size-3.5" />}
      {children}
    </span>
  );
}
