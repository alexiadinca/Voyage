import Link from "next/link";

import { cn } from "@/lib/cn";

type LogoMarkProps = {
  className?: string;
  /** The blush luggage tag. Leave it off at small sizes, where it crowds the handle. */
  withTag?: boolean;
};

/**
 * Sky-blue suitcase (handle, lid seam, clasps and side straps) carrying a sun-yellow globe
 * with sage land, meridians and an ivory flight arc. Keep in step with the favicon in
 * src/app/icon.svg (regenerate the PNG/ICO versions with scripts/generate-icons.mjs).
 */
export function LogoMark({ className, withTag = false }: LogoMarkProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      aria-hidden="true"
      focusable="false"
      className={cn("shrink-0", className)}
    >
      {/* Handle */}
      <path
        d="M11.5 9V6.6A2.6 2.6 0 0 1 14.1 4h3.8a2.6 2.6 0 0 1 2.6 2.6V9"
        fill="none"
        className="stroke-sky"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      {withTag && (
        <g className="fill-blush">
          <path d="M20.5 6.5l3.2 1.7" className="stroke-blush" strokeWidth="1" fill="none" />
          <rect x="23" y="6.6" width="4" height="2.8" rx="0.8" transform="rotate(28 25 8)" />
        </g>
      )}
      {/* Body, lid seam, clasps and side straps */}
      <rect x="3" y="8.5" width="26" height="21" rx="5.5" className="fill-sky" />
      <g className="fill-lagoon stroke-lagoon">
        <path d="M3.4 12.6h25.2" strokeWidth="0.7" opacity="0.28" fill="none" />
        <rect x="6.2" y="11.4" width="2.6" height="2.4" rx="0.7" opacity="0.45" stroke="none" />
        <rect x="23.2" y="11.4" width="2.6" height="2.4" rx="0.7" opacity="0.45" stroke="none" />
        <path
          d="M7.5 15.4v10.8M24.5 15.4v10.8"
          strokeWidth="1.3"
          strokeLinecap="round"
          opacity="0.2"
          fill="none"
        />
      </g>
      {/* Globe */}
      <circle cx="16" cy="20.8" r="6.4" className="fill-sun" />
      <g className="fill-sage">
        <path d="M11.2 18.2l1.7-2.4 2.6-.8 1.3 1.2-.8 1.7.9 1.7-1.5 1.8-1.8-.6-1 1.1-1.6-1z" />
        <path d="M18.2 23.2l2.2-1.2 1.2 1.1-1.2 2-2 .6-1.1-1.3z" />
        <circle cx="19.7" cy="17.3" r="0.85" />
      </g>
      <g className="stroke-lagoon" fill="none" strokeWidth="0.5" opacity="0.32">
        <ellipse cx="16" cy="20.8" rx="2.7" ry="6.4" />
        <path d="M9.8 22.3Q16 24.6 22.2 22.3M10.4 17.6Q16 15.8 21.6 17.6" />
      </g>
      <circle
        cx="16"
        cy="20.8"
        r="6.4"
        fill="none"
        className="stroke-lagoon"
        strokeWidth="0.6"
        opacity="0.4"
      />
      {/* Flight arc around the globe */}
      <path
        d="M7.2 23.4C9.6 27.9 21.2 23.6 24.6 16.9"
        fill="none"
        className="stroke-ivory"
        strokeWidth="0.85"
        strokeLinecap="round"
        strokeDasharray="0.1 1.7"
      />
      <circle cx="24.9" cy="16.3" r="1.05" className="fill-ivory" />
    </svg>
  );
}

/** Symbol plus ivory wordmark, linking home. Used in the header on every page. */
export function Logo({ className }: { className?: string }) {
  return (
    <Link
      href="/"
      aria-label="Voyage home"
      className={cn(
        "rounded-control text-ivory -mx-2 inline-flex min-h-11 items-center gap-2.5 px-2",
        "focus-visible:outline-ivory transition-opacity duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2",
        className,
      )}
    >
      <LogoMark className="size-9" />
      <span className="text-[1.375rem] leading-none font-semibold tracking-tight">Voyage</span>
    </Link>
  );
}
