"use client";

import { useEffect, useRef, type ComponentProps } from "react";

type InViewProps = ComponentProps<"div"> & {
  /** Share of the element that must be visible before its animations start. */
  threshold?: number;
};

/**
 * Starts the `.anim-*` animations inside it once it scrolls into view (see globals.css).
 *
 * Content is fully visible before hydration and when the traveler prefers reduced motion:
 * the wrapper only opts into the hidden starting state (`data-observe`) once it knows it
 * can animate, then sets `data-inview` the first time it becomes visible.
 */
export function InView({ threshold = 0.3, ...props }: InViewProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    if (!("IntersectionObserver" in window)) return;

    element.setAttribute("data-observe", "");
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        element.setAttribute("data-inview", "");
        observer.disconnect();
      },
      { threshold, rootMargin: "0px 0px -8% 0px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [threshold]);

  return <div ref={ref} {...props} />;
}
