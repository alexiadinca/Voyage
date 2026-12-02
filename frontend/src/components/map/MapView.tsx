"use client";

import dynamic from "next/dynamic";
import { useLayoutEffect, useState } from "react";

import { cn } from "@/lib/cn";

import type { MapViewProps } from "./types";

// Leaflet needs `window`, so the map is never rendered on the server.
const LeafletMap = dynamic(() => import("./LeafletMap"), {
  ssr: false,
  loading: () => (
    <div
      role="status"
      className="bg-sky/30 rounded-card text-ink/75 flex h-full items-center justify-center"
    >
      Loading map…
    </div>
  ),
});

/** Reusable map with category markers and popups, for cities now and places later. */
export function MapView({ className, ...props }: MapViewProps) {
  const [generation, setGeneration] = useState(0);

  // Next.js hides a page instead of unmounting it when you navigate away. That runs effect
  // cleanups, which destroys the Leaflet map, so a new one is created for the next visit.
  useLayoutEffect(() => () => setGeneration((current) => current + 1), []);

  return (
    <div className={cn("relative", className)}>
      <LeafletMap key={generation} {...props} className="h-full" />
    </div>
  );
}
