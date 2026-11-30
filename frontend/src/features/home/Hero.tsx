import Image from "next/image";
import type { CSSProperties } from "react";

import { Container } from "@/components/layout/Container";
import { buttonStyles } from "@/components/ui/Button";

import { ArrowDownIcon } from "./icons";
// Photography from Unsplash, free to use under the Unsplash License.
import heroPhoto from "./images/hero-vernazza.jpg";
import { GET_STARTED_ID } from "./StartPaths";

const delay = (ms: number) => ({ "--intro-delay": `${ms}ms` }) as CSSProperties;

export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative overflow-x-clip">
      <div
        aria-hidden="true"
        className="hero-wash pointer-events-none absolute top-8 -left-24 h-[40rem] w-[48rem] max-lg:-left-56 max-lg:h-[30rem] max-lg:opacity-80"
      />
      <Container className="grid pt-10 pb-16 sm:pt-16 lg:min-h-[max(44rem,calc(100svh-4.5rem))] lg:grid-cols-2 lg:items-center lg:py-24">
        <div className="relative z-10 lg:pr-8">
          <p
            className="intro-rise text-lagoon text-sm font-semibold tracking-[0.14em] uppercase"
            style={delay(0)}
          >
            Personal travel planning
          </p>
          <h1
            id="hero-title"
            className="intro-rise text-ink mt-5 font-serif text-[2.75rem] leading-[1.04] tracking-[-0.015em] text-balance sm:text-[3.75rem] lg:text-[3.75rem] xl:text-[4.5rem]"
            style={delay(80)}
          >
            Where will your curiosity take you?
          </h1>
          <p
            className="intro-rise text-ink/80 mt-6 max-w-[34rem] text-lg leading-relaxed sm:text-xl"
            style={delay(200)}
          >
            Discover a destination that fits you, or turn a place you already love into a day-by-day
            trip.
          </p>
          <div
            className="intro-rise mt-10 flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-6"
            style={delay(320)}
          >
            <a
              href={`#${GET_STARTED_ID}`}
              className={buttonStyles({ size: "lg", className: "group px-8 max-sm:w-full" })}
            >
              Let&rsquo;s get started
              <ArrowDownIcon className="size-4 transition-transform duration-200 group-hover:translate-y-0.5 motion-reduce:transition-none" />
            </a>
            <a
              href="#how-it-works"
              className="text-ink/80 hover:text-ink focus-visible:outline-ink rounded-control inline-flex min-h-12 items-center justify-center px-2 font-semibold underline decoration-transparent underline-offset-4 transition-colors duration-150 hover:decoration-current focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              See how Voyage works
            </a>
          </div>
        </div>

        <figure className="relative mt-12 lg:absolute lg:inset-y-0 lg:right-0 lg:left-[calc(50%+2.5rem)] lg:mt-0 lg:pt-8 lg:pb-20">
          <div className="hero-stage rounded-card bg-sky relative aspect-[4/5] overflow-hidden sm:aspect-[16/11] lg:aspect-auto lg:h-full lg:rounded-r-none">
            <div className="hero-intro" aria-hidden="true">
              <div className="hero-intro__sky">
                <span className="hero-intro__halo" />
                <span className="hero-intro__sun" />
              </div>
              <div className="hero-intro__sea" />
              <span className="hero-intro__haze" />
              <span className="hero-intro__glint" />
              <span className="hero-intro__horizon" />
            </div>
            <div className="hero-iris absolute inset-0">
              <Image
                src={heroPhoto}
                alt="The village of Vernazza on a rocky headland above a turquoise sea, with yellow flowers in the foreground"
                fill
                preload
                placeholder="blur"
                sizes="(min-width: 1024px) 50vw, 100vw"
                className="hero-photo object-cover object-[50%_62%]"
              />
            </div>
          </div>

          <figcaption className="hero-caption text-ink/70 mt-3 flex items-center gap-3 text-sm lg:absolute lg:right-12 lg:bottom-7 lg:mt-0">
            <span aria-hidden="true" className="bg-ink/30 h-px w-8" />
            Vernazza, Cinque Terre
          </figcaption>
        </figure>
      </Container>
    </section>
  );
}
