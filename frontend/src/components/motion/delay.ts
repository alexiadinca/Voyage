import type { CSSProperties } from "react";

/** Inline style that sets an `.anim-*` element's start delay (see globals.css). */
export function delay(ms: number): CSSProperties {
  return { "--d": `${ms}ms` } as CSSProperties;
}
