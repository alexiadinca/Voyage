"use client";

import { useRouter } from "next/navigation";

import { withNext } from "@/lib/auth/redirect";
import {
  DESTINATION_PICKS_PATH,
  destinationPicksHref,
  EDIT_DESTINATION_PICKS_HREF,
  placeTagsOfferHref,
} from "@/lib/profile/destination-picks";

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
 * During onboarding there is no way out but finishing: afterwards come the place tag offer and
 * the profile summary, then `next`. From the account page, Back and the summary return there.
 */
export function DestinationPicksPage({ next, editMode }: DestinationPicksPageProps) {
  const router = useRouter();
  const target = next && !next.startsWith(DESTINATION_PICKS_PATH) ? next : "/dashboard";
  const here = editMode ? EDIT_DESTINATION_PICKS_HREF : destinationPicksHref(target);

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
      onContinue={() => router.push(placeTagsOfferHref(target))}
    />
  );
}
