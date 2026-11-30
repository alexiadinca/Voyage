import Image from "next/image";

import { Container } from "@/components/layout/Container";

import { SparkIcon } from "./icons";
import portoPhoto from "./images/band-porto.jpg";

const pillars = [
  {
    title: "Recommendations that learn your taste",
    body: "A trained model scores each destination and place against your travel profile, so two travelers with different interests see different results.",
  },
  {
    title: "A planner that listens",
    body: "Ask the AI assistant to swap a place, slow a day down or fit in something new. Voyage checks every change before it reaches your itinerary.",
  },
  {
    title: "Planning, not booking",
    body: "Voyage helps you decide where to go and how to spend each day. You stay free to book wherever you like.",
  },
];

export function Personalization() {
  return (
    <section aria-labelledby="personal-title" className="bg-lagoon text-ivory">
      <Container className="py-24 lg:py-36">
        <div className="reveal max-w-4xl">
          <SparkIcon className="text-sun size-8" />
          <h2
            id="personal-title"
            className="mt-6 text-[2rem] leading-[1.15] font-semibold tracking-tight text-balance sm:text-5xl sm:leading-[1.1]"
          >
            Every suggestion is chosen for you, not for everyone.
          </h2>
        </div>
        <ul className="mt-16 grid gap-10 md:grid-cols-3 md:gap-12 lg:mt-20">
          {pillars.map(({ title, body }) => (
            <li key={title} className="reveal border-ivory/20 border-t pt-6">
              <h3 className="text-xl font-semibold tracking-tight text-balance">{title}</h3>
              <p className="text-ivory/80 mt-3 leading-relaxed">{body}</p>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}

/** Full-width panorama between sections, with a gentle scroll parallax where supported. */
export function PhotoBand() {
  return (
    <figure className="bg-ivory">
      <div className="relative h-[62svh] max-h-[46rem] min-h-[22rem] overflow-hidden">
        <Image
          src={portoPhoto}
          alt="Colorful riverside houses and traditional wooden boats along the Douro in Porto under a clear blue sky"
          fill
          sizes="100vw"
          placeholder="blur"
          className="parallax object-cover"
        />
      </div>
      <Container>
        <figcaption className="text-ink/70 flex items-center gap-3 py-4 text-sm">
          <span aria-hidden="true" className="bg-ink/30 h-px w-8" />
          Porto, Portugal
        </figcaption>
      </Container>
    </figure>
  );
}
