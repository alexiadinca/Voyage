"use client";

import { usePathname } from "next/navigation";
import { useLayoutEffect } from "react";

import { INTRO_ATTRIBUTE, INTRO_DURATION_MS } from "@/lib/intro-session";

/**
 * Keeps the intro flag on <html> in sync with client-side navigation.
 * The decision itself is made once per tab session by the inline script in the root layout.
 */
export function IntroController() {
  const pathname = usePathname();

  useLayoutEffect(() => {
    const root = document.documentElement;

    if (pathname !== "/" || !window.__voyageIntroActive) {
      window.__voyageIntroActive = false;
      root.removeAttribute(INTRO_ATTRIBUTE);
      return;
    }

    // React's dev Strict Mode remount resets <html> attributes; restore the flag.
    if (!root.hasAttribute(INTRO_ATTRIBUTE)) root.setAttribute(INTRO_ATTRIBUTE, "play");

    const timer = window.setTimeout(() => {
      window.__voyageIntroActive = false;
      root.removeAttribute(INTRO_ATTRIBUTE);
    }, INTRO_DURATION_MS + 200);

    return () => window.clearTimeout(timer);
  }, [pathname]);

  return null;
}
