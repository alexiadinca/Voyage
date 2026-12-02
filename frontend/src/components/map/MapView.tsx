"use client";

import dynamic from "next/dynamic";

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
  return (
    <div className={cn("relative", className)}>
      <LeafletMap {...props} className="h-full" />
    </div>
  );
}
