import { Container } from "@/components/layout/Container";
import { delay } from "@/components/motion/delay";
import { InView } from "@/components/motion/InView";
import { cn } from "@/lib/cn";

import { CheckIcon } from "./icons";
import { ItineraryIllustration, MatchIllustration, QuizIllustration } from "./illustrations";

const steps = [
  {
    title: "Tell us how you like to travel",
    body: "Thirty quick questions cover your interests, pace, comfort, food, climate and how you feel about crowds. Your answers become a travel profile that you can update at any time.",
    points: [
      "Six interest scores, from culture to nightlife",
      "Pace, comfort and climate preferences",
      "Saved once, reused for every trip",
    ],
    illustration: QuizIllustration,
  },
  {
    title: "See places chosen for you",
    body: "A machine learning model compares your profile with every destination in the catalog and ranks them for you. Pick one, and an interactive map highlights the 15 places that suit you best.",
    points: [
      "Destinations ranked by how well they fit you",
      "Restaurants, museums, parks and landmarks on one map",
      "Add or remove places before you plan",
    ],
    illustration: MatchIllustration,
  },
  {
    title: "Shape every day of the trip",
    body: "Voyage turns your places into a day-by-day itinerary around your dates and budget. Edit it yourself, or ask the AI assistant to rebalance a day in plain words.",
    points: [
      "A clear plan for each day",
      "Changes checked against your dates and budget",
      "Save trips and come back to them later",
    ],
    illustration: ItineraryIllustration,
  },
];

export function HowItWorks() {
  return (
    <section
      id="how-it-works"
      aria-labelledby="how-it-works-title"
      className="border-ink/10 scroll-mt-20 border-t py-24 lg:py-36"
    >
      <Container>
        <InView className="max-w-3xl">
          <p className="anim-rise text-lagoon text-sm font-semibold tracking-[0.14em] uppercase">
            Three steps
          </p>
          <h2
            id="how-it-works-title"
            className="anim-rise text-ink mt-4 text-[2.25rem] leading-[1.1] font-semibold tracking-tight sm:text-5xl"
            style={delay(100)}
          >
            How Voyage works
          </h2>
          <p
            className="anim-rise text-ink/80 mt-5 text-lg leading-relaxed sm:text-xl"
            style={delay(200)}
          >
            From a first idea to a trip you can follow day by day. Machine learning does the
            matching, and an AI assistant helps you fine-tune the plan.
          </p>
        </InView>

        <ol className="mt-20 space-y-24 lg:mt-28 lg:space-y-36">
          {steps.map(({ title, body, points, illustration: Illustration }, index) => (
            <li key={title} className="grid items-center gap-10 lg:grid-cols-2 lg:gap-20">
              <InView className={cn(index % 2 === 1 && "lg:order-2")}>
                <p className="anim-rise text-lagoon flex items-center gap-3 text-sm font-semibold">
                  <span className="anim-pop bg-lagoon text-ivory flex size-8 items-center justify-center rounded-full text-sm">
                    {index + 1}
                  </span>
                  Step {index + 1}
                </p>
                <h3
                  className="anim-rise text-ink mt-5 text-[1.75rem] leading-tight font-semibold tracking-tight text-balance sm:text-4xl"
                  style={delay(100)}
                >
                  {title}
                </h3>
                <p
                  className="anim-rise text-ink/80 mt-4 max-w-prose text-lg leading-relaxed"
                  style={delay(200)}
                >
                  {body}
                </p>
                <ul className="mt-7 space-y-3">
                  {points.map((point, i) => (
                    <li
                      key={point}
                      className="anim-rise text-ink flex gap-3"
                      style={delay(350 + i * 120)}
                    >
                      <CheckIcon className="text-lagoon mt-0.5 size-5 shrink-0" />
                      {point}
                    </li>
                  ))}
                </ul>
              </InView>
              <div className={cn(index % 2 === 1 && "lg:order-1")}>
                <Illustration />
              </div>
            </li>
          ))}
        </ol>
      </Container>
    </section>
  );
}
