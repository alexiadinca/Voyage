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

function numberedPinSvg(order: number): string {
  return (
    '<svg viewBox="0 0 28 36" aria-hidden="true" focusable="false">' +
    '<path d="M14 1C6.8 1 1 6.7 1 13.8 1 23.2 14 35 14 35s13-11.8 13-21.2C27 6.7 21.2 1 14 1Z" ' +
    'fill="currentColor" stroke="var(--color-ink)" stroke-width="2"/>' +
    '<circle cx="14" cy="13.5" r="8" fill="var(--color-ivory)" stroke="var(--color-ink)" stroke-width="1.5"/>' +
    `<text x="14" y="17" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--color-ink)">${Math.trunc(order)}</text>` +
    "</svg>"
  );
}

export function markerIcon(color: MarkerColor, selected: boolean, order?: number): DivIcon {
  const hasOrder = typeof order === "number" && Number.isFinite(order);
  const [width, height] = hasOrder
    ? selected
      ? [38, 48]
      : [30, 38]
    : selected
      ? [36, 46]
      : [28, 36];
  return divIcon({
    html: hasOrder ? numberedPinSvg(order) : PIN,
    className: cn("map-pin", colorClasses[color], selected && "map-pin--selected"),
    iconSize: [width, height],
    iconAnchor: [width / 2, height],
    popupAnchor: [0, -height + 4],
  });
}
