import type { Metadata } from "next";
import { Suspense } from "react";

import { Container } from "@/components/layout/Container";
import { PlanTripWizard } from "@/features/plan/PlanTripWizard";

export const metadata: Metadata = {
  title: "Plan a trip – Voyage",
  description:
    "Choose a city or a kind of trip, pick your dates, and let Voyage build a day-by-day itinerary.",
};

export default function PlanPage({ searchParams }: PageProps<"/plan">) {
  return (
    <Suspense fallback={<PlannerLoading />}>
      <PlanWithParams searchParams={searchParams} />
    </Suspense>
  );
}

/**
 * The static shell while the search params arrive. The planner itself cannot be prerendered:
 * its calendar starts from today's date, which is only known when the page is requested.
 */
function PlannerLoading() {
  return (
    <Container className="py-12 sm:py-16">
      <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto max-w-3xl border p-8">
        <p role="status" className="text-ink/75 text-base">
          Loading the trip planner…
        </p>
      </div>
    </Container>
  );
}

async function PlanWithParams({ searchParams }: Pick<PageProps<"/plan">, "searchParams">) {
  const params = await searchParams;
  const first = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value);
  const destination = first(params.destination);
  const start = first(params.start);
  const tripId = first(params.tripId);
  return (
    <PlanTripWizard
      initialDestinationSlug={destination ?? null}
      initialStart={start === "suggest" ? "suggest" : null}
      initialTripId={tripId ?? null}
    />
  );
}
