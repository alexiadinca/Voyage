/**
 * App-level tracking for the Home intro animation.
 *
 * `startIntroSession` runs as an inline script on every full page load, before first paint.
 * It records the tab session's entry route in sessionStorage, then decides whether the intro
 * plays on this load:
 *
 * - Fresh tab session that starts on Home: plays.
 * - Refresh of Home: plays again.
 * - Session that started on another route, then a typed or linked full load of Home: skipped.
 * - Back/forward that reloads the document: skipped.
 * - Reduced motion: skipped (static final frame).
 *
 * Client-side navigations never run the script; `IntroController` removes the play flag as
 * soon as the route leaves Home, so returning to Home shows the final hero.
 */

export const INTRO_STORAGE_KEYS = {
  entryRoute: "voyage:entry-route",
  intro: "voyage:intro",
} as const;

/** Attribute set on <html> while the intro plays. The CSS animation keys off it. */
export const INTRO_ATTRIBUTE = "data-voyage-intro";

/** Total length of the intro sequence, matched by globals.css. */
export const INTRO_DURATION_MS = 2100;

export type IntroOutcome = "played" | "reduced-motion" | "skipped";

declare global {
  interface Window {
    /** True from the inline script until the intro has finished or the route left Home. */
    __voyageIntroActive?: boolean;
  }
}

/**
 * Serialized into the inline script, so it must stay self-contained:
 * no imports, no closures over module values, only browser globals.
 */
export function startIntroSession(entryKey: string, introKey: string, attribute: string): void {
  try {
    const storage = window.sessionStorage;
    const path = window.location.pathname;
    const firstLoad = storage.getItem(entryKey) === null;
    if (firstLoad) storage.setItem(entryKey, path);

    if (path !== "/") {
      if (firstLoad) storage.setItem(introKey, "skipped");
      return;
    }

    const entries =
      typeof performance.getEntriesByType === "function"
        ? performance.getEntriesByType("navigation")
        : [];
    const navigationType = entries.length
      ? (entries[0] as PerformanceNavigationTiming).type
      : "navigate";
    const play = navigationType === "reload" || (firstLoad && navigationType === "navigate");
    if (!play) return;

    const reduceMotion =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    storage.setItem(introKey, reduceMotion ? "reduced-motion" : "played");
    if (reduceMotion) return;

    window.__voyageIntroActive = true;
    document.documentElement.setAttribute(attribute, "play");
  } catch {
    // sessionStorage unavailable (privacy mode, disabled storage): show the final hero.
  }
}

export const INTRO_SESSION_SCRIPT = `(${startIntroSession.toString()})(${[
  INTRO_STORAGE_KEYS.entryRoute,
  INTRO_STORAGE_KEYS.intro,
  INTRO_ATTRIBUTE,
]
  .map((value) => JSON.stringify(value))
  .join(",")});`;
