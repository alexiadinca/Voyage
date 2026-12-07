import type { TripPlanRequest } from "@/features/plan/trip-plan";

/**
 * Keeps the trip the traveler confirmed in the planner for the rest of the tab session, so
 * the itinerary screens that follow can read it without asking again.
 */
const STORAGE_KEY = "voyage:trip-plan";

export function rememberTripPlan(request: TripPlanRequest): void {
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(request));
  } catch {
    // Storage unavailable: the planner still shows the confirmed trip.
  }
}

export function readTripPlan(): TripPlanRequest | null {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as TripPlanRequest) : null;
  } catch {
    return null;
  }
}
