import Link from "next/link";

import { cn } from "@/lib/cn";

type LogoMarkProps = {
  className?: string;
  /** The blush luggage tag. Leave it off at small sizes, where it crowds the handle. */
  withTag?: boolean;
};

/** Sky-blue suitcase with a sun-yellow globe and sage land on its front panel. */
export function LogoMark({ className, withTag = false }: LogoMarkProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      aria-hidden="true"
      focusable="false"
      className={cn("shrink-0", className)}
    >
      <path
        d="M11.5 9.5V6.75A2.75 2.75 0 0 1 14.25 4h3.5a2.75 2.75 0 0 1 2.75 2.75V9.5"
        fill="none"
        className="stroke-sky"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      {withTag && (
        <g className="fill-blush">
          <path d="M20.5 6.5l3.2 1.7" className="stroke-blush" strokeWidth="1" fill="none" />
          <rect x="23" y="6.6" width="4" height="2.8" rx="0.8" transform="rotate(28 25 8)" />
        </g>
      )}
      <rect x="3" y="9" width="26" height="21" rx="5.5" className="fill-sky" />
      <circle cx="16" cy="19.5" r="6.6" className="fill-sun" />
      <g className="fill-sage stroke-sage" strokeWidth="0.6" strokeLinejoin="round">
        <path d="M11 17.6l1.6-2.5 2.5-.9 1.4 1.3-.9 1.7.8 1.6-1.4 1.8-1.8-.6-1 1.2-1.8-1z" />
        <path d="M18 22l2.2-1.2 1.4 1.2-1.2 1.9-2 .6-1.1-1.2z" />
      </g>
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
      <LogoMark className="size-8" />
      <span className="text-[1.375rem] leading-none font-semibold tracking-tight">Voyage</span>
    </Link>
  );
}
