"use client";

import { useServerInsertedHTML } from "next/navigation";
import { useRef } from "react";

import { INTRO_SESSION_SCRIPT } from "@/lib/intro-session";

/**
 * Inserts the intro session script into the server HTML so it runs before first paint.
 * It only ever runs on full page loads, which is exactly when a tab session can start.
 */
export function IntroSessionScript() {
  const inserted = useRef(false);

  useServerInsertedHTML(() => {
    if (inserted.current) return null;
    inserted.current = true;
    return <script dangerouslySetInnerHTML={{ __html: INTRO_SESSION_SCRIPT }} />;
  });

  return null;
}
