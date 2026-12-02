"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { cn } from "@/lib/cn";
import { RATE_DESTINATIONS_PATH } from "@/lib/profile/destination-ratings";
import { useSession } from "@/lib/session/SessionProvider";
import type { Destination, DestinationCategory } from "@/types/destination";
import type { DestinationRatingUpdate } from "@/types/destination-rating";

import { DestinationRatingCard } from "./DestinationRatingCard";
import { TopDestinationsStep } from "./TopDestinationsStep";
import { isTopEligible, useDestinationRatings, type SaveFailure } from "./useDestinationRatings";

const GROUPS: { category: DestinationCategory; label: string }[] = [
  { category: "city_break_cultural", label: "City breaks" },
  { category: "beach_seaside", label: "Beach" },
  { category: "mountain_ski", label: "Mountain and ski" },
  { category: "nature_adventure", label: "Nature and adventure" },
];

type Step = "rate" | "top";

const STEPS: { value: Step; label: string }[] = [
  { value: "rate", label: "1. Rate destinations" },
  { value: "top", label: "2. Pick your top 5" },
];

const LOGIN_HREF = withNext("/login", RATE_DESTINATIONS_PATH);

/** Page where the traveler rates the catalog (step 1) and ranks their favorites (step 2). */
export function RateDestinationsView() {
  const router = useRouter();
  const session = useSession();
  const goToLogin = useCallback(() => router.replace(LOGIN_HREF), [router]);

  const userId = session.status === "signed-in" ? (session.user?.id ?? null) : null;
  const { loadState, saved, pending, hasPending, failures, topFailure, save, saveTop, retryLoad } =
    useDestinationRatings(userId, goToLogin);

  const [step, setStep] = useState<Step>("rate");
  const stepRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (session.status === "signed-out") goToLogin();
  }, [session.status, goToLogin]);

  const savedById = useMemo(
    () => new Map(saved.ratings.map((rating) => [rating.destination_id, rating])),
    [saved],
  );

  if (session.status === "signed-out") return null;

  if (session.status === "loading" || loadState.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading destinations…
        </p>
      </Container>
    );
  }

  if (loadState.status === "error") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="mx-auto flex max-w-2xl flex-col items-start gap-4">
          <StatusMessage tone="error" className="w-full">
            {loadState.message}
          </StatusMessage>
          <Button onClick={retryLoad}>Try again</Button>
        </div>
      </Container>
    );
  }

  if (loadState.status === "locked") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="mx-auto flex max-w-2xl flex-col items-start gap-4">
          <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
            Rate destinations
          </h1>
          <StatusMessage tone="info" className="w-full">
            Take the travel quiz first, then come back to rate destinations.
          </StatusMessage>
          <ButtonLink
            href={`/onboarding?next=${encodeURIComponent(RATE_DESTINATIONS_PATH)}`}
            size="lg"
          >
            Take the travel quiz
          </ButtonLink>
        </div>
      </Container>
    );
  }

  const { destinations } = loadState;
  const answered = destinations.filter((item) => savedById.has(item.id)).length;
  const failureCount = Object.keys(failures).length + (topFailure ? 1 : 0);

  const ratingFor = (id: string) => pending.ratings[id] ?? savedById.get(id) ?? null;
  const eligible = destinations.filter((item) => isTopEligible(ratingFor(item.id)?.answer));
  const eligibleById = new Map(eligible.map((item) => [item.id, item]));
  const top = (pending.top ?? saved.top_destination_ids).flatMap(
    (id) => eligibleById.get(id) ?? [],
  );

  function goToStep(next: Step) {
    setStep(next);
    // The bar's button sits at the bottom of a long page, so move to where the new step starts.
    stepRef.current?.focus({ preventScroll: true });
    stepRef.current?.scrollIntoView?.({ block: "start" });
  }

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-5xl flex-col gap-8">
        <header className="flex flex-col gap-3">
          <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
            Rate destinations
          </h1>
          <p className="text-ink/80 max-w-[var(--container-prose)] text-base">
            Tell us where you have been, where you would like to go and what is not for you. Every
            choice is saved right away, and you can change it at any time.
          </p>
          <div>
            <ButtonLink href="/profile" variant="secondary">
              Back to your account
            </ButtonLink>
          </div>
        </header>

        <div
          ref={stepRef}
          tabIndex={-1}
          role="group"
          aria-label="Steps"
          className="flex scroll-mt-24 flex-wrap gap-2 outline-none"
        >
          {STEPS.map(({ value, label }) => (
            <button
              key={value}
              type="button"
              aria-current={step === value ? "step" : undefined}
              onClick={() => setStep(value)}
              className={cn(
                "rounded-control border-ink/20 focus-visible:outline-ink min-h-11 border px-4 text-[0.9375rem] font-semibold focus-visible:outline-2 focus-visible:outline-offset-2",
                step === value ? "bg-sky border-ink/40" : "hover:bg-sky/25",
              )}
            >
              {label}
            </button>
          ))}
        </div>

        {step === "rate" ? (
          GROUPS.map(({ category, label }) => (
            <DestinationGroup
              key={category}
              label={label}
              destinations={destinations.filter((item) => item.primary_category === category)}
              ratingFor={ratingFor}
              isSaving={(id) => id in pending.ratings}
              failures={failures}
              onSave={save}
            />
          ))
        ) : (
          <TopDestinationsStep
            eligible={eligible}
            top={top}
            failure={topFailure}
            onChange={saveTop}
          />
        )}

        <div className="rounded-card border-ink/12 bg-ivory shadow-float sticky bottom-4 border p-4 sm:p-5">
          <div className="flex items-center justify-between gap-4 sm:gap-6">
            <div className="flex min-w-0 flex-1 flex-col gap-2">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <p className="text-ink font-semibold tabular-nums">
                  {answered} of {destinations.length} answered
                </p>
                <p role="status" className="text-ink/80 text-sm">
                  {saveStatus(hasPending, failureCount, answered)}
                </p>
              </div>
              <div aria-hidden="true" className="bg-ink/12 h-2 overflow-hidden rounded-full">
                <div
                  className="bg-lagoon h-full rounded-full"
                  style={{ width: `${(100 * answered) / Math.max(destinations.length, 1)}%` }}
                />
              </div>
            </div>
            <Button onClick={() => goToStep(step === "rate" ? "top" : "rate")}>
              {step === "rate" ? "Next: top 5" : "Back to ratings"}
            </Button>
          </div>
        </div>
      </div>
    </Container>
  );
}

