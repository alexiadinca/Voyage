import type { Metadata } from "next";
import { Suspense } from "react";

import { PlanTripWizard } from "@/features/plan/PlanTripWizard";

export const metadata: Metadata = {
  title: "Plan a trip – Voyage",
  description:
    "Choose a city or a kind of trip, pick your dates, and let Voyage build a day-by-day itinerary.",
};

export default function PlanPage({ searchParams }: PageProps<"/plan">) {
  return (
    <Suspense fallback={<PlanTripWizard />}>
      <PlanWithParams searchParams={searchParams} />
    </Suspense>
  );
}

async function PlanWithParams({ searchParams }: Pick<PageProps<"/plan">, "searchParams">) {
  const params = await searchParams;
  const destination = Array.isArray(params.destination)
    ? params.destination[0]
    : params.destination;
  return <PlanTripWizard initialDestinationSlug={destination ?? null} />;
}
