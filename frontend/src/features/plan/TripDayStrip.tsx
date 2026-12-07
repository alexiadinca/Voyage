import type { CSSProperties } from "react";

import { cn } from "@/lib/cn";
import { eachDay, formatDayOfMonth, formatWeekday, type IsoDate } from "@/lib/dates/calendar";

type TripDayStripProps = {
  start: IsoDate;
  end: IsoDate;
  className?: string;
};

/**
 * The chosen dates as the days of the itinerary, joined by a route line. It previews the
 * shape of the day-by-day plan the traveler is about to get.
 */
export function TripDayStrip({ start, end, className }: TripDayStripProps) {
  const days = eachDay(start, end);
  // Up to a week fits in one row with a route line; longer trips wrap into rows of seven.
  const oneRow = days.length <= 7;

  return (
    <div className={cn("relative", className)}>
      {/* Route line behind the days, on screens wide enough to keep them in one row. */}
      {oneRow && days.length > 1 && (
        <span
          aria-hidden="true"
          className="border-aqua absolute inset-x-8 top-1/2 hidden -translate-y-1/2 border-t-2 border-dashed sm:block"
        />
      )}
      <ol
        // Replays the arrival of the days whenever the dates change.
        key={`${start}-${end}`}
        aria-label="Your trip, day by day"
        className={cn(
          "relative grid grid-cols-4 gap-2 sm:gap-3",
          oneRow ? "sm:auto-cols-fr sm:grid-flow-col sm:grid-cols-none" : "sm:grid-cols-7",
        )}
      >
        {days.map((day, i) => (
          <li
            key={day}
            className="plan-day-in rounded-control border-aqua bg-ivory flex flex-col items-center border px-1 py-2.5 text-center sm:py-3"
            style={{ "--d": `${Math.min(i, 10) * 50}ms` } as CSSProperties}
          >
            <span className="text-lagoon text-xs font-semibold">Day {i + 1}</span>
            <span className="text-ink mt-1 text-xl leading-none font-semibold tabular-nums">
              {formatDayOfMonth(day)}
            </span>
            <span className="text-ink/70 mt-1 text-sm">{formatWeekday(day)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
