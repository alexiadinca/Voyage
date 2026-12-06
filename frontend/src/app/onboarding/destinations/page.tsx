import type { Metadata } from "next";
import { Suspense } from "react";

import { DestinationPicksPage } from "@/features/destination-ratings/DestinationPicksPage";
import { safeNextPath } from "@/lib/auth/redirect";

export const metadata: Metadata = {
  title: "Pick destinations – Voyage",
  description: "Pick your top 5 destinations, 5 more you would enjoy and the 5 you like least.",
};

export default function DestinationPicksRoute({
  searchParams,
}: PageProps<"/onboarding/destinations">) {
  return (
    <Suspense fallback={<DestinationPicksPage next={null} editMode={false} />}>
      <PicksWithParams searchParams={searchParams} />
    </Suspense>
  );
}

async function PicksWithParams({
  searchParams,
}: Pick<PageProps<"/onboarding/destinations">, "searchParams">) {
  const params = await searchParams;
  const mode = Array.isArray(params.mode) ? params.mode[0] : params.mode;
  return <DestinationPicksPage next={safeNextPath(params.next)} editMode={mode === "edit"} />;
}
