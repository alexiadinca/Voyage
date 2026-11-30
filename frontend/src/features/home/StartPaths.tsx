import Image, { type StaticImageData } from "next/image";

import { Container } from "@/components/layout/Container";
import type { TravelFlow } from "@/lib/selected-flow";

import { EntryButton } from "./EntryButton";
import amalfiPhoto from "./images/path-amalfi.jpg";
import lisbonPhoto from "./images/path-lisbon.jpg";

type Path = {
  flow: TravelFlow;
  question: string;
  title: string;
  steps: string[];
  photo: StaticImageData;
  alt: string;
};

const paths: Path[] = [
  {
    flow: "discover",
    question: "Still deciding?",
    title: "Find a destination that fits you",
    steps: [
      "Take the nine-question travel quiz",
      "Set your dates, budget and number of travelers",
      "Compare destinations ranked for your profile",
      "Choose one and build your itinerary",
    ],
    photo: amalfiPhoto,
    alt: "Pastel houses stacked on a green cliff above a turquoise bay with small boats",
  },
  {
    flow: "plan",
    question: "Have a place in mind?",
    title: "Plan the trip you already imagine",
    steps: [
      "Choose one of the supported destinations",
      "Set your dates, budget and number of travelers",
      "Explore recommended places on the map",
      "Personalize your itinerary with the AI assistant",
    ],
    photo: lisbonPhoto,
    alt: "A yellow tram passing arcaded buildings on a sunny square in Lisbon",
  },
];

export function StartPaths() {
  return (
    <section aria-labelledby="paths-title" className="py-24 lg:py-36">
      <Container>
        <div className="reveal max-w-3xl">
          <p className="text-lagoon text-sm font-semibold tracking-[0.14em] uppercase">
            Two ways to begin
          </p>
          <h2
            id="paths-title"
            className="text-ink mt-4 text-[2.25rem] leading-[1.1] font-semibold tracking-tight text-balance sm:text-5xl"
          >
            Start from a question, or from a place
          </h2>
          <p className="text-ink/80 mt-5 text-lg leading-relaxed sm:text-xl">
            Both paths begin with an account and a short travel profile, so every recommendation
            fits you from the first screen.
          </p>
        </div>

        <ul className="mt-16 grid gap-8 lg:mt-20 lg:grid-cols-2 lg:gap-10">
          {paths.map(({ flow, question, title, steps, photo, alt }) => (
            <li
              key={flow}
              className="reveal rounded-card border-ink/10 bg-ivory flex flex-col overflow-hidden border"
            >
              <div className="relative aspect-[16/10] overflow-hidden">
                <Image
                  src={photo}
                  alt={alt}
                  fill
                  sizes="(min-width: 1024px) 560px, 100vw"
                  placeholder="blur"
                  className="object-cover transition-transform duration-700 ease-out hover:scale-[1.03] motion-reduce:transition-none"
                />
              </div>
              <div className="flex flex-1 flex-col p-6 sm:p-10">
                <p id={`path-${flow}`} className="text-lagoon text-sm font-semibold">
                  {question}
                </p>
                <h3 className="text-ink mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
                  {title}
                </h3>
                <ol className="mt-6 mb-10 space-y-4">
                  {steps.map((step, i) => (
                    <li key={step} className="text-ink/85 flex gap-4">
                      <span className="bg-sky/60 text-ink flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold">
                        {i + 1}
                      </span>
                      <span className="pt-0.5">{step}</span>
                    </li>
                  ))}
                </ol>
                <EntryButton
                  flow={flow}
                  describedBy={`path-${flow}`}
                  className="mt-auto self-start max-sm:w-full"
                />
              </div>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}
