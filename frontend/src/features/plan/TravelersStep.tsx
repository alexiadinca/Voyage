"use client";

import { useId } from "react";

import { cn } from "@/lib/cn";

import { choiceBase, choiceState, RadioDot, useRadioKeys } from "./steps";
import {
  asksAboutChildren,
  GROUP_OPTIONS,
  MAX_TRAVELERS,
  type TravelGroup,
  type Travelers,
} from "./trip-plan";

type TravelersStepProps = {
  value: Travelers;
  onChange: (value: Travelers) => void;
};

/**
 * How many people travel, who they are and whether children come. Questions appear only
 * when they matter: nothing more for one traveler, no children question for a couple.
 */
export function TravelersStep({ value, onChange }: TravelersStepProps) {
  const countLabelId = useId();
  const groupLabelId = useId();
  const kidsLabelId = useId();
  const childCountLabelId = useId();

  function setCount(count: number) {
    const next: Travelers = { ...value, count };
    // A couple is two people; a different number needs a new answer.
    if (value.group === "couple" && count !== 2) next.group = null;
    if (count === 1) {
      next.group = null;
      next.withChildren = null;
      next.children = 0;
    }
    // At least one adult travels.
    else if (next.children > count - 1) next.children = count - 1;
    onChange(next);
  }

  function setGroup(group: Exclude<TravelGroup, "solo">) {
    if (group === "couple") {
      onChange({ count: 2, group, withChildren: false, children: 0 });
      return;
    }
    onChange({
      ...value,
      group,
      withChildren: value.group === "couple" ? null : value.withChildren,
    });
  }

  function setWithChildren(withChildren: boolean) {
    onChange({ ...value, withChildren, children: withChildren ? Math.max(1, value.children) : 0 });
  }

  const groupKeys = useRadioKeys(
    GROUP_OPTIONS.map((g) => g.id),
    value.group === "solo" ? null : value.group,
    setGroup,
  );
  const kidsKeys = useRadioKeys<"yes" | "no">(
    ["yes", "no"],
    value.withChildren === null ? null : value.withChildren ? "yes" : "no",
    (answer) => setWithChildren(answer === "yes"),
  );

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <h3 id={countLabelId} className="text-ink text-base font-semibold">
          How many people are travelling, including you?
        </h3>
        <Stepper
          labelledBy={countLabelId}
          value={value.count}
          min={1}
          max={MAX_TRAVELERS}
          onChange={setCount}
          unit={(n) => (n === 1 ? "traveler" : "travelers")}
          decreaseLabel="One traveler fewer"
          increaseLabel="One traveler more"
        />
        {value.count === 1 && (
          <p className="text-ink/75 text-[0.9375rem]">
            Travelling alone. Voyage paces each day for one person.
          </p>
        )}
      </div>

      {value.count > 1 && (
        <div className="flex flex-col gap-3">
          <h3 id={groupLabelId} className="text-ink text-base font-semibold">
            Who is going?
          </h3>
          <div
            role="radiogroup"
            aria-labelledby={groupLabelId}
            onKeyDown={groupKeys}
            className="grid gap-3 sm:grid-cols-3"
          >
            {GROUP_OPTIONS.map(({ id, label, body }, i) => {
              const selected = value.group === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  data-option={id}
                  aria-checked={selected}
                  tabIndex={selected || (value.group === null && i === 0) ? 0 : -1}
                  onClick={() => setGroup(id)}
                  className={cn(choiceBase, choiceState(selected), "flex gap-3 p-4")}
                >
                  <span className="pt-0.5">
                    <RadioDot selected={selected} />
                  </span>
                  <span className="flex flex-col gap-1">
                    <span className={cn("text-base", selected && "font-semibold")}>{label}</span>
                    <span className="text-ink/75 text-sm leading-relaxed">
                      {id === "couple" && value.count !== 2 ? "Sets the group to two." : body}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {asksAboutChildren(value) && (
        <div className="flex flex-col gap-3">
          <h3 id={kidsLabelId} className="text-ink text-base font-semibold">
            Are any children coming?
          </h3>
          <div
            role="radiogroup"
            aria-labelledby={kidsLabelId}
            onKeyDown={kidsKeys}
            className="flex flex-wrap gap-3"
          >
            {(
              [
                ["yes", "Yes"],
                ["no", "No, only adults"],
              ] as const
            ).map(([id, label], i) => {
              const selected = value.withChildren !== null && value.withChildren === (id === "yes");
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  data-option={id}
                  aria-checked={selected}
                  tabIndex={selected || (value.withChildren === null && i === 0) ? 0 : -1}
                  onClick={() => setWithChildren(id === "yes")}
                  className={cn(
                    choiceBase,
                    choiceState(selected),
                    "flex min-h-12 items-center gap-3 px-4",
                  )}
                >
                  <RadioDot selected={selected} />
                  <span className={cn("text-[0.9375rem]", selected && "font-semibold")}>
                    {label}
                  </span>
                </button>
              );
            })}
          </div>

          {value.withChildren && (
            <div className="border-sky bg-sky/15 rounded-control mt-2 flex flex-col gap-3 border p-4">
              <h4 id={childCountLabelId} className="text-ink text-[0.9375rem] font-semibold">
                How many of the {value.count} are children?
              </h4>
              <Stepper
                labelledBy={childCountLabelId}
                value={value.children}
                min={1}
                max={value.count - 1}
                onChange={(children) => onChange({ ...value, children })}
                unit={(n) => (n === 1 ? "child" : "children")}
                decreaseLabel="One child fewer"
                increaseLabel="One child more"
              />
              <p className="text-ink/75 text-sm">
                Voyage favours places that welcome children and keeps the days shorter.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Stepper({
  labelledBy,
  value,
  min,
  max,
  onChange,
  unit,
  decreaseLabel,
  increaseLabel,
}: {
  labelledBy: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
  unit: (value: number) => string;
  decreaseLabel: string;
  increaseLabel: string;
}) {
  const buttonStyles =
    "rounded-control border-ink/20 text-ink hover:border-lagoon/60 hover:bg-sky/25 focus-visible:outline-ink flex size-12 shrink-0 items-center justify-center border transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-35 motion-reduce:transition-none";

  return (
    <div role="group" aria-labelledby={labelledBy} className="flex items-center gap-3">
      <button
        type="button"
        aria-label={decreaseLabel}
        disabled={value <= min}
        onClick={() => onChange(Math.max(min, value - 1))}
        className={buttonStyles}
      >
        <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5" fill="none">
          <path d="M5 10h10" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      </button>
      <output
        aria-live="polite"
        className="text-ink flex min-w-[8.5rem] items-baseline justify-center gap-1.5"
      >
        <span className="text-[1.75rem] leading-none font-semibold tabular-nums">{value}</span>
        <span className="text-ink/75 text-[0.9375rem]">{unit(value)}</span>
      </output>
      <button
        type="button"
        aria-label={increaseLabel}
        disabled={value >= max}
        onClick={() => onChange(Math.min(max, value + 1))}
        className={buttonStyles}
      >
        <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5" fill="none">
          <path
            d="M5 10h10M10 5v10"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>
      </button>
    </div>
  );
}
