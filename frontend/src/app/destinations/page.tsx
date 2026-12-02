import type { Metadata } from "next";

import { Container } from "@/components/layout/Container";
import { DestinationsExplorer } from "@/features/destinations/DestinationsExplorer";

export const metadata: Metadata = {
  title: "City map – Voyage",
  description: "Explore every city you can plan a trip to with Voyage.",
};

export default function DestinationsPage() {
  return (
    <Container className="py-10 sm:py-14">
      <h1 className="text-ink text-[1.75rem] leading-tight font-semibold sm:text-4xl">
        Where can you go?
      </h1>
      <p className="text-ink/75 mt-2 mb-8 max-w-prose">
        Every city you can plan a trip to with Voyage. Pick one on the map or from the list.
      </p>
      <DestinationsExplorer />
    </Container>
  );
}
