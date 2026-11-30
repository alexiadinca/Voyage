import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { INTRO_ATTRIBUTE, INTRO_SESSION_SCRIPT, INTRO_STORAGE_KEYS } from "./intro-session";

/** Runs the exact inline script that ships in the root layout. */
function loadPage(path: string) {
  window.history.replaceState(null, "", path);
  document.documentElement.removeAttribute(INTRO_ATTRIBUTE);
  window.__voyageIntroActive = undefined;
  new Function(INTRO_SESSION_SCRIPT)();
}

function mockReducedMotion(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((query: string) => ({
      matches: reduce && query.includes("reduce"),
      media: query,
    })),
  );
}

const playing = () => document.documentElement.getAttribute(INTRO_ATTRIBUTE) === "play";

describe("intro session script", () => {
  beforeEach(() => {
    sessionStorage.clear();
    mockReducedMotion(false);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("plays on the first load of a tab session that starts on Home", () => {
    loadPage("/");
    expect(playing()).toBe(true);
    expect(window.__voyageIntroActive).toBe(true);
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.entryRoute)).toBe("/");
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.intro)).toBe("played");
  });

  it("does not play again on refresh or back/forward reloads", () => {
    loadPage("/");
    loadPage("/");
    expect(playing()).toBe(false);
  });

  it("skips the intro for the whole session when it starts on another route", () => {
    loadPage("/profile");
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.entryRoute)).toBe("/profile");
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.intro)).toBe("skipped");

    loadPage("/");
    expect(playing()).toBe(false);
  });

  it("shows the static final frame when reduced motion is requested", () => {
    mockReducedMotion(true);
    loadPage("/");
    expect(playing()).toBe(false);
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.intro)).toBe("reduced-motion");
  });

  it("falls back to the final hero when sessionStorage is unavailable", () => {
    const getItem = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => loadPage("/")).not.toThrow();
    expect(playing()).toBe(false);
    getItem.mockRestore();
  });
});
