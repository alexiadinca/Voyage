"use client";

import { useRouter } from "next/navigation";

import { withNext } from "@/lib/auth/redirect";
import {
  DESTINATION_PICKS_PATH,
  destinationPicksHref,
  EDIT_DESTINATION_PICKS_HREF,
} from "@/lib/profile/destination-picks";
import { placeTagsOnboardingHref } from "@/lib/profile/place-tags";

import { DestinationPicksView } from "./DestinationPicksView";

type DestinationPicksPageProps = {
  /** Safe same-site path the traveler was heading to before onboarding. */
  next: string | null;
  /** Opened from the account page to change saved picks. */
  editMode: boolean;
};

/**
 * The destination picks at /onboarding/destinations (VOY-145).
 *
 * During onboarding the user can complete or skip city ratings to continue to place tags
 * (and then the city map). From the account page, Back and the summary return to /profile.
 */
export function DestinationPicksPage({ next, editMode }: DestinationPicksPageProps) {
  const router = useRouter();
  const target = next && !next.startsWith(DESTINATION_PICKS_PATH) ? next : "/destinations";
  const here = editMode ? EDIT_DESTINATION_PICKS_HREF : destinationPicksHref(target);
  const placeTagsTarget = placeTagsOnboardingHref("/destinations");

  if (editMode) {
    return (
      <DestinationPicksView
        loginHref={withNext("/login", here)}
        questionnaireHref={`/onboarding?next=${encodeURIComponent(here)}`}
        kicker="Your destination picks"
        continueLabel="Back to your account"
        onContinue={() => router.push("/profile")}
        onExit={() => router.push("/profile")}
      />
    );
  }

  return (
    <DestinationPicksView
      loginHref={withNext("/login", here)}
      questionnaireHref={`/onboarding?next=${encodeURIComponent(target)}`}
      kicker="Preferences saved. One more minute."
      continueLabel="Continue to place tags"
      onContinue={() => router.push(placeTagsTarget)}
      onSkip={() => router.push(placeTagsTarget)}
      skipLabel="Skip to place tags"
    />
  );
}
