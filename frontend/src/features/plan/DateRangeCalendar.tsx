"use client";

import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";

import { cn } from "@/lib/cn";
import {
  addDays,
  addMonths,
  addMonthsToDate,
  clampDate,
  compareMonths,
  formatLongDate,
  formatMediumDate,
  formatMonthYear,
  formatTripLength,
  inclusiveDayCount,
  monthOf,
  monthWeeks,
  startOfWeek,
  type IsoDate,
  type YearMonth,
} from "@/lib/dates/calendar";

import type { DateRange } from "./trip-plan";

type DateRangeCalendarProps = {
  value: DateRange;
  onChange: (range: DateRange) => void;
  /** First date that can be chosen, usually today. */
  minDate: IsoDate;
  /** Last date that can be chosen. */
  maxDate: IsoDate;
  /** Longest range, counting both ends. */
  maxDays: number;
  /** Id of the heading that names the calendar. */
  labelledBy?: string;
};

const WEEKDAYS = [
  ["Mon", "Monday"],
  ["Tue", "Tuesday"],
  ["Wed", "Wednesday"],
  ["Thu", "Thursday"],
  ["Fri", "Friday"],
  ["Sat", "Saturday"],
  ["Sun", "Sunday"],
] as const;

const TWO_MONTHS_QUERY = "(min-width: 48rem)";

