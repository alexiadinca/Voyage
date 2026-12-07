import type { Metadata } from "next";
import { Suspense } from "react";

import { TripView } from "@/features/trips/TripView";

export const metadata: Metadata = {
  title: "Your trip – Voyage",
  description: "Your trip's dates, travelers, budget and day-by-day itinerary.",
};

async function TripContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <TripView tripId={id} />;
}

export default function TripPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <p role="status" className="text-ink/75 px-4 py-16 text-center">
          Loading your trip…
        </p>
      }
    >
      <TripContent params={params} />
    </Suspense>
  );
}
