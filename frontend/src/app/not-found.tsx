import type { Metadata } from "next";

import { Container } from "@/components/layout/Container";
import { ButtonLink } from "@/components/ui/Button";

export const metadata: Metadata = {
  title: "Page not found – Voyage",
};

/**
 * Replaces Next's built-in 404. The built-in page injects a global stylesheet that paints
 * the body black in dark mode, and it stays in the document after client navigation,
 * which turned Home black too.
 */
export default function NotFound() {
  return (
    <section aria-labelledby="not-found-title" className="relative isolate overflow-hidden">
      <div
        aria-hidden="true"
        className="from-sky/45 via-sky/15 absolute inset-x-0 top-0 -z-10 h-80 bg-linear-to-b to-transparent"
      />
      <Container className="flex justify-center py-16 sm:py-24">
        <div className="max-w-prose text-center">
          <p className="text-lagoon text-sm font-semibold tracking-[0.2em] uppercase">404</p>
          <h1
            id="not-found-title"
            className="text-ink mt-3 text-[1.75rem] leading-tight font-semibold sm:text-4xl"
          >
            This page is not on the map yet
          </h1>
          <p className="text-ink/75 mt-4">
            The page you are looking for does not exist or is still being built.
          </p>
          <div className="mt-8 flex justify-center">
            <ButtonLink href="/" size="lg">
              Back to Home
            </ButtonLink>
          </div>
        </div>
      </Container>
    </section>
  );
}
