import { flowHref, type TravelFlow } from "@/lib/selected-flow";

/**
 * Returns `value` when it is a same-site path such as `/plan?x=1`, otherwise null.
 * Rejects absolute URLs and protocol-relative paths (`//evil.com`, `/\evil.com`) so a
 * crafted `?next=` link cannot send the traveler to another site after signing in.
 */
export function safeNextPath(value: string | string[] | null | undefined): string | null {
  const path = Array.isArray(value) ? value[0] : value;
  if (!path || !path.startsWith("/") || path.startsWith("//") || path.startsWith("/\\")) {
    return null;
  }
  return path;
}

type PostAuthOptions = {
  onboardingCompleted: boolean;
  next?: string | null;
  flow?: TravelFlow | null;
};

/**
 * Where a traveler lands after signing in or confirming their email.
 * Onboarding comes first until the questionnaire is saved (AC-02); it receives `next`
 * so it can continue there afterwards. Then the requested page, then the homepage path
 * the traveler picked, then Home.
 */
export function postAuthPath({ onboardingCompleted, next, flow }: PostAuthOptions): string {
  const target = safeNextPath(next);
  if (!onboardingCompleted) {
    return target ? `/onboarding?next=${encodeURIComponent(target)}` : "/onboarding";
  }
  if (target) return target;
  if (flow) return flowHref(flow, true);
  return "/dashboard";
}

/**
 * The link Supabase puts in confirmation emails. The origin must be listed under
 * Authentication -> URL Configuration -> Redirect URLs in the Supabase dashboard.
 */
export function emailCallbackUrl(
  origin: string,
  next: string | null,
  intent?: EmailLinkIntent,
): string {
  const url = new URL("/auth/callback", origin);
  if (next) url.searchParams.set("next", next);
  if (intent) url.searchParams.set("intent", intent);
  return url.toString();
}

/** Marks links that confirm an account change rather than a sign-up. */
export type EmailLinkIntent = "email-change";

/**
 * Where the email callback sends the traveler. Confirming a new email address returns them to
 * the page that asked for it (the account page), without the onboarding detour of a sign-up.
 */
export function emailLinkTarget({
  intent,
  onboardingCompleted,
  next,
}: {
  intent: string | null;
  onboardingCompleted: boolean;
  next: string | null;
}): string {
  if (intent === "email-change") return safeNextPath(next) ?? "/profile";
  return postAuthPath({ onboardingCompleted, next });
}

/** Where a successfully verified link sends the traveler. */
export function linkSuccessPath(
  type: string | null,
  { onboardingCompleted, next }: { onboardingCompleted: boolean; next?: string | null },
): string {
  if (type === "recovery") return "/reset-password";
  return postAuthPath({ onboardingCompleted, next });
}

/** Where a failed verification sends the traveler, preserving only a safe return path. */
export function linkFailurePath(type: string | null, error: string, next: string | null): string {
  const search = new URLSearchParams({ error });
  if (type === "recovery") return `/forgot-password?${search}`;
  const target = safeNextPath(next);
  if (target) search.set("next", target);
  return `/login?${search}`;
}

/** Adds `?next=` to an auth page link when there is somewhere to return to. */
export function withNext(path: "/login" | "/register", next: string | null): string {
  return next ? `${path}?next=${encodeURIComponent(next)}` : path;
}
