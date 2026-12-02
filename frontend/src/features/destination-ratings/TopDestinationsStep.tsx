"use client";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import type { Destination } from "@/types/destination";

import type { TopFailure } from "./useDestinationRatings";

const MAX_TOP = 5;

type TopDestinationsStepProps = {
  /** Destinations marked as visited or want to go. */
  eligible: Destination[];
  /** The current order, favorite first. */
  top: Destination[];
  failure: TopFailure | null;
  onChange: (destinationIds: string[]) => void;
};

/** Ordered pick of up to five favorites. Every edit is passed on at once. */
export function TopDestinationsStep({
  eligible,
  top,
  failure,
  onChange,
}: TopDestinationsStepProps) {
  const ids = top.map((item) => item.id);
  const full = ids.length >= MAX_TOP;

  function toggle(id: string) {
    if (ids.includes(id)) onChange(ids.filter((other) => other !== id));
    else if (!full) onChange([...ids, id]);
  }

  function move(index: number, offset: -1 | 1) {
    const target = index + offset;
    if (target < 0 || target >= ids.length) return;
    const next = [...ids];
    [next[index], next[target]] = [next[target], next[index]];
    onChange(next);
  }

  return (
    <section aria-labelledby="top-heading" className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h2 id="top-heading" className="text-ink font-serif text-[1.5rem] leading-snug">
          If you could go anywhere next, pick your top 5, in order.
        </h2>
        <p className="text-ink/80 max-w-[var(--container-prose)] text-[0.9375rem]">
          Choose from the places you marked as “I’ve been” or “Want to go”. Fewer than five is fine,
          and every change is saved right away.
        </p>
      </div>

      {failure && (
        <div className="flex flex-col items-start gap-3">
          <StatusMessage tone="error" label="Not saved" className="w-full">
            {failure.message}
          </StatusMessage>
          <Button
            variant="secondary"
            aria-label="Try saving your top 5 again"
            onClick={() =>
              // An answer may have changed since the failed attempt.
              onChange(
                failure.destinationIds.filter((id) => eligible.some((item) => item.id === id)),
              )
            }
          >
            Try again
          </Button>
        </div>
      )}

      {eligible.length === 0 ? (
        <StatusMessage tone="info">
          Mark destinations as “I’ve been” or “Want to go” in step 1 to pick your favorites here.
        </StatusMessage>
      ) : (
        <div className="grid grid-cols-1 items-start gap-8 md:grid-cols-2">
          <div className="flex flex-col gap-3">
            <h3 id="top-list-heading" className="text-ink text-lg font-semibold">
              Your top 5
            </h3>
            {top.length === 0 ? (
              <p className="text-ink/75 text-[0.9375rem]">No destinations picked yet.</p>
            ) : (
              <ol aria-labelledby="top-list-heading" className="flex flex-col gap-2">
                {top.map((item, index) => (
                  <li
                    key={item.id}
                    className="rounded-card border-ink/12 flex flex-wrap items-center gap-x-3 gap-y-1 border p-3"
                  >
                    <Rank value={index + 1} />
                    <div className="min-w-24 flex-1">
                      <p data-city className="text-ink font-semibold">
                        {item.city}
                      </p>
                      <p className="text-ink/75 text-sm">{item.country}</p>
                    </div>
                    <div className="ml-auto flex">
                      <IconButton
                        label={`Move ${item.city} up`}
                        path="M5 12.5 10 7.5 15 12.5"
                        inactive={index === 0}
                        onClick={() => move(index, -1)}
                      />
                      <IconButton
                        label={`Move ${item.city} down`}
                        path="M5 7.5 10 12.5 15 7.5"
                        inactive={index === top.length - 1}
                        onClick={() => move(index, 1)}
                      />
                      <IconButton
                        label={`Remove ${item.city}`}
                        path="m5.5 5.5 9 9m0-9-9 9"
                        onClick={() => toggle(item.id)}
                      />
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-ink text-lg font-semibold">Destinations you can pick</h3>
            {full && (
              <p className="text-ink/75 text-sm">
                Remove one of your five to pick a different one.
              </p>
            )}
            <div
              role="group"
              aria-label="Destinations you can pick"
              className="flex flex-wrap gap-2.5"
            >
              {eligible.map((item) => {
                const rank = ids.indexOf(item.id) + 1;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={rank > 0}
                    aria-label={
                      rank > 0
                        ? `${item.city}, ${item.country}, number ${rank}`
                        : `${item.city}, ${item.country}`
                    }
                    disabled={full && rank === 0}
                    onClick={() => toggle(item.id)}
                    className={cn(
                      "focus-visible:outline-ink inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-[0.9375rem] font-medium transition-[background-color,border-color] duration-150 ease-out focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none",
                      rank > 0
                        ? "border-lagoon bg-lagoon text-ivory hover:bg-lagoon/90"
                        : "border-ink/25 text-ink enabled:hover:border-lagoon enabled:hover:bg-sky/25",
                    )}
                  >
                    {rank > 0 && <span className="font-semibold tabular-nums">{rank}.</span>}
                    {item.city}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

function Rank({ value }: { value: number }) {
  return (
    <span className="bg-sky text-ink flex size-9 shrink-0 items-center justify-center rounded-full font-semibold tabular-nums">
      {value}
    </span>
  );
}

type IconButtonProps = {
  label: string;
  path: string;
  /** Stays focusable, so keyboard focus is not lost when an item reaches either end. */
  inactive?: boolean;
  onClick: () => void;
};

function IconButton({ label, path, inactive = false, onClick }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-disabled={inactive || undefined}
      onClick={onClick}
      className={cn(
        "rounded-control text-ink focus-visible:outline-ink flex size-11 items-center justify-center focus-visible:outline-2 focus-visible:outline-offset-2",
        inactive ? "cursor-default opacity-35" : "hover:bg-sky/35",
      )}
    >
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" className="size-5">
        <path
          d={path}
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </button>
  );
}
