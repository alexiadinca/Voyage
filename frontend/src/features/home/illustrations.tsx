import Image from "next/image";

import { cn } from "@/lib/cn";

import { PinIcon, SparkIcon } from "./icons";
import athensPhoto from "./images/city-athens.jpg";
import portoPhoto from "./images/band-porto.jpg";
import venicePhoto from "./images/city-venice.jpg";

/*
 * Decorative previews of the quiz, the recommendations and the itinerary.
 * They are hidden from assistive technology; the copy beside each one carries the meaning.
 */

function Stage({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "rounded-card bg-sky/35 relative isolate overflow-hidden px-5 py-8 select-none sm:px-10 sm:py-12",
        className,
      )}
    >
      {children}
    </div>
  );
}

function Panel({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("rounded-card bg-ivory shadow-float border-ink/5 border", className)}>
      {children}
    </div>
  );
}

const interests = [
  ["Culture", 4],
  ["Nature", 5],
  ["Adventure", 2],
  ["Relaxation", 3],
  ["Gastronomy", 4],
  ["Nightlife", 1],
] as const;

export function QuizIllustration() {
  return (
    <Stage>
      <Panel className="relative z-10 p-5 sm:p-7">
        <div className="flex items-center justify-between text-xs font-semibold">
          <span className="text-ink/60">Question 1 of 9</span>
          <span className="text-lagoon">Interests</span>
        </div>
        <div className="bg-ink/10 mt-3 h-1 overflow-hidden rounded-full">
          <div className="bg-lagoon h-full w-1/9 rounded-full" />
        </div>
        <p className="text-ink mt-5 text-base font-semibold sm:text-lg">
          How interested are you in each of these?
        </p>
        <ul className="mt-5 space-y-3">
          {interests.map(([label, score]) => (
            <li key={label} className="flex items-center justify-between gap-4">
              <span className="text-ink/80 text-sm">{label}</span>
              <span className="flex gap-1.5">
                {Array.from({ length: 5 }, (_, i) => (
                  <span
                    key={i}
                    className={cn(
                      "size-3 rounded-full sm:size-3.5",
                      i < score ? "bg-lagoon" : "bg-ink/10",
                    )}
                  />
                ))}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
      <Panel className="relative z-20 -mt-6 ml-auto w-[85%] p-4 sm:-mt-8 sm:w-[78%] sm:p-5">
        <p className="text-ink/60 text-xs font-semibold">Travel pace</p>
        <div className="bg-ink/5 mt-3 grid grid-cols-3 gap-1 rounded-[10px] p-1 text-center text-sm">
          <span className="text-ink/70 rounded-lg py-2">Relaxed</span>
          <span className="bg-sky text-ink rounded-lg py-2 font-semibold">Balanced</span>
          <span className="text-ink/70 rounded-lg py-2">Active</span>
        </div>
      </Panel>
    </Stage>
  );
}

const ranking = [
  { city: "Athens", country: "Greece", photo: athensPhoto },
  { city: "Venice", country: "Italy", photo: venicePhoto },
  { city: "Porto", country: "Portugal", photo: portoPhoto },
];

/** Pin positions in percent of the map, in its right and lower part, clear of the ranking card. */
const pins = [
  { x: 72, y: 12 },
  { x: 88, y: 30 },
  { x: 76, y: 48, selected: true },
  { x: 60, y: 86 },
  { x: 38, y: 76 },
  { x: 90, y: 82 },
];

export function MatchIllustration() {
  return (
    <Stage className="min-h-[32rem] sm:min-h-[32rem]">
      {/* Stylized map: sea, coastline, a river, streets, a park and the recommended places. */}
      <div className="rounded-card bg-aqua/70 absolute inset-4 overflow-hidden sm:inset-6">
        <svg
          viewBox="0 0 400 400"
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0 size-full"
        >
          <path
            d="M70 0h330v400H0V300c40-10 60-40 50-80-8-34-40-50-30-90 10-38 52-50 50-130z"
            className="fill-ivory"
          />
          <g className="stroke-ink/10" strokeWidth="3" fill="none" strokeLinecap="round">
            <path d="M60 60h340M40 150h360M30 245h370M20 330h380" />
            <path d="M140 0v400M235 0v400M320 0v400" />
            <path d="M90 20l300 300" strokeWidth="2" />
          </g>
          <path
            d="M400 110c-60 10-90 40-120 80s-70 60-110 110-40 80-40 100"
            className="stroke-sky"
            strokeWidth="14"
            fill="none"
            strokeLinecap="round"
          />
          <path
            d="M250 255c22-14 56-6 66 18s-6 46-34 48-48-14-50-34 4-24 18-32z"
            className="fill-sage"
          />
          <path
            d="M288 48L352 120 304 192 240 344"
            className="stroke-lagoon"
            strokeWidth="3"
            strokeDasharray="2 9"
            strokeLinecap="round"
            fill="none"
          />
        </svg>
        {pins.map(({ x, y, selected }) => (
          <span
            key={`${x}-${y}`}
            className={cn(
              "bg-lagoon text-ivory absolute flex -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full",
              selected ? "ring-sky size-10 ring-4" : "ring-ivory size-7 ring-2",
            )}
            style={{ left: `${x}%`, top: `${y}%` }}
          >
            <PinIcon className={selected ? "size-5" : "size-3.5"} />
          </span>
        ))}
        <Panel className="absolute top-[57%] right-[4%] hidden w-44 p-3 sm:block">
          <p className="text-ink text-sm font-semibold">Contemporary art museum</p>
          <p className="text-ink/60 mt-0.5 text-xs">Museum · Recommended for you</p>
        </Panel>
      </div>

      <Panel className="absolute top-8 left-8 z-10 w-[min(calc(100%-4rem),15.5rem)] p-4 sm:top-12 sm:left-12 sm:p-5">
        <p className="text-ink/60 text-xs font-semibold">Your destination ranking</p>
        <ol className="mt-3 space-y-2.5">
          {ranking.map(({ city, country, photo }, i) => (
            <li
              key={city}
              className={cn("flex items-center gap-3 rounded-[10px] p-1.5", i === 0 && "bg-sky/40")}
            >
              <span className="text-ink/60 w-4 text-center text-sm font-semibold">{i + 1}</span>
              <span className="relative size-10 shrink-0 overflow-hidden rounded-lg">
                <Image src={photo} alt="" fill sizes="40px" className="object-cover" />
              </span>
              <span className="min-w-0">
                <span className="text-ink block text-sm font-semibold">{city}</span>
                <span className="text-ink/60 block text-xs">{country}</span>
              </span>
            </li>
          ))}
        </ol>
      </Panel>
    </Stage>
  );
}

const stops = [
  { time: "09:00", title: "Old town walking route", kind: "Landmark" },
  { time: "12:30", title: "Long lunch by the harbour", kind: "Restaurant" },
  { time: "15:30", title: "Botanical garden", kind: "Park" },
  { time: "19:00", title: "Sunset viewpoint", kind: "Landmark" },
];

export function ItineraryIllustration() {
  return (
    <Stage>
      <Panel className="relative z-10 p-5 sm:p-7">
        <div className="flex gap-2 text-sm">
          <span className="text-ink/60 rounded-lg px-3 py-1.5">Day 1</span>
          <span className="bg-lagoon text-ivory rounded-lg px-3 py-1.5 font-semibold">Day 2</span>
          <span className="text-ink/60 rounded-lg px-3 py-1.5">Day 3</span>
        </div>
        <ol className="border-ink/10 relative mt-6 ml-2 space-y-5 border-l pl-6">
          {stops.map(({ time, title, kind }) => (
            <li key={title} className="relative">
              <span className="border-lagoon bg-ivory absolute top-1 -left-[1.95rem] size-3 rounded-full border-2" />
              <p className="text-ink/60 text-xs font-semibold">{time}</p>
              <p className="text-ink text-sm font-semibold sm:text-base">{title}</p>
              <p className="text-ink/60 text-xs">{kind}</p>
            </li>
          ))}
        </ol>
      </Panel>
      <div className="relative z-20 -mt-3 ml-auto w-[88%] space-y-2 sm:w-[76%]">
        <p className="bg-sky text-ink shadow-soft ml-auto w-fit max-w-full rounded-[14px] rounded-br-sm px-4 py-2.5 text-sm">
          Make day two slower, with a longer lunch.
        </p>
        <Panel className="flex gap-3 rounded-bl-sm p-4">
          <span className="bg-sun text-ink flex size-8 shrink-0 items-center justify-center rounded-full">
            <SparkIcon className="size-4.5" />
          </span>
          <p className="text-ink/80 text-sm">
            Done. Lunch now runs until three, and the museum moved to day three.
          </p>
        </Panel>
      </div>
    </Stage>
  );
}
