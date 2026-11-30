import Image from "next/image";

import { Container } from "@/components/layout/Container";

import { HeroActions } from "./HeroActions";
// Unsplash photo 1533105079780-92b9be482077, free to use under the Unsplash License.
import heroPhoto from "./images/hero-coast.jpg";

export function Hero() {
  return (
    <section aria-labelledby="hero-title">
      <Container className="grid items-center gap-10 pt-10 pb-12 sm:pt-14 lg:grid-cols-[minmax(0,11fr)_minmax(0,9fr)] lg:gap-16 lg:pt-16 lg:pb-20">
        <div className="max-w-prose">
          <h1
            id="hero-title"
            className="text-ink font-serif text-[2.5rem] leading-[1.08] tracking-[-0.01em] text-balance sm:text-[3.25rem] lg:text-[4rem]"
          >
            Where will your curiosity take you?
          </h1>
          <p className="text-ink/80 mt-5 max-w-[32rem] text-lg leading-relaxed">
            Discover a destination that fits you, or turn a place you already love into a day-by-day
            trip.
          </p>
          <div className="mt-10">
            <HeroActions />
          </div>
        </div>

        <div className="rounded-card bg-sky relative aspect-[4/3] overflow-hidden sm:aspect-[16/10] lg:aspect-[4/5]">
          <Image
            src={heroPhoto}
            alt="Sunlit whitewashed steps leading down to a deep blue sea under a clear sky"
            fill
            preload
            placeholder="blur"
            sizes="(min-width: 1200px) 500px, (min-width: 1024px) 42vw, 100vw"
            className="hero-photo object-cover object-[50%_45%]"
          />
          <div className="hero-intro" aria-hidden="true">
            <div className="hero-intro__sky">
              <span className="hero-intro__sun" />
            </div>
            <div className="hero-intro__sea" />
          </div>
        </div>
      </Container>
    </section>
  );
}
