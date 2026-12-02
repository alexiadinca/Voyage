"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import type { Destination } from "@/types/destination";
import type {
  DestinationAnswer,
  DestinationRatingUpdate,
  TravelSeason,
} from "@/types/destination-rating";

import type { SaveFailure } from "./useDestinationRatings";

const ANSWERS: { value: DestinationAnswer; label: string }[] = [
  { value: "visited", label: "I’ve been" },
  { value: "want_to_go", label: "Want to go" },
  { value: "not_for_me", label: "Not for me" },
  { value: "no_opinion", label: "No opinion" },
];

const SEASONS: { value: TravelSeason; label: string }[] = [
  { value: "spring", label: "Spring" },
  { value: "summer", label: "Summer" },
  { value: "autumn", label: "Autumn" },
  { value: "winter", label: "Winter" },
];

const STARS = [1, 2, 3, 4, 5];

type DestinationRatingCardProps = {
  destination: Destination;
  /** The choice on its way to the backend, or else the saved one. */
  rating: DestinationRatingUpdate | null;
  saving: boolean;
  failure: SaveFailure | undefined;
  onSave: (update: DestinationRatingUpdate) => void;
};

export function DestinationRatingCard({
  destination,
  rating,
  saving,
  failure,
  onSave,
}: DestinationRatingCardProps) {
  // "I’ve been" without stars yet. It cannot be saved, so it lives only here.
  const [draft, setDraft] = useState<{ season: TravelSeason | null } | null>(null);

  const answer = draft ? "visited" : rating?.answer;
  const stars = draft ? null : (rating?.stars ?? null);
  const season = draft ? draft.season : (rating?.season ?? null);
  const headingId = `destination-${destination.slug}`;

  function chooseAnswer(value: DestinationAnswer) {
    if (value === answer) return;
    if (value === "visited") {
      setDraft(rating?.answer === "visited" ? null : { season: null });
      return;
    }
    setDraft(null);
    if (value !== rating?.answer) onSave({ answer: value, stars: null, season: null });
  }

  function chooseStars(value: number) {
    if (value === stars) return;
    setDraft(null);
    onSave({ answer: "visited", stars: value, season });
  }

  function chooseSeason(value: TravelSeason) {
    const nextSeason = value === season ? null : value;
    if (draft) setDraft({ season: nextSeason });
    else onSave({ answer: "visited", stars, season: nextSeason });
  }

  return (
    <article
      aria-labelledby={headingId}
      className="rounded-card border-ink/12 flex flex-col gap-4 border p-4 sm:p-5"
    >
      <div className="flex flex-col gap-1">
        <div className="flex items-baseline justify-between gap-3">
          <h3 id={headingId} className="text-ink text-lg leading-snug font-semibold">
            {destination.city}
          </h3>
          {saving && <span className="text-ink/75 text-sm">Saving…</span>}
        </div>
        <p className="text-ink/75 text-sm">{destination.country}</p>
        <p className="text-ink/85 text-[0.9375rem]">{destination.description}</p>
      </div>

      <div
        role="group"
        aria-label={`Your answer for ${destination.city}`}
        className="grid grid-cols-2 gap-2"
      >
        {ANSWERS.map(({ value, label }) => (
          <ChoiceButton
            key={value}
            pressed={answer === value}
            onClick={() => chooseAnswer(value)}
            className="w-full justify-center"
          >
            {label}
          </ChoiceButton>
        ))}
      </div>

      {answer === "visited" && (
        <div className="border-ink/12 flex flex-col gap-4 border-t pt-4">
          <div role="group" aria-label={`Star rating for ${destination.city}`}>
            <p className="text-ink text-sm font-semibold">How did you like it? (required)</p>
            <div className="mt-1 -ml-2 flex">
              {STARS.map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-label={value === 1 ? "1 star" : `${value} stars`}
                  aria-pressed={stars === value}
                  onClick={() => chooseStars(value)}
                  className="rounded-control hover:bg-sky/25 focus-visible:outline-ink flex size-11 items-center justify-center focus-visible:outline-2 focus-visible:outline-offset-2"
                >
                  <Star filled={stars !== null && value <= stars} />
                </button>
              ))}
            </div>
            {stars === null && (
              <p className="text-ink/75 text-sm">Not saved yet. Pick a star rating to save.</p>
            )}
          </div>

          <div role="group" aria-label={`Season of your visit to ${destination.city}`}>
            <p className="text-ink text-sm font-semibold">When did you go? (optional)</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {SEASONS.map(({ value, label }) => (
                <ChoiceButton
                  key={value}
                  pressed={season === value}
                  onClick={() => chooseSeason(value)}
                >
                  {label}
                </ChoiceButton>
              ))}
            </div>
          </div>
        </div>
      )}

      {failure && (
        <div className="flex flex-col items-start gap-3">
          <StatusMessage tone="error" label="Not saved" className="w-full">
            {failure.message}
          </StatusMessage>
          <Button
            variant="secondary"
            aria-label={`Try saving ${destination.city} again`}
            onClick={() => {
              setDraft(null);
              onSave(failure.update);
            }}
          >
            Try again
          </Button>
        </div>
      )}
    </article>
  );
}

type ChoiceButtonProps = {
  pressed: boolean;
  onClick: () => void;
  className?: string;
  children: React.ReactNode;
};

function ChoiceButton({ pressed, onClick, className, children }: ChoiceButtonProps) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "rounded-control focus-visible:outline-ink inline-flex min-h-11 items-center border px-3 text-[0.9375rem] font-medium transition-[background-color,border-color] duration-150 ease-out focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none",
        pressed
          ? "border-lagoon bg-lagoon text-ivory hover:bg-lagoon/90"
          : "border-ink/25 text-ink hover:border-lagoon hover:bg-sky/25",
        className,
      )}
    >
      {children}
    </button>
  );
}

function Star({ filled }: { filled: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className={cn("stroke-ink size-7", filled ? "fill-sun" : "fill-none")}
      strokeWidth="1.5"
      strokeLinejoin="round"
    >
      <path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z" />
    </svg>
  );
}
