import Image from "next/image";
import type { CSSProperties } from "react";

import { Container } from "@/components/layout/Container";

import { HeroActions } from "./HeroActions";
import { ArrowDownIcon } from "./icons";
// Photography from Unsplash, free to use under the Unsplash License.
import heroPhoto from "./images/hero-vernazza.jpg";
import insetPhoto from "./images/inset-mykonos.jpg";

const delay = (ms: number) => ({ "--intro-delay": `${ms}ms` }) as CSSProperties;

export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative overflow-x-clip">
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
          <div className="intro-rise mt-10 max-w-[34rem]" style={delay(320)}>
            <HeroActions />
          </div>
          <a
            href="#how-it-works"
            className="intro-rise text-ink/75 hover:text-ink focus-visible:outline-ink rounded-control group mt-14 hidden min-h-11 items-center gap-3 text-sm font-semibold transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-4 lg:inline-flex"
            style={delay(440)}
          >
            <span className="border-ink/20 group-hover:border-ink/40 flex size-11 items-center justify-center rounded-full border transition-colors duration-150">
              <ArrowDownIcon className="size-4" />
            </span>
            See how Voyage works
          </a>
        </div>

        <figure className="relative mt-12 lg:absolute lg:inset-y-0 lg:right-0 lg:left-[calc(50%+2.5rem)] lg:mt-0 lg:pt-8 lg:pb-20">
          <div className="hero-stage rounded-card bg-sky relative aspect-[4/5] overflow-hidden sm:aspect-[16/11] lg:aspect-auto lg:h-full lg:rounded-r-none">
            <div className="hero-intro" aria-hidden="true">
              <div className="hero-intro__sky">
                <span className="hero-intro__sun" />
              </div>
              <div className="hero-intro__sea" />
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

          <div className="hero-inset rounded-card border-ivory shadow-float absolute bottom-32 -left-14 hidden aspect-[4/5] w-[min(32%,15rem)] overflow-hidden border-[6px] lg:block">
            <Image
              src={insetPhoto}
              alt="Whitewashed waterfront houses beside a calm blue sea on a sunny day"
              fill
              sizes="240px"
              className="object-cover"
            />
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
