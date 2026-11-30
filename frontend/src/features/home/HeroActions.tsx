"use client";

import { ButtonLink } from "@/components/ui/Button";
import { flowHref, rememberSelectedFlow } from "@/lib/selected-flow";
import { useSession } from "@/lib/session/SessionProvider";

/**
 * The two homepage entry points. Each remembers the chosen path before navigating so
 * auth, email verification and onboarding guards can return the traveler to it.
 */
export function HeroActions() {
  const { user } = useSession();
  const onboardingCompleted = user?.onboardingCompleted ?? false;

  return (
    <div className="grid gap-6 sm:grid-cols-2 sm:gap-4">
      <div className="flex flex-col gap-2.5">
        <p id="entry-discover" className="text-ink/75 text-sm font-semibold">
          Still deciding?
        </p>
        <ButtonLink
          href={flowHref("discover", onboardingCompleted)}
          size="lg"
          variant="primary"
          fullWidth
          aria-describedby="entry-discover"
          onClick={() => rememberSelectedFlow("discover")}
        >
          Start quiz
        </ButtonLink>
      </div>
      <div className="flex flex-col gap-2.5">
        <p id="entry-plan" className="text-ink/75 text-sm font-semibold">
          Have a place in mind?
        </p>
        <ButtonLink
          href={flowHref("plan", onboardingCompleted)}
          size="lg"
          variant="secondary"
          fullWidth
          aria-describedby="entry-plan"
          onClick={() => rememberSelectedFlow("plan")}
        >
          Plan your vacation now
        </ButtonLink>
      </div>
    </div>
  );
}
