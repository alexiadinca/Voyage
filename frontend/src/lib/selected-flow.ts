/**
 * Remembers which homepage path the traveler chose, so registration, email verification
 * and onboarding can send them back to it. localStorage survives the verification link
 * opening in a new tab.
 */

export type TravelFlow = "discover" | "plan";

const STORAGE_KEY = "voyage:selected-flow";

export function rememberSelectedFlow(flow: TravelFlow): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, flow);
  } catch {
    // Storage unavailable: the target route still carries the intent.
  }
}

export function readSelectedFlow(): TravelFlow | null {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return value === "discover" || value === "plan" ? value : null;
  } catch {
    return null;
  }
}

export function clearSelectedFlow(): void {
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing to clear.
  }
}

/** The planner opened on "Help me choose", where Voyage suggests cities that fit the profile. */
export const DISCOVER_PATH = "/plan?start=suggest";

/**
 * Where each homepage action leads. A completed profile skips the quiz and goes straight to
 * the planner's city suggestions.
 */
export function flowHref(flow: TravelFlow, onboardingCompleted: boolean): string {
  if (flow === "plan") return "/plan";
  return onboardingCompleted ? DISCOVER_PATH : "/onboarding";
}
