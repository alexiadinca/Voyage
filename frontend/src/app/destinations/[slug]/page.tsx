import type { Metadata } from "next";
import { Suspense } from "react";

import { DestinationPlacesExplorer } from "@/features/destinations/DestinationPlacesExplorer";

export const metadata: Metadata = {
  title: "Places – Voyage",
  description: "Explore curated sights, restaurants, cafés, and nightlife in this city.",
};

async function DestinationPlacesContent({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <DestinationPlacesExplorer slug={slug} />;
}

export default function DestinationPlacesPage({ params }: { params: Promise<{ slug: string }> }) {
  return (
    <div className="w-full px-4 py-4 sm:px-6">
      <Suspense
        fallback={
          <p role="status" className="text-ink/75 py-16 text-center">
            Loading places…
          </p>
        }
      >
        <DestinationPlacesContent params={params} />
      </Suspense>
    </div>
  );
}
