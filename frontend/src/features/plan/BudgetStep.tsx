"use client";

import { cn } from "@/lib/cn";

import { choiceBase, choiceState, RadioDot, useRadioKeys } from "./steps";
import {
  BUDGET_AXIS_MAX,
  BUDGET_TIERS,
  budgetTier,
  formatEstimate,
  formatTierRange,
  type BudgetTier,
} from "./trip-plan";

type BudgetStepProps = {
  value: BudgetTier | null;
  onChange: (value: BudgetTier) => void;
  labelledBy: string;
  travelerCount: number;
  /** The tier that matches the comfort level in the traveler's profile, if known. */
  suggested: BudgetTier | null;
  /** The tier a typical day in the chosen city falls in, when the city is known. */
  typical?: { tier: BudgetTier; city: string } | null;
};

/** One answer, like a quiz question. The axis below shows where the chosen range sits. */
export function BudgetStep({
  value,
  onChange,
  labelledBy,
  travelerCount,
  suggested,
  typical = null,
}: BudgetStepProps) {
  const onKeyDown = useRadioKeys(
    BUDGET_TIERS.map((t) => t.id),
    value,
    onChange,
  );

  return (
    <div className="flex flex-col gap-6">
      <div
        role="radiogroup"
        aria-labelledby={labelledBy}
        aria-required="true"
        onKeyDown={onKeyDown}
        className="flex flex-col gap-3"
      >
        {BUDGET_TIERS.map(({ id, label, body }, i) => {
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
              className={cn(
                choiceBase,
                choiceState(selected),
                "flex w-full items-start gap-3 px-4 py-3.5",
              )}
            >
              <span className="pt-0.5">
                <RadioDot selected={selected} />
              </span>
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className={cn("text-base", selected && "font-semibold")}>{label}</span>
                  <span className="text-lagoon text-[0.9375rem] font-semibold tabular-nums">
                    {formatTierRange(id)}
                    <span className="text-ink/70 font-normal"> per person a day</span>
                  </span>
                  {typical?.tier === id && (
                    <span className="border-ink/15 bg-sky/60 text-ink inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold">
                      Typical for {typical.city}
                    </span>
                  )}
                  {suggested === id && (
                    <span className="border-ink/15 bg-sage text-ink inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold">
                      Matches your profile
                    </span>
                  )}
                </span>
                <span className="text-ink/75 text-sm leading-relaxed">{body}</span>
              </span>
            </button>
          );
        })}
      </div>

      <BudgetAxis tier={value} />

      <p role="status" className="text-ink/80 text-[0.9375rem]">
        {value
          ? travelerCount > 1
            ? `For ${travelerCount} travelers that is ${formatEstimate(groupPerDay(value, travelerCount))} a day for the group.`
            : `That is ${formatEstimate(groupPerDay(value, 1))} a day.`
          : "Choose a budget to continue."}
      </p>
    </div>
  );
}

function groupPerDay(id: BudgetTier, travelers: number) {
  const tier = budgetTier(id);
  return { min: tier.min * travelers, max: tier.max === null ? null : tier.max * travelers };
}

const TICKS = [0, 100, 200, 300, 400];

const toPercent = (amount: number) => `${Math.min(100, (amount / BUDGET_AXIS_MAX) * 100)}%`;

/**
 * A scale of daily spending with the chosen range drawn as a band between two points.
 * Decorative: the same range is written out in the chosen answer.
 */
function BudgetAxis({ tier }: { tier: BudgetTier | null }) {
  const range = tier ? budgetTier(tier) : null;
  const open = range?.max === null;

  return (
    <div aria-hidden="true" className="px-3 pt-9 pb-1">
      <div className="relative h-2">
        <div className="bg-ink/10 absolute inset-0 rounded-full" />
        {range && (
          <>
            <div
              className={cn(
                "bg-sky absolute inset-y-0 transition-[left,right] duration-200 ease-out motion-reduce:transition-none",
                open ? "rounded-l-full" : "rounded-full",
              )}
              style={{
                left: toPercent(range.min),
                right: open ? "0%" : `calc(100% - ${toPercent(range.max!)})`,
              }}
            />
            <AxisPoint at={range.min} label={`€${range.min}`} />
            {open ? (
              <span className="text-lagoon absolute -top-8 right-0 text-sm font-semibold">
                and up
              </span>
            ) : (
              <AxisPoint at={range.max!} label={`€${range.max}`} />
            )}
          </>
        )}
      </div>
      <div className="text-ink/60 relative mt-3 h-5 text-xs tabular-nums">
        {TICKS.map((tick) => (
          <span key={tick} className="absolute -translate-x-1/2" style={{ left: toPercent(tick) }}>
            {tick === 400 ? "€400+" : `€${tick}`}
          </span>
        ))}
      </div>
    </div>
  );
}

function AxisPoint({ at, label }: { at: number; label: string }) {
  return (
    <span
      className="absolute top-1/2 transition-[left] duration-200 ease-out motion-reduce:transition-none"
      style={{ left: toPercent(at) }}
    >
      <span className="bg-lagoon ring-ivory absolute top-0 left-0 size-4 -translate-x-1/2 -translate-y-1/2 rounded-full ring-4" />
      <span className="text-lagoon absolute -top-8 left-0 -translate-x-1/2 text-sm font-semibold whitespace-nowrap tabular-nums">
        {label}
      </span>
    </span>
  );
}