function saveStatus(saving: boolean, failureCount: number, answered: number): string {
  if (saving) return "Saving…";
  if (failureCount > 0) {
    return failureCount === 1 ? "1 change not saved" : `${failureCount} changes not saved`;
  }
  return answered > 0 ? "All changes saved" : "";
}

type DestinationGroupProps = {
  label: string;
  destinations: Destination[];
  ratingFor: (destinationId: string) => DestinationRatingUpdate | null;
  isSaving: (destinationId: string) => boolean;
  failures: Record<string, SaveFailure>;
  onSave: (destinationId: string, update: DestinationRatingUpdate) => void;
};

function DestinationGroup({
  label,
  destinations,
  ratingFor,
  isSaving,
  failures,
  onSave,
}: DestinationGroupProps) {
  if (destinations.length === 0) return null;
  const headingId = `group-${destinations[0].primary_category}`;

  return (
    <section aria-labelledby={headingId} className="border-ink/12 border-t pt-7">
      <h2 id={headingId} className="text-ink mb-4 font-serif text-[1.5rem]">
        {label}
      </h2>
      <div className="grid grid-cols-1 items-start gap-4 md:grid-cols-2 lg:grid-cols-3">
        {destinations.map((destination) => (
          <DestinationRatingCard
            key={destination.id}
            destination={destination}
            rating={ratingFor(destination.id)}
            saving={isSaving(destination.id)}
            failure={failures[destination.id]}
            onSave={(update) => onSave(destination.id, update)}
          />
        ))}
      </div>
    </section>
  );
}
