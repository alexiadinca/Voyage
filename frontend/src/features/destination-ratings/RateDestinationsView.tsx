"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { RATE_DESTINATIONS_PATH } from "@/lib/profile/destination-ratings";
import { useSession } from "@/lib/session/SessionProvider";
import type { Destination, DestinationCategory } from "@/types/destination";
import type { DestinationRatingUpdate } from "@/types/destination-rating";

import { DestinationRatingCard } from "./DestinationRatingCard";
import { useDestinationRatings, type SaveFailure } from "./useDestinationRatings";

const GROUPS: { category: DestinationCategory; label: string }[] = [
  { category: "city_break_cultural", label: "City breaks" },
  { category: "beach_seaside", label: "Beach" },
  { category: "mountain_ski", label: "Mountain and ski" },
  { category: "nature_adventure", label: "Nature and adventure" },
];

const LOGIN_HREF = withNext("/login", RATE_DESTINATIONS_PATH);

/** Page where the traveler rates every destination in the catalog. */
export function RateDestinationsView() {
  const router = useRouter();
  const session = useSession();
  const goToLogin = useCallback(() => router.replace(LOGIN_HREF), [router]);

  const userId = session.status === "signed-in" ? (session.user?.id ?? null) : null;
  const { loadState, saved, pending, hasPending, failures, save, retryLoad } =
    useDestinationRatings(userId, goToLogin);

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
  const failureCount = Object.keys(failures).length;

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

        {GROUPS.map(({ category, label }) => (
          <DestinationGroup
            key={category}
            label={label}
            destinations={destinations.filter((item) => item.primary_category === category)}
            ratingFor={(id) => pending[id] ?? savedById.get(id) ?? null}
            isSaving={(id) => id in pending}
            failures={failures}
            onSave={save}
          />
        ))}

        <div className="rounded-card border-ink/12 bg-ivory shadow-float sticky bottom-4 border p-4 sm:p-5">
          <div className="flex flex-col gap-2">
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
