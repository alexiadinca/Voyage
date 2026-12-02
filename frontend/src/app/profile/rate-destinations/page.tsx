import type { Metadata } from "next";

import { RateDestinationsView } from "@/features/destination-ratings/RateDestinationsView";

export const metadata: Metadata = {
  title: "Rate destinations – Voyage",
  description: "Rate the destinations you know and pick your favorites.",
};

export default function RateDestinationsPage() {
  return <RateDestinationsView />;
}
