import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { INTRO_ATTRIBUTE, INTRO_SESSION_SCRIPT, INTRO_STORAGE_KEYS } from "./intro-session";

type NavigationType = "navigate" | "reload" | "back_forward";

/** Runs the exact inline script that ships in the root layout, for a full page load. */
function loadPage(path: string, type: NavigationType = "navigate") {
  window.history.replaceState(null, "", path);
  document.documentElement.removeAttribute(INTRO_ATTRIBUTE);
  window.__voyageIntroActive = undefined;
  vi.spyOn(performance, "getEntriesByType").mockReturnValue([
    { type } as unknown as PerformanceEntry,
  ]);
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
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("plays on the first load of a tab session that starts on Home", () => {
    loadPage("/");
    expect(playing()).toBe(true);
    expect(window.__voyageIntroActive).toBe(true);
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.entryRoute)).toBe("/");
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.intro)).toBe("played");
  });

  it("plays again when Home is refreshed", () => {
    loadPage("/");
    loadPage("/", "reload");
    expect(playing()).toBe(true);
  });

  it("does not play on a back/forward load", () => {
    loadPage("/");
    loadPage("/profile");
    loadPage("/", "back_forward");
    expect(playing()).toBe(false);
  });

  it("skips the intro when the session started on another route", () => {
    loadPage("/profile");
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.entryRoute)).toBe("/profile");
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.intro)).toBe("skipped");

    loadPage("/");
    expect(playing()).toBe(false);
  });

  it("still plays on a refresh of Home in a session that started elsewhere", () => {
    loadPage("/profile");
    loadPage("/", "reload");
    expect(playing()).toBe(true);
  });

  it("shows the static final frame when reduced motion is requested", () => {
    mockReducedMotion(true);
    loadPage("/");
    expect(playing()).toBe(false);
    expect(sessionStorage.getItem(INTRO_STORAGE_KEYS.intro)).toBe("reduced-motion");
  });

  it("falls back to the final hero when sessionStorage is unavailable", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => loadPage("/")).not.toThrow();
    expect(playing()).toBe(false);
  });
});
