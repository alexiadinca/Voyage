import type { Metadata } from "next";

import { DestinationScoresReviewView } from "@/features/admin/DestinationScoresReviewView";

export const metadata: Metadata = {
  title: "Destination Scores Review – Voyage",
  description: "Review and calibrate destination interest scores and EUR cost references.",
};

export default function AdminDestinationsReviewPage() {
  return <DestinationScoresReviewView />;
}
