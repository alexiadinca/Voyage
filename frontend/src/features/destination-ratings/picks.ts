import type { DestinationPicksPayload } from "@/types/destination-picks";

/** Every step needs exactly this many picks. */
export const PICKS_PER_STEP = 5;

export type PickStepKey = keyof DestinationPicksPayload;
export type Picks = DestinationPicksPayload;

export type PickStep = {
  key: PickStepKey;
  /** Name in the step list and in "already in …" labels. */
  short: string;
  /** Badge on a card that this step has taken. */
  lockLabel: string;
  title: string;
  help: string;
};

export const PICK_STEPS: readonly PickStep[] = [
  {
    key: "top",
    short: "Favourites",
    lockLabel: "Top",
    title: "If you could go anywhere next, pick your top 5, in order.",
    help: "Tap five destinations. Your first tap is number one, and you can change the order in the list below.",
  },
  {
    key: "liked",
    short: "Also like",
    lockLabel: "Liked",
    title: "Pick 5 more you would enjoy.",
    help: "No order this time. Your top 5 are set aside and shown faded.",
  },
  {
    key: "least",
    short: "Least appealing",
    lockLabel: "Least",
    title: "Which 5 appeal to you least?",
    help: "Everyone has a few. They tell us as much about your taste as your favourites do.",
  },
];

export const NO_PICKS: Picks = { top: [], liked: [], least: [] };

/** The other step that already holds `id`, if any. */
export function lockedBy(picks: Picks, step: PickStepKey, id: string): PickStep | null {
  return PICK_STEPS.find(({ key }) => key !== step && picks[key].includes(id)) ?? null;
}

/**
 * Adds or removes `id` in `step`. Returns null when the step already has five, so the caller
 * can say why the tap was refused. Locked destinations are never added.
 */
export function togglePick(picks: Picks, step: PickStepKey, id: string): Picks | null {
  const list = picks[step];
  if (list.includes(id)) return { ...picks, [step]: list.filter((other) => other !== id) };
  if (lockedBy(picks, step, id)) return picks;
  if (list.length >= PICKS_PER_STEP) return null;
  return { ...picks, [step]: [...list, id] };
}

/** Moves the top pick at `index` one place up (-1) or down (1). */
export function moveTopPick(picks: Picks, index: number, offset: -1 | 1): Picks {
  const target = index + offset;
  if (target < 0 || target >= picks.top.length) return picks;
  const top = [...picks.top];
  [top[index], top[target]] = [top[target], top[index]];
  return { ...picks, top };
}

/**
 * Keeps only destinations in the catalog, at most five per step, each in one step only.
 * Used on saved picks, which may name destinations that have since been retired.
 */
export function cleanPicks(picks: Picks, catalogIds: ReadonlySet<string>): Picks {
  const seen = new Set<string>();
  const clean = (ids: string[]) =>
    ids
      .filter((id) => catalogIds.has(id) && !seen.has(id) && seen.add(id))
      .slice(0, PICKS_PER_STEP);
  return { top: clean(picks.top), liked: clean(picks.liked), least: clean(picks.least) };
}

export function isComplete(picks: Picks): boolean {
  return PICK_STEPS.every(({ key }) => picks[key].length === PICKS_PER_STEP);
}
