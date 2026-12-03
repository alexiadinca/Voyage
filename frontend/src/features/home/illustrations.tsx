import { delay } from "@/components/motion/delay";
import { InView } from "@/components/motion/InView";
import { cn } from "@/lib/cn";

import { PinIcon, SparkIcon } from "./icons";

/*
 * Animated previews of the quiz, the recommendations and the itinerary.
 * Hidden from assistive technology; the copy beside each one carries the meaning.
 * Animations start when the preview scrolls into view and are skipped with reduced motion.
 */

function Stage({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <InView
      aria-hidden="true"
      className={cn(
        "rounded-card bg-sky/35 relative isolate overflow-hidden px-5 py-8 select-none sm:px-10 sm:py-12",
        className,
      )}
    >
      {children}
    </InView>
  );
}

function Panel({
  children,
  className,
  style,
}: {
  children: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
}) {
  return (
    <div
      className={cn("rounded-card bg-ivory shadow-float border-ink/5 border", className)}
      style={style}
    >
      {children}
    </div>
  );
}

/* ---------------------------------------------------------------- Quiz */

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
      <Panel className="anim-rise relative z-10 p-5 sm:p-7">
        <div className="flex items-center justify-between text-xs font-semibold">
          <span className="text-ink/60">Question 1 of 30</span>
          <span className="text-lagoon">Interests</span>
        </div>
        <div className="bg-ink/10 mt-3 h-1 overflow-hidden rounded-full">
          <div className="anim-grow-x bg-lagoon h-full w-1/30 rounded-full" style={delay(300)} />
        </div>
        <p className="text-ink mt-5 text-base font-semibold sm:text-lg">
          How interested are you in each of these?
        </p>
        <ul className="mt-5 space-y-3">
          {interests.map(([label, score], row) => (
            <li key={label} className="flex items-center justify-between gap-4">
              <span className="text-ink/80 text-sm">{label}</span>
              <span className="flex gap-1.5">
                {Array.from({ length: 5 }, (_, i) => (
                  <span key={i} className="bg-ink/10 relative size-3 rounded-full sm:size-3.5">
                    {i < score && (
                      <span
                        className="anim-pop bg-lagoon absolute inset-0 rounded-full"
                        style={delay(450 + row * 140 + i * 70)}
                      />
                    )}
                  </span>
                ))}
              </span>
            </li>
          ))}
        </ul>
      </Panel>
      <Panel
        className="anim-rise relative z-20 -mt-6 ml-auto w-[85%] p-4 sm:-mt-8 sm:w-[78%] sm:p-5"
        style={delay(1300)}
      >
        <p className="text-ink/60 text-xs font-semibold">Travel pace</p>
        <div className="bg-ink/5 relative mt-3 grid grid-cols-3 gap-1 rounded-[10px] p-1 text-center text-sm">
          <span
            className="anim-slide bg-sky absolute inset-y-1 left-1 w-[calc((100%-1rem)/3)] rounded-lg"
            style={delay(1800)}
          />
          <span className="text-ink/70 relative rounded-lg py-2">Relaxed</span>
          <span className="text-ink relative rounded-lg py-2 font-semibold">Balanced</span>
          <span className="text-ink/70 relative rounded-lg py-2">Active</span>
        </div>
      </Panel>
    </Stage>
  );
}

/* ------------------------------------------------------- Ranking and map */

