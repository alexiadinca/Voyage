"use client";

import { ButtonLink, type ButtonSize } from "@/components/ui/Button";
import { flowHref, rememberSelectedFlow, type TravelFlow } from "@/lib/selected-flow";
import { useSession } from "@/lib/session/SessionProvider";

import { ArrowRightIcon } from "./icons";

const labels: Record<TravelFlow, string> = {
  discover: "Start quiz",
  plan: "Plan your vacation now",
};

type EntryButtonProps = {
  flow: TravelFlow;
  size?: ButtonSize;
  fullWidth?: boolean;
  describedBy?: string;
  className?: string;
};

/**
 * One of the two homepage entry points. "Start quiz" is solid lagoon and
 * "Plan your vacation now" is sky blue. Both remember the chosen path before
 * navigating so auth, email verification and onboarding can return to it.
 */
export function EntryButton({
  flow,
  size = "lg",
  fullWidth,
  describedBy,
  className,
}: EntryButtonProps) {
  const { user } = useSession();

  return (
    <ButtonLink
      href={flowHref(flow, user?.onboardingCompleted ?? false)}
      size={size}
      variant={flow === "discover" ? "primary" : "secondary"}
      fullWidth={fullWidth}
      aria-describedby={describedBy}
      onClick={() => rememberSelectedFlow(flow)}
      className={["group", className].filter(Boolean).join(" ")}
    >
      {labels[flow]}
      <ArrowRightIcon className="size-4 transition-transform duration-200 group-hover:translate-x-0.5 motion-reduce:transition-none" />
    </ButtonLink>
  );
}
