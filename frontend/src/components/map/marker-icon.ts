import { divIcon, type DivIcon } from "leaflet";

import { cn } from "@/lib/cn";

import type { MarkerColor } from "./types";

// Written out in full so Tailwind can find the class names.
const colorClasses: Record<MarkerColor, string> = {
  lagoon: "text-lagoon",
  sky: "text-sky",
  aqua: "text-aqua",
  sun: "text-sun",
  sage: "text-sage",
  apricot: "text-apricot",
  blush: "text-blush",
};

const PIN =
  '<svg viewBox="0 0 28 36" aria-hidden="true" focusable="false">' +
  '<path d="M14 1C6.8 1 1 6.7 1 13.8 1 23.2 14 35 14 35s13-11.8 13-21.2C27 6.7 21.2 1 14 1Z" ' +
  'fill="currentColor" stroke="var(--color-ink)" stroke-width="2"/>' +
  '<circle cx="14" cy="14" r="4.5" fill="var(--color-ivory)" stroke="var(--color-ink)" stroke-width="1.5"/>' +
  "</svg>";

export function markerIcon(color: MarkerColor, selected: boolean): DivIcon {
  const [width, height] = selected ? [36, 46] : [28, 36];
  return divIcon({
    html: PIN,
    className: cn("map-pin", colorClasses[color], selected && "map-pin--selected"),
    iconSize: [width, height],
    iconAnchor: [width / 2, height],
    popupAnchor: [0, -height + 4],
  });
}
