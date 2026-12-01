import type { ReactNode } from "react";

import { Container } from "@/components/layout/Container";

type AuthLayoutProps = {
  title: string;
  description: string;
  children: ReactNode;
  /** Line under the card, such as "Already have an account? Log in". */
  footer?: ReactNode;
};

/** Narrow centered card shared by the Log in and Register pages. */
export function AuthLayout({ title, description, children, footer }: AuthLayoutProps) {
  return (
    <section aria-labelledby="auth-title" className="relative isolate overflow-hidden">
      {/* Soft sky wash behind the card; decorative only. */}
      <div
        aria-hidden="true"
        className="from-sky/45 via-sky/15 absolute inset-x-0 top-0 -z-10 h-80 bg-linear-to-b to-transparent"
      />
      <Container className="flex justify-center py-12 sm:py-16 lg:py-20">
        <div className="w-full max-w-md">
          <div className="rounded-card bg-ivory shadow-float border-ink/10 overflow-hidden border">
            <div aria-hidden="true" className="sunrise-stripe h-1.5" />
            <div className="px-5 py-8 sm:px-8 sm:py-10">
              <h1 id="auth-title" className="text-ink text-[1.75rem] leading-tight font-semibold">
                {title}
              </h1>
              <p className="text-ink/75 mt-2">{description}</p>
              <div className="mt-8">{children}</div>
            </div>
          </div>
          {footer && <p className="text-ink/80 mt-6 text-center">{footer}</p>}
        </div>
      </Container>
    </section>
  );
}

/** Underlined body-copy link in lagoon, per the guidelines. */
export const authLinkStyles =
  "font-semibold text-lagoon underline underline-offset-4 decoration-lagoon/40 hover:decoration-lagoon " +
  "transition-colors duration-150 motion-reduce:transition-none " +
  "rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";
