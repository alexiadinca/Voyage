"use client";

import { useId, useState, type ReactNode, type TransitionEvent } from "react";

import { cn } from "@/lib/cn";

type AccountSectionProps = {
  title: string;
  /** One line under the title that stays visible while the section is collapsed. */
  summary?: ReactNode;
  /** When false the content is always shown and there is no expand control. */
  collapsible?: boolean;
  defaultOpen?: boolean;
  children: ReactNode;
};

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * One row of the account page: a serif title, a summary line and, when collapsible, a chevron
 * that expands the content in place. The whole header row is the hit area; the button inside the
 * heading carries the accessible name and state.
 */
export function AccountSection({
  title,
  summary,
  collapsible = true,
  defaultOpen = false,
  children,
}: AccountSectionProps) {
  const id = useId();
  const headingId = `${id}-heading`;
  const panelId = `${id}-panel`;

  const [open, setOpen] = useState(!collapsible || defaultOpen);
  // Content stays clipped while it animates, then overflow opens up so card shadows show.
  const [settled, setSettled] = useState(open);

  function toggle() {
    const next = !open;
    setOpen(next);
    setSettled(prefersReducedMotion() ? next : false);
  }

  function handleTransitionEnd(event: TransitionEvent<HTMLDivElement>) {
    if (event.target === event.currentTarget) setSettled(open);
  }

  const titleClass =
    "text-ink font-serif text-[1.625rem] leading-tight tracking-tight sm:text-[1.875rem]";

  return (
    <section aria-labelledby={headingId} className="border-ink/12 border-t py-8 first:border-t-0">
      <div
        className={cn(
          "relative flex items-center justify-between gap-6",
          collapsible &&
            "rounded-control has-[button:focus-visible]:outline-ink group outline-offset-8 has-[button:focus-visible]:outline-2",
        )}
      >
        <div className="flex min-w-0 flex-col gap-1.5">
          <h2 id={headingId} className={titleClass}>
            {collapsible ? (
              <button
                type="button"
                aria-expanded={open}
                aria-controls={panelId}
                onClick={toggle}
                // Stretched over the whole header row so the summary and chevron are clickable too.
                className="cursor-pointer text-left outline-none after:absolute after:inset-0 after:z-10 after:content-['']"
              >
                {title}
              </button>
            ) : (
              title
            )}
          </h2>
          {summary && <p className="text-ink/75 text-[0.9375rem]">{summary}</p>}
        </div>

        {collapsible && (
          <span
            aria-hidden="true"
            className={cn(
              "pointer-events-none flex size-11 shrink-0 items-center justify-center rounded-full border transition-[background-color,border-color] duration-150 motion-reduce:transition-none",
              open
                ? "border-lagoon bg-lagoon text-ivory"
                : "border-ink/18 bg-sky/35 text-ink group-hover:border-lagoon/60 group-hover:bg-sky/60",
            )}
          >
            <svg
              viewBox="0 0 20 20"
              fill="none"
              className={cn(
                "size-5 transition-transform duration-300 ease-out motion-reduce:transition-none",
                open && "rotate-180",
              )}
            >
              <path
                d="M5 7.5 10 12.5 15 7.5"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
        )}
      </div>

      <div
        id={panelId}
        role={collapsible ? "region" : undefined}
        aria-labelledby={collapsible ? headingId : undefined}
        inert={!open}
        onTransitionEnd={handleTransitionEnd}
        className="grid transition-[grid-template-rows] duration-300 ease-out motion-reduce:transition-none"
        style={{ gridTemplateRows: open ? "1fr" : "0fr" }}
      >
        <div className={cn("min-h-0", open && settled ? "overflow-visible" : "overflow-hidden")}>
          <div className="pt-7">{children}</div>
        </div>
      </div>
    </section>
  );
}
