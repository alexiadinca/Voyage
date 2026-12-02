import type { Metadata } from "next";

import { DestinationsExplorer } from "@/features/destinations/DestinationsExplorer";

export const metadata: Metadata = {
  title: "City map – Voyage",
  description: "Explore every city you can plan a trip to with Voyage.",
};

export default function DestinationsPage() {
  return (
    // Wider than the other pages, so the map gets as much of the screen as possible.
    <div className="w-full px-4 py-4 sm:px-6">
      <div className="mb-4 flex flex-col gap-1 lg:flex-row lg:items-baseline lg:gap-4">
        <h1 className="text-ink text-[1.75rem] leading-tight font-semibold">Where can you go?</h1>
        <p className="text-ink/75">
          Every city you can plan a trip to with Voyage. Pick one on the map or from the list.
        </p>
      </div>
      <DestinationsExplorer />
    </div>
  );
}
