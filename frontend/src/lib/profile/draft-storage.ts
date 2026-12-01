const DRAFT_PREFIX = "voyage:onboarding-draft:";

export type OnboardingDraft = {
  answers: Record<string, string>;
  stepIndex: number;
};

function storageKey(userId: string, version: number): string {
  return `${DRAFT_PREFIX}${userId}:v${version}`;
}

export function readOnboardingDraft(userId: string, version: number): OnboardingDraft | null {
  try {
    const raw = window.sessionStorage.getItem(storageKey(userId, version));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<OnboardingDraft>;
    if (!parsed || typeof parsed.answers !== "object" || parsed.answers === null) return null;

    const answers: Record<string, string> = {};
    for (const [key, value] of Object.entries(parsed.answers)) {
      if (typeof value === "string") answers[key] = value;
    }
    const stepIndex =
      typeof parsed.stepIndex === "number" &&
      Number.isInteger(parsed.stepIndex) &&
      parsed.stepIndex >= 0
        ? parsed.stepIndex
        : 0;

    return { answers, stepIndex };
  } catch {
    return null;
  }
}

export function writeOnboardingDraft(
  userId: string,
  version: number,
  draft: OnboardingDraft,
): void {
  try {
    window.sessionStorage.setItem(storageKey(userId, version), JSON.stringify(draft));
  } catch {
    // Ignore storage quota or privacy-mode errors; in-memory state remains active.
  }
}

export function clearOnboardingDraft(userId: string, version: number): void {
  try {
    window.sessionStorage.removeItem(storageKey(userId, version));
  } catch {
    // Ignore storage errors.
  }
}

/** Removes all user-scoped onboarding drafts from the tab session (used on sign-out). */
export function clearAllOnboardingDrafts(): void {
  try {
    const keysToRemove: string[] = [];
    for (let i = 0; i < window.sessionStorage.length; i += 1) {
      const key = window.sessionStorage.key(i);
      if (key?.startsWith(DRAFT_PREFIX)) keysToRemove.push(key);
    }
    for (const key of keysToRemove) {
      window.sessionStorage.removeItem(key);
    }
  } catch {
    // Ignore storage errors.
  }
}
