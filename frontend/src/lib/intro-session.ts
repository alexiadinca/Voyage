/**
 * App-level tracking for the Home intro animation.
 *
 * The intro plays once per tab session, and only when that session starts on Home.
 * `startIntroSession` runs as an inline <head> script on every full page load, before
 * first paint. On the first load of a tab session it records the entry route and marks
 * the intro as consumed in sessionStorage. Every later load (refresh, back/forward with
 * a reload, a session that started elsewhere) finds the entry route already set and
 * leaves the hero in its final state.
 *
 * Client-side navigations never run the script again; `IntroController` removes the
 * play flag as soon as the route leaves Home, so returning to Home shows the final hero.
 */

export const INTRO_STORAGE_KEYS = {
  entryRoute: "voyage:entry-route",
  intro: "voyage:intro",
} as const;

/** Attribute set on <html> while the intro plays. The CSS animation keys off it. */
export const INTRO_ATTRIBUTE = "data-voyage-intro";

/** Total length of the intro animation, matched by globals.css. */
export const INTRO_DURATION_MS = 900;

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
    if (storage.getItem(entryKey) !== null) return;

    const path = window.location.pathname;
    storage.setItem(entryKey, path);

    if (path !== "/") {
      storage.setItem(introKey, "skipped");
      return;
    }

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
