import { Container } from "@/components/layout/Container";
import { delay } from "@/components/motion/delay";
import { InView } from "@/components/motion/InView";
import type { TravelFlow } from "@/lib/selected-flow";

import { EntryButton } from "./EntryButton";
import { PinIcon, SparkIcon } from "./icons";
import { JourneyRoute } from "./illustrations";

/** Anchor that the hero's "Let's get started" button scrolls to. */
export const GET_STARTED_ID = "get-started";

type Path = {
  flow: TravelFlow;
  question: string;
  title: string;
  steps: string[];
  icon: typeof PinIcon;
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
    icon: SparkIcon,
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
    icon: PinIcon,
  },
];

export function StartPaths() {
  return (
    <section
      id={GET_STARTED_ID}
      aria-labelledby="paths-title"
      className="bg-sky/25 scroll-mt-16 pt-16 pb-24 lg:pt-20 lg:pb-32"
    >
      <Container>
        <div className="grid items-end gap-10 lg:grid-cols-[1fr_auto]">
          <InView className="max-w-3xl">
            <p className="anim-rise text-lagoon text-sm font-semibold tracking-[0.14em] uppercase">
              Let&rsquo;s get started
            </p>
            <h2
              id="paths-title"
              className="anim-rise text-ink mt-4 text-[2.25rem] leading-[1.1] font-semibold tracking-tight text-balance sm:text-5xl"
              style={delay(100)}
            >
              Start from a question, or from a place
            </h2>
            <p
              className="anim-rise text-ink/80 mt-5 text-lg leading-relaxed sm:text-xl"
              style={delay(200)}
            >
              Both paths begin with an account and a short travel profile, so every recommendation
              fits you from the first screen.
            </p>
          </InView>
          <JourneyRoute className="max-sm:hidden lg:mb-4" />
        </div>

        <ul className="mt-12 grid gap-6 lg:grid-cols-2 lg:gap-8">
          {paths.map(({ flow, question, title, steps, icon: Icon }, card) => (
            <li key={flow}>
              <InView threshold={0.2} className="h-full">
                <div
                  className="anim-rise rounded-card border-ink/10 bg-ivory shadow-soft flex h-full flex-col border p-6 sm:p-9"
                  style={delay(card * 150)}
                >
                  <div className="flex items-center gap-4">
                    <span
                      className="anim-pop bg-sky text-lagoon flex size-12 shrink-0 items-center justify-center rounded-full"
                      style={delay(250 + card * 150)}
                    >
                      <Icon className="size-6" />
                    </span>
                    <div>
                      <p id={`path-${flow}`} className="text-lagoon text-sm font-semibold">
                        {question}
                      </p>
                      <h3 className="text-ink mt-0.5 text-xl font-semibold tracking-tight text-balance sm:text-2xl">
                        {title}
                      </h3>
                    </div>
                  </div>
                  <ol className="mt-6 mb-8 space-y-3">
                    {steps.map((step, i) => (
                      <li
                        key={step}
                        className="anim-rise text-ink/85 flex gap-4"
                        style={delay(350 + card * 150 + i * 110)}
                      >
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
              </InView>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}
