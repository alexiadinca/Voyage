import { Container } from "@/components/layout/Container";
import { delay } from "@/components/motion/delay";
import { InView } from "@/components/motion/InView";
import { cn } from "@/lib/cn";

import { CheckIcon, PinIcon, SparkIcon } from "./icons";

const pillars = [
  {
    title: "Recommendations that learn your taste",
    body: "A trained model scores each destination and place against your travel profile, so two travelers with different interests see different results.",
    icon: PinIcon,
    tone: { icon: "bg-sun text-lagoon", rule: "bg-sun" },
  },
  {
    title: "A planner that listens",
    body: "Ask the AI assistant to swap a place, slow a day down or fit in something new. Voyage checks every change before it reaches your itinerary.",
    icon: SparkIcon,
    tone: { icon: "bg-blush text-lagoon", rule: "bg-blush" },
  },
  {
    title: "Planning, not booking",
    body: "Voyage helps you decide where to go and how to spend each day. You stay free to book wherever you like.",
    icon: CheckIcon,
    tone: { icon: "bg-apricot text-lagoon", rule: "bg-apricot" },
  },
];

export function Personalization() {
  return (
    <section aria-labelledby="personal-title" className="bg-lagoon text-ivory">
      <Container className="py-24 lg:py-32">
        <InView className="max-w-4xl">
          <h2
            id="personal-title"
            className="anim-rise text-[2rem] leading-[1.15] font-semibold tracking-tight text-balance sm:text-5xl sm:leading-[1.1]"
          >
            Every suggestion is chosen for you, not for everyone.
          </h2>
        </InView>
        <InView className="mt-16 lg:mt-20">
          <ul className="grid gap-10 md:grid-cols-3 md:gap-12">
            {pillars.map(({ title, body, icon: Icon, tone }, i) => (
              <li key={title} className="relative pt-8">
                <span
                  aria-hidden="true"
                  className={cn("anim-grow-x absolute inset-x-0 top-0 h-0.5", tone.rule)}
                  style={delay(i * 150)}
                />
                <span
                  className={cn(
                    "anim-pop flex size-11 items-center justify-center rounded-full",
                    tone.icon,
                  )}
                  style={delay(200 + i * 150)}
                >
                  <Icon className="size-5" />
                </span>
                <h3
                  className="anim-rise mt-5 text-xl font-semibold tracking-tight text-balance"
                  style={delay(300 + i * 150)}
                >
                  {title}
                </h3>
                <p
                  className="anim-rise text-ivory/80 mt-3 leading-relaxed"
                  style={delay(400 + i * 150)}
                >
                  {body}
                </p>
              </li>
            ))}
          </ul>
        </InView>
      </Container>
    </section>
  );
}
