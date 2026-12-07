import type { Metadata } from "next";
import { Suspense } from "react";

import { PlaceTagsPicker } from "@/features/place-tags/PlaceTagsPicker";
import { safeNextPath } from "@/lib/auth/redirect";

export const metadata: Metadata = {
  title: "Place tags – Voyage",
  description: "Pick the kinds of places you enjoy.",
};

export default function PlaceTagsPage({ searchParams }: PageProps<"/profile/place-tags">) {
  return (
    <Suspense fallback={<PlaceTagsPicker next={null} />}>
      <PlaceTagsWithParams searchParams={searchParams} />
    </Suspense>
  );
}

async function PlaceTagsWithParams({
  searchParams,
}: Pick<PageProps<"/profile/place-tags">, "searchParams">) {
  const params = await searchParams;
  const rawOnboarding = Array.isArray(params.onboarding) ? params.onboarding[0] : params.onboarding;
  return <PlaceTagsPicker next={safeNextPath(params.next)} onboarding={rawOnboarding === "1"} />;
}
