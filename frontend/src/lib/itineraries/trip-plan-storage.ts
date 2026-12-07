import type {
  BudgetTier,
  DateRange,
  StartingPoint,
  Travelers,
  TripPlanRequest,
  TripType,
} from "@/features/plan/trip-plan";

/*
 * Two things live in sessionStorage, for the rest of the tab session:
 *  - the planner's answers while the traveler works through it, so a refresh loses nothing;
 *  - the details of each created trip that the trips API does not store yet (who travels,
 *    the budget option), so the trip page can show them.
 * Each is scoped to the signed-in traveler.
 */

const DRAFT_KEY = "voyage:plan-draft";
const TRIPS_KEY = "voyage:trip-plans";

export type PlanDraft = {
  userId: string;
  stepIndex: number;
  startingPoint: StartingPoint | null;
  destinationId: string | null;
  tripType: TripType | null;
  travelers: Travelers;
  budget: BudgetTier | null;
  range: DateRange;
};

function read<T>(key: string): T | null {
  try {
    const raw = window.sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function write(key: string, value: unknown): void {
  try {
    window.sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage unavailable: the planner keeps working, it just will not survive a refresh.
  }
}

export function readPlanDraft(userId: string): PlanDraft | null {
  const draft = read<PlanDraft>(DRAFT_KEY);
  return draft && draft.userId === userId ? draft : null;
}

export function writePlanDraft(draft: PlanDraft): void {
  write(DRAFT_KEY, draft);
}

export function clearPlanDraft(): void {
  try {
    window.sessionStorage.removeItem(DRAFT_KEY);
  } catch {
    // Nothing to clear.
  }
}

/** Remembers the planner's answers for a trip the API has just created. */
export function rememberTripPlan(tripId: string, request: TripPlanRequest): void {
  const all = read<Record<string, TripPlanRequest>>(TRIPS_KEY) ?? {};
  write(TRIPS_KEY, { ...all, [tripId]: request });
}

export function readTripPlan(tripId: string): TripPlanRequest | null {
  return read<Record<string, TripPlanRequest>>(TRIPS_KEY)?.[tripId] ?? null;
}
