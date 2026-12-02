import Link from "next/link";

import { LogoMark } from "@/components/brand/Logo";

import { Container } from "./Container";

const groups = [
  {
    title: "Start planning",
    links: [
      { href: "/onboarding", label: "Take the travel quiz" },
      { href: "/destinations", label: "Explore the city map" },
      { href: "/plan", label: "Plan a trip" },
    ],
  },
  {
    title: "Your account",
    links: [
      { href: "/login", label: "Log in" },
      { href: "/register", label: "Register" },
    ],
  },
];

const linkStyles =
  "text-ivory/85 hover:text-ivory rounded-control -mx-1 inline-flex min-h-11 items-center px-1 underline-offset-4 transition-colors duration-150 hover:underline focus-visible:outline-ivory focus-visible:outline-2 focus-visible:outline-offset-2";

export function SiteFooter() {
  return (
    <footer className="bg-lagoon text-ivory">
      <div aria-hidden="true" className="sunrise-stripe h-1.5" />
      <Container className="grid gap-12 py-14 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr] lg:py-20">
        <div className="max-w-sm">
          <p className="flex items-center gap-2.5 text-xl font-semibold tracking-tight">
            <LogoMark className="size-8" />
            Voyage
          </p>
          <p className="text-ivory/80 mt-4 leading-relaxed">
            Discover a destination that fits you, or turn a place you already love into a day-by-day
            trip.
          </p>
        </div>
        {groups.map(({ title, links }) => (
          <nav key={title} aria-label={title}>
            <h2 className="text-ivory/70 text-sm font-semibold">{title}</h2>
            <ul className="mt-3 space-y-1">
              {links.map(({ href, label }) => (
                <li key={href}>
                  <Link href={href} className={linkStyles}>
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </Container>
      <div className="border-ivory/15 border-t">
        <Container className="text-ivory/70 flex flex-col gap-2 py-6 text-sm sm:flex-row sm:justify-between">
          <p>Voyage is a planning tool, not a booking agency.</p>
          <p>Photography from Unsplash.</p>
        </Container>
      </div>
    </footer>
  );
}
