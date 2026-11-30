import type { Metadata, Viewport } from "next";
import { DM_Sans, DM_Serif_Text } from "next/font/google";
import { Suspense } from "react";

import { IntroController } from "@/components/intro/IntroController";
import { IntroSessionScript } from "@/components/intro/IntroSessionScript";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { SessionProvider } from "@/lib/session/SessionProvider";

import "./globals.css";

const dmSans = DM_Sans({
  variable: "--font-dm-sans",
  subsets: ["latin"],
});

const dmSerifText = DM_Serif_Text({
  variable: "--font-dm-serif",
  subsets: ["latin"],
  weight: "400",
});

export const metadata: Metadata = {
  title: "Voyage – AI Travel Planner",
  description:
    "Discover a destination that fits you, or turn a place you already love into a day-by-day trip.",
};

export const viewport: Viewport = {
  themeColor: "#174F59",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${dmSans.variable} ${dmSerifText.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <body className="bg-ivory text-ink flex min-h-full flex-col font-sans">
        {/* Records the tab session's entry route and intro state before first paint. */}
        <IntroSessionScript />
        <a
          href="#main"
          className="rounded-control bg-ivory text-ink focus:outline-ink sr-only px-4 py-3 font-semibold focus:not-sr-only focus:fixed focus:top-3 focus:left-4 focus:z-50 focus:outline-2 focus:outline-offset-2"
        >
          Skip to content
        </a>
        <SessionProvider>
          <Suspense fallback={null}>
            <IntroController />
          </Suspense>
          <SiteHeader />
          <main id="main" className="flex-1">
            {children}
          </main>
          <SiteFooter />
        </SessionProvider>
      </body>
    </html>
  );
}
