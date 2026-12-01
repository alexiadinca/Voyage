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
export function emailCallbackUrl(origin: string, next: string | null): string {
  const url = new URL("/auth/callback", origin);
  if (next) url.searchParams.set("next", next);
  return url.toString();
}

/** Page where a traveler chooses a new password after following a reset link. */
export const RESET_PASSWORD_PATH = "/reset-password";

/** Where the `/auth/callback` route sends the traveler once the email link has been verified. */
export function linkSuccessPath(type: string | null, options: PostAuthOptions): string {
  return type === "recovery" ? RESET_PASSWORD_PATH : postAuthPath(options);
}

/**
 * Where the `/auth/callback` route sends the traveler when the email link failed.
 * A failed reset link leads to the form that requests a new one; other links lead to Log in.
 */
export function linkFailurePath(type: string | null, code: string, next: string | null): string {
  const params = new URLSearchParams({ error: code });
  if (type === "recovery") return `/forgot-password?${params}`;
  if (next) params.set("next", next);
  return `/login?${params}`;
}

/** Adds `?next=` to an auth page link when there is somewhere to return to. */
export function withNext(path: "/login" | "/register", next: string | null): string {
  return next ? `${path}?next=${encodeURIComponent(next)}` : path;
}
