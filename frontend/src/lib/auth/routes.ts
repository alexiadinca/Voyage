/**
 * Pages that need a signed-in traveler. Each entry also covers its sub-pages.
 * `src/proxy.ts` enforces the list, so add new signed-in pages here.
 *
 * This only controls which pages open. Data stays protected by Row Level Security
 * and by the backend verifying the access token.
 */
export const PROTECTED_PATHS = [
  "/admin",
  "/dashboard",
  "/discover",
  "/onboarding",
  "/plan",
  "/profile",
  "/trips",
] as const;

export function isProtectedPath(pathname: string): boolean {
  return PROTECTED_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}