function subscribeToWidth(onChange: () => void) {
  const query = window.matchMedia(TWO_MONTHS_QUERY);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

/** Two months side by side on wider screens, one on phones. */
function useMonthsShown(): number {
  const wide = useSyncExternalStore(
    subscribeToWidth,
    () => window.matchMedia(TWO_MONTHS_QUERY).matches,
    () => true,
  );
  return wide ? 2 : 1;
}

/**
 * Picks a trip's first and last day. The first click sets the start, the second the end.
 * Days past the longest trip stay clickable and start a new trip there, so the traveler
 * never meets a dead control. Arrow keys, Home, End, Page Up and Page Down move between days.
 */
export function DateRangeCalendar({
  value,
  onChange,
  minDate,
  maxDate,
  maxDays,
  labelledBy,
}: DateRangeCalendarProps) {
  const monthsShown = useMonthsShown();
  const rootRef = useRef<HTMLDivElement>(null);
  const statusId = useId();

  const [focusDate, setFocusDate] = useState<IsoDate>(() =>
    clampDate(value.start ?? minDate, minDate, maxDate),
  );
  const [viewMonth, setViewMonth] = useState<YearMonth>(() => monthOf(focusDate));
  const [hoverDate, setHoverDate] = useState<IsoDate | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Keyboard moves the focus to the new day; clicks and the month buttons do not.
  const moveFocusRef = useRef(false);

  const firstMonth = monthOf(minDate);
  const lastMonth = monthOf(maxDate);
  const lastVisible = addMonths(viewMonth, monthsShown - 1);
  const months = Array.from({ length: monthsShown }, (_, i) => addMonths(viewMonth, i));

  useEffect(() => {
    if (!moveFocusRef.current) return;
    moveFocusRef.current = false;
    rootRef.current?.querySelector<HTMLButtonElement>(`[data-date="${focusDate}"]`)?.focus();
  }, [focusDate, viewMonth]);

  const choosingEnd = value.start !== null && value.end === null;
  const windowEnd = value.start ? addDays(value.start, maxDays - 1) : null;
  const previewEnd =
    choosingEnd && hoverDate && hoverDate >= value.start! && hoverDate <= windowEnd!
      ? hoverDate
      : null;
  const rangeStart = value.start;
  const rangeEnd = value.end ?? previewEnd;

  function isSelectable(date: IsoDate) {
    return date >= minDate && date <= maxDate;
  }

  function showMonthOf(date: IsoDate, shown = monthsShown) {
    const month = monthOf(date);
    if (compareMonths(month, viewMonth) < 0) setViewMonth(month);
    else if (compareMonths(month, addMonths(viewMonth, shown - 1)) > 0) {
      setViewMonth(addMonths(month, -(shown - 1)));
    }
  }

  function pick(date: IsoDate) {
    if (!isSelectable(date)) return;
    setFocusDate(date);

    if (!choosingEnd || date < value.start!) {
      setNotice(null);
      onChange({ start: date, end: null });
      return;
    }
    if (inclusiveDayCount(value.start!, date) > maxDays) {
      setNotice(`Trips can last up to ${maxDays} days, so your trip now starts on this day.`);
      onChange({ start: date, end: null });
      return;
    }
    setNotice(null);
    setHoverDate(null);
    onChange({ start: value.start, end: date });
  }

  function clear() {
    setNotice(null);
    setHoverDate(null);
    onChange({ start: null, end: null });
  }

  function moveFocus(next: IsoDate) {
    const target = clampDate(next, minDate, maxDate);
    moveFocusRef.current = true;
    setFocusDate(target);
    showMonthOf(target);
    if (choosingEnd) setHoverDate(target);
  }

  function handleKeyDown(event: React.KeyboardEvent) {
    const moves: Record<string, () => IsoDate> = {
      ArrowLeft: () => addDays(focusDate, -1),
      ArrowRight: () => addDays(focusDate, 1),
      ArrowUp: () => addDays(focusDate, -7),
      ArrowDown: () => addDays(focusDate, 7),
      Home: () => startOfWeek(focusDate),
      End: () => addDays(startOfWeek(focusDate), 6),
      PageUp: () => addMonthsToDate(focusDate, event.shiftKey ? -12 : -1),
      PageDown: () => addMonthsToDate(focusDate, event.shiftKey ? 12 : 1),
    };
    const move = moves[event.key];
    if (!move) return;
    event.preventDefault();
    moveFocus(move());
  }

  function changeMonth(step: number) {
    const next = addMonths(viewMonth, step);
    setViewMonth(next);
    // Keep the one focusable day inside the visible months.
    const nextFocus = clampDate(addMonthsToDate(focusDate, step), minDate, maxDate);
    setFocusDate(nextFocus);
  }

  const status = describeSelection(value, windowEnd, maxDate, notice);

  return (
    <div ref={rootRef} className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3">
        <SelectedDay
          label="First day"
          date={value.start}
          active={value.start === null || value.end !== null}
        />
        <SelectedDay label="Last day" date={value.end} active={choosingEnd} />
      </div>

      <div className="flex items-center justify-between gap-3">
        <MonthButton
          direction="previous"
          disabled={compareMonths(viewMonth, firstMonth) <= 0}
          onClick={() => changeMonth(-1)}
        />
        <p
          id={statusId}
          role="status"
          className="text-ink/80 min-h-[2.75rem] flex-1 text-center text-[0.9375rem] leading-snug text-balance"
        >
          {status}
        </p>
        <MonthButton
          direction="next"
          disabled={compareMonths(lastVisible, lastMonth) >= 0}
          onClick={() => changeMonth(1)}
        />
      </div>

      <div className="grid gap-x-8 gap-y-6 md:grid-cols-2" onMouseLeave={() => setHoverDate(null)}>
        {months.map((month) => {
          const captionId = `${statusId}-${month.year}-${month.month}`;
          return (
            <table
              key={`${month.year}-${month.month}`}
              role="grid"
              aria-labelledby={labelledBy ? `${labelledBy} ${captionId}` : captionId}
              aria-describedby={statusId}
              onKeyDown={handleKeyDown}
              className="w-full table-fixed border-collapse"
            >
              <caption id={captionId} className="text-ink pb-3 text-base font-semibold">
                {formatMonthYear(month)}
              </caption>
              <thead>
                <tr>
                  {WEEKDAYS.map(([short, full]) => (
                    <th
                      key={short}
                      scope="col"
                      abbr={full}
                      className="text-ink/60 pb-2 text-xs font-semibold"
                    >
                      {short}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {monthWeeks(month).map((week, row) => (
                  <tr key={row}>
                    {week.map((date, col) =>
                      date ? (
                        <DayCell
                          key={date}
                          date={date}
                          today={date === minDate}
                          selectable={isSelectable(date)}
                          focusable={date === focusDate}
                          rangeStart={rangeStart}
                          rangeEnd={rangeEnd}
                          preview={previewEnd !== null}
                          outsideWindow={choosingEnd && (date < value.start! || date > windowEnd!)}
                          roundLeft={col === 0 || week[col - 1] === null}
                          roundRight={col === 6 || week[col + 1] === null}
                          onPick={pick}
                          onHover={(day) => choosingEnd && setHoverDate(day)}
                        />
                      ) : (
                        <td key={`empty-${col}`} aria-hidden="true" />
                      ),
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          );
        })}
      </div>

      {value.start && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={clear}
            className="rounded-control text-lagoon hover:bg-sky/30 focus-visible:outline-ink min-h-11 px-3 text-[0.9375rem] font-semibold underline-offset-4 transition-colors duration-150 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none"
          >
            Clear dates
          </button>
        </div>
      )}
    </div>
  );
}

function describeSelection(
  value: DateRange,
  windowEnd: IsoDate | null,
  maxDate: IsoDate,
  notice: string | null,
): string {
  if (value.start && value.end) {
    return `${formatTripLength(inclusiveDayCount(value.start, value.end))}, from ${formatMediumDate(value.start)} to ${formatMediumDate(value.end)}.`;
  }
  if (value.start && windowEnd) {
    const lastChoice = windowEnd > maxDate ? maxDate : windowEnd;
    const prefix = notice ? `${notice} ` : "";
    return `${prefix}Now choose your last day, up to ${formatMediumDate(lastChoice)}.`;
  }
  return "Choose the first day of your trip.";
}

function SelectedDay({
  label,
  date,
  active,
}: {
  label: string;
  date: IsoDate | null;
  active: boolean;
}) {
  return (
    <div
      className={cn(
        "rounded-control flex min-h-16 flex-col justify-center border px-4 py-2.5 transition-[border-color,background-color] duration-150 motion-reduce:transition-none",
        active ? "border-lagoon bg-sky/25" : "border-ink/15 bg-ivory",
      )}
    >
      <span className="text-ink/70 text-sm">{label}</span>
      <span className={cn("text-base", date ? "text-ink font-semibold" : "text-ink/55")}>
        {date ? formatMediumDate(date, true) : "Not chosen"}
      </span>
    </div>
  );
}

function MonthButton({
  direction,
  disabled,
  onClick,
}: {
  direction: "previous" | "next";
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={direction === "previous" ? "Previous month" : "Next month"}
      className="rounded-control border-ink/20 text-ink hover:border-lagoon/60 hover:bg-sky/25 focus-visible:outline-ink flex size-11 shrink-0 items-center justify-center border transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-35 motion-reduce:transition-none"
    >
      <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5" fill="none">
        <path
          d={direction === "previous" ? "M12.5 4.5 7 10l5.5 5.5" : "M7.5 4.5 13 10l-5.5 5.5"}
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </button>
  );
}

type DayCellProps = {
  date: IsoDate;
  today: boolean;
  selectable: boolean;
  focusable: boolean;
  rangeStart: IsoDate | null;
  rangeEnd: IsoDate | null;
  /** The range end follows the pointer and is not chosen yet. */
  preview: boolean;
  /** A start is chosen and this day is too early or too far for its end. */
  outsideWindow: boolean;
  roundLeft: boolean;
  roundRight: boolean;
  onPick: (date: IsoDate) => void;
  onHover: (date: IsoDate) => void;
};

function DayCell({
  date,
  today,
  selectable,
  focusable,
  rangeStart,
  rangeEnd,
  preview,
  outsideWindow,
  roundLeft,
  roundRight,
  onPick,
  onHover,
}: DayCellProps) {
  const isStart = date === rangeStart;
  const isEnd = date === rangeEnd;
  const inRange =
    rangeStart !== null && rangeEnd !== null && date >= rangeStart && date <= rangeEnd;
  const isEndpoint = isStart || (isEnd && !preview);
  const multiDay = rangeStart !== null && rangeEnd !== null && rangeStart !== rangeEnd;

  const role =
    isStart && isEnd && !preview
      ? "only day"
      : isStart
        ? "first day"
        : isEnd && !preview
          ? "last day"
          : null;
  const label = [
    formatLongDate(date),
    today ? "today" : null,
    role,
    !selectable ? "unavailable" : null,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <td
      role="gridcell"
      aria-selected={inRange && !preview ? true : undefined}
      className="relative h-12 p-0"
    >
      {inRange && multiDay && (
        <span
          aria-hidden="true"
          className={cn(
            "absolute inset-y-1",
            preview ? "bg-sky/35" : "bg-sky/60",
            isStart ? "right-0 left-1/2" : isEnd ? "right-1/2 left-0" : "inset-x-0",
            !isStart && roundLeft && "rounded-l-full",
            !isEnd && roundRight && "rounded-r-full",
          )}
        />
      )}
      <button
        type="button"
        data-date={date}
        tabIndex={focusable ? 0 : -1}
        aria-label={label}
        aria-disabled={selectable ? undefined : true}
        onClick={() => onPick(date)}
        onMouseEnter={() => selectable && onHover(date)}
        className={cn(
          "relative mx-auto flex h-11 w-full max-w-11 items-center justify-center rounded-full text-[0.9375rem] tabular-nums",
          "focus-visible:outline-ink transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-1 motion-reduce:transition-none",
          !selectable && "text-ink/30 cursor-not-allowed",
          selectable && isEndpoint && "bg-lagoon text-ivory font-semibold",
          selectable &&
            !isEndpoint &&
            isEnd &&
            preview &&
            "ring-lagoon text-ink font-semibold ring-2 ring-inset",
          selectable && !isEndpoint && !(isEnd && preview) && "hover:bg-sky/50",
          selectable && !isEndpoint && !inRange && (outsideWindow ? "text-ink/50" : "text-ink"),
          selectable && !isEndpoint && inRange && "text-ink",
        )}
      >
        {Number(date.slice(8))}
        {today && (
          <span
            aria-hidden="true"
            className={cn(
              "absolute bottom-1.5 left-1/2 size-1.5 -translate-x-1/2 rounded-full",
              isEndpoint ? "bg-sun" : "bg-apricot",
            )}
          />
        )}
      </button>
    </td>
  );
}