const ranking = [
  { city: "Athens", country: "Greece", fit: "w-[92%]" },
  { city: "Venice", country: "Italy", fit: "w-[78%]" },
  { city: "Porto", country: "Portugal", fit: "w-[64%]" },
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

const ROUTE = "M288 48L352 120 304 192 240 344";

export function MatchIllustration() {
  return (
    <Stage className="min-h-[32rem]">
      {/* Stylized map: sea, coastline, streets, a river, a park and the recommended places. */}
      <div className="rounded-card bg-aqua/70 absolute inset-4 overflow-hidden sm:inset-6">
        <svg
          viewBox="0 0 400 400"
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0 size-full"
        >
          <defs>
            <mask id="match-route-mask" maskUnits="userSpaceOnUse">
              <path
                d={ROUTE}
                pathLength={1}
                stroke="white"
                strokeWidth="8"
                fill="none"
                strokeLinecap="round"
                className="anim-draw"
                style={delay(1100)}
              />
            </mask>
          </defs>
          <path
            d="M70 0h330v400H0V300c40-10 60-40 50-80-8-34-40-50-30-90 10-38 52-50 50-130z"
            className="fill-ivory"
          />
          <g
            className="anim-fade stroke-ink/10"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
            style={delay(100)}
          >
            <path d="M60 60h340M40 150h360M30 245h370M20 330h380" />
            <path d="M140 0v400M235 0v400M320 0v400" />
            <path d="M90 20l300 300" strokeWidth="2" />
          </g>
          <path
            d="M400 110c-60 10-90 40-120 80s-70 60-110 110-40 80-40 100"
            pathLength={1}
            className="anim-draw stroke-sky"
            strokeWidth="14"
            fill="none"
            strokeLinecap="round"
            style={delay(200)}
          />
          <path
            d="M250 255c22-14 56-6 66 18s-6 46-34 48-48-14-50-34 4-24 18-32z"
            className="anim-pop fill-sage"
            style={delay(500)}
          />
          <path
            d={ROUTE}
            mask="url(#match-route-mask)"
            className="stroke-lagoon"
            strokeWidth="3"
            strokeDasharray="2 9"
            strokeLinecap="round"
            fill="none"
          />
        </svg>

        {pins.map(({ x, y, selected }, i) => (
          <span
            key={`${x}-${y}`}
            className="absolute -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${x}%`, top: `${y}%` }}
          >
            {selected && (
              <span
                className="anim-pulse bg-sky absolute inset-0 rounded-full"
                style={delay(1600)}
              />
            )}
            <span
              className={cn(
                "anim-drop bg-lagoon text-ivory relative flex items-center justify-center rounded-full",
                selected ? "ring-sky size-10 ring-4" : "ring-ivory size-7 ring-2",
              )}
              style={delay(500 + i * 110)}
            >
              <PinIcon className={selected ? "size-5" : "size-3.5"} />
            </span>
          </span>
        ))}

        <Panel
          className="anim-pop absolute top-[57%] right-[4%] hidden w-44 p-3 sm:block"
          style={delay(2000)}
        >
          <p className="text-ink text-sm font-semibold">Contemporary art museum</p>
          <p className="text-ink/60 mt-0.5 text-xs">Museum · Recommended for you</p>
        </Panel>
      </div>

      <Panel className="anim-rise absolute top-8 left-8 z-10 w-[min(calc(100%-4rem),15.5rem)] p-4 sm:top-12 sm:left-12 sm:p-5">
        <p className="text-ink/60 text-xs font-semibold">Your destination ranking</p>
        <ol className="mt-3 space-y-1.5">
          {ranking.map(({ city, country, fit }, i) => (
            <li
              key={city}
              className="anim-rise relative rounded-[10px] px-2.5 py-2"
              style={delay(250 + i * 150)}
            >
              {i === 0 && (
                <span
                  className="anim-fade bg-sky/45 absolute inset-0 rounded-[10px]"
                  style={delay(1100)}
                />
              )}
              <span className="relative flex items-center gap-3">
                <span className="bg-lagoon text-ivory flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold">
                  {i + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="text-ink text-sm font-semibold">{city}</span>
                    <span className="text-ink/60 text-xs">{country}</span>
                  </span>
                  <span className="bg-ink/10 mt-1.5 block h-1.5 overflow-hidden rounded-full">
                    <span
                      className={cn("anim-grow-x bg-lagoon block h-full rounded-full", fit)}
                      style={delay(500 + i * 150)}
                    />
                  </span>
                </span>
              </span>
            </li>
          ))}
        </ol>
      </Panel>
    </Stage>
  );
}

/* ------------------------------------------------------------ Itinerary */

const stops = [
  { time: "09:00", title: "Old town walking route", kind: "Landmark" },
  { time: "12:30", title: "Long lunch by the harbour", kind: "Restaurant" },
  { time: "15:30", title: "Botanical garden", kind: "Park" },
  { time: "19:00", title: "Sunset viewpoint", kind: "Landmark" },
];

export function ItineraryIllustration() {
  return (
    <Stage>
      <Panel className="anim-rise relative z-10 p-5 sm:p-7">
        <div className="flex gap-2 text-sm">
          <span className="text-ink/60 rounded-lg px-3 py-1.5">Day 1</span>
          <span
            className="anim-pop bg-lagoon text-ivory rounded-lg px-3 py-1.5 font-semibold"
            style={delay(250)}
          >
            Day 2
          </span>
          <span className="text-ink/60 rounded-lg px-3 py-1.5">Day 3</span>
        </div>
        <ol className="relative mt-6 ml-2 space-y-5 pl-6">
          <span
            className="anim-grow-y bg-ink/15 absolute top-1 bottom-1 left-0 w-px"
            style={delay(350)}
          />
          {stops.map(({ time, title, kind }, i) => (
            <li key={title} className="relative">
              <span
                className="anim-pop border-lagoon bg-ivory absolute top-1 -left-[1.95rem] size-3 rounded-full border-2"
                style={delay(450 + i * 220)}
              />
              <div className="anim-rise" style={delay(500 + i * 220)}>
                <p className="text-ink/60 text-xs font-semibold">{time}</p>
                <p className="text-ink text-sm font-semibold sm:text-base">{title}</p>
                <p className="text-ink/60 text-xs">{kind}</p>
              </div>
            </li>
          ))}
        </ol>
      </Panel>
      <div className="relative z-20 -mt-3 ml-auto w-[88%] space-y-2 sm:w-[76%]">
        <p
          className="anim-rise bg-sky text-ink shadow-soft ml-auto w-fit max-w-full rounded-[14px] rounded-br-sm px-4 py-2.5 text-sm"
          style={delay(1500)}
        >
          Make day two slower, with a longer lunch.
        </p>
        <Panel className="anim-rise relative flex gap-3 rounded-bl-sm p-4" style={delay(1900)}>
          <span className="bg-sun text-ink flex size-8 shrink-0 items-center justify-center rounded-full">
            <SparkIcon className="size-4.5" />
          </span>
          <span
            className="anim-typing absolute top-1/2 left-15 -translate-y-1/2 items-center gap-1.5"
            style={delay(1900)}
          >
            <span className="bg-ink/50 size-1.5 rounded-full" />
            <span className="bg-ink/50 size-1.5 rounded-full" />
            <span className="bg-ink/50 size-1.5 rounded-full" />
          </span>
          <p className="anim-fade text-ink/80 text-sm" style={delay(3300)}>
            Done. Lunch now runs until three, and the museum moved to day three.
          </p>
        </Panel>
      </div>
    </Stage>
  );
}

/* --------------------------------------------------------- Journey route */

const JOURNEY = "M24 112C60 112 80 40 120 40S180 96 208 96 262 32 296 32";
const journeyStops = [
  { x: 24, y: 112, fill: "fill-sage" },
  { x: 120, y: 40, fill: "fill-blush" },
  { x: 208, y: 96, fill: "fill-apricot" },
];

/** A dotted route from "You" to "Your trip", with a traveler moving along it. */
export function JourneyRoute({ className }: { className?: string }) {
  return (
    <InView
      aria-hidden="true"
      className={cn("relative h-[150px] w-[320px] select-none", className)}
    >
      <svg viewBox="0 0 320 150" className="absolute inset-0 size-full overflow-visible">
        <defs>
          <mask id="journey-mask" maskUnits="userSpaceOnUse">
            <path
              d={JOURNEY}
              pathLength={1}
              stroke="white"
              strokeWidth="8"
              fill="none"
              className="anim-draw"
              style={delay(200)}
            />
          </mask>
        </defs>
        <path
          d={JOURNEY}
          mask="url(#journey-mask)"
          className="stroke-lagoon"
          strokeWidth="2.5"
          strokeDasharray="2 8"
          strokeLinecap="round"
          fill="none"
        />
        {journeyStops.map(({ x, y, fill }, i) => (
          <circle
            key={x}
            cx={x}
            cy={y}
            r={i === 0 ? 7 : 6}
            className={cn("anim-pop stroke-lagoon", fill)}
            strokeWidth="2.5"
            style={delay(150 + i * 450)}
          />
        ))}
        <circle cx="296" cy="32" r="9" className="anim-pulse fill-sky" style={delay(1700)} />
        <circle
          cx="296"
          cy="32"
          r="9"
          className="anim-pop fill-lagoon stroke-sky"
          strokeWidth="4"
          style={delay(1500)}
        />
      </svg>
      <span
        className="anim-travel bg-sun ring-lagoon absolute top-0 left-0 size-3.5 rounded-full ring-2"
        style={{ offsetPath: `path("${JOURNEY}")`, ...delay(300) }}
      />
      <span className="anim-fade text-ink/70 absolute top-[128px] left-0 text-xs font-semibold">
        You
      </span>
      <span
        className="anim-fade text-ink/70 absolute top-0 right-0 text-xs font-semibold"
        style={delay(1500)}
      >
        Your trip
      </span>
    </InView>
  );
}
