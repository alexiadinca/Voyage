import type { Metadata } from "next";
import { Suspense } from "react";

import { OnboardingWizard } from "@/features/onboarding/OnboardingWizard";
import { safeNextPath } from "@/lib/auth/redirect";

export const metadata: Metadata = {
  title: "Travel preferences – Voyage",
  description: "Answer 30 short questions to build your Voyage travel preference profile.",
};

export default function OnboardingPage({ searchParams }: PageProps<"/onboarding">) {
  return (
    <Suspense fallback={<OnboardingWizard next={null} editMode={false} />}>
      <OnboardingWithParams searchParams={searchParams} />
    </Suspense>
  );
}

async function OnboardingWithParams({
  searchParams,
}: Pick<PageProps<"/onboarding">, "searchParams">) {
  const params = await searchParams;
  const mode = Array.isArray(params.mode) ? params.mode[0] : params.mode;
  const step = Array.isArray(params.step) ? params.step[0] : params.step;
  return (
    <OnboardingWizard
      next={safeNextPath(params.next)}
      editMode={mode === "edit"}
      offerPlaceTags={step === "place-tags"}
    />
  );
}
