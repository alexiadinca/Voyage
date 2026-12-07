/**
 * Calendar-date helpers for the trip planner. Dates travel as ISO strings ("2027-03-14"),
 * the format the trips API expects, so a date never shifts with the browser's time zone.
 * ISO strings also sort correctly as plain strings.
 */

export type IsoDate = string;

/** A calendar month: `month` is 0 for January, as in `Date`. */
export type YearMonth = { year: number; month: number };

const pad = (value: number) => String(value).padStart(2, "0");

export function toIsoDate(date: Date): IsoDate {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** The local calendar date as a `Date` at midnight. */
export function fromIsoDate(iso: IsoDate): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function isIsoDate(value: unknown): value is IsoDate {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  return toIsoDate(fromIsoDate(value)) === value;
}

export function todayIso(now: Date = new Date()): IsoDate {
  return toIsoDate(now);
}

export function addDays(iso: IsoDate, days: number): IsoDate {
  const date = fromIsoDate(iso);
  return toIsoDate(new Date(date.getFullYear(), date.getMonth(), date.getDate() + days));
}

/** Number of calendar days from `start` to `end`, counting both. 1 when they are equal. */
export function inclusiveDayCount(start: IsoDate, end: IsoDate): number {
  const a = fromIsoDate(start);
  const b = fromIsoDate(end);
  const utcA = Date.UTC(a.getFullYear(), a.getMonth(), a.getDate());
  const utcB = Date.UTC(b.getFullYear(), b.getMonth(), b.getDate());
  return Math.round((utcB - utcA) / 86_400_000) + 1;
}

/** Every date from `start` to `end`, both included. */
export function eachDay(start: IsoDate, end: IsoDate): IsoDate[] {
  const count = inclusiveDayCount(start, end);
  return Array.from({ length: Math.max(0, count) }, (_, i) => addDays(start, i));
}

export function monthOf(iso: IsoDate): YearMonth {
  const date = fromIsoDate(iso);
  return { year: date.getFullYear(), month: date.getMonth() };
}

export function addMonths({ year, month }: YearMonth, months: number): YearMonth {
  const date = new Date(year, month + months, 1);
  return { year: date.getFullYear(), month: date.getMonth() };
}

/** Negative when `a` is before `b`, zero when they are the same month. */
export function compareMonths(a: YearMonth, b: YearMonth): number {
  return a.year * 12 + a.month - (b.year * 12 + b.month);
}

/** Moves `iso` by whole months, keeping the day where the target month allows it. */
export function addMonthsToDate(iso: IsoDate, months: number): IsoDate {
  const date = fromIsoDate(iso);
  const target = new Date(date.getFullYear(), date.getMonth() + months, 1);
  const lastDay = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
  target.setDate(Math.min(date.getDate(), lastDay));
  return toIsoDate(target);
}

/**
 * The weeks of a month, Monday first. Days outside the month are null, so every week has
 * seven cells.
 */
export function monthWeeks({ year, month }: YearMonth): (IsoDate | null)[][] {
  const first = new Date(year, month, 1);
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const leading = (first.getDay() + 6) % 7;

  const cells: (IsoDate | null)[] = Array.from({ length: leading }, () => null);
  for (let day = 1; day <= daysInMonth; day++) {
    cells.push(toIsoDate(new Date(year, month, day)));
  }
  while (cells.length % 7 !== 0) cells.push(null);

  const weeks: (IsoDate | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
  return weeks;
}

/** Monday of the week that contains `iso`. */
export function startOfWeek(iso: IsoDate): IsoDate {
  const weekday = (fromIsoDate(iso).getDay() + 6) % 7;
  return addDays(iso, -weekday);
}

export function clampDate(iso: IsoDate, min: IsoDate, max: IsoDate): IsoDate {
  if (iso < min) return min;
  if (iso > max) return max;
  return iso;
}

const LOCALE = "en-GB";

const names = {
  weekdayLong: new Intl.DateTimeFormat(LOCALE, { weekday: "long" }),
  weekdayShort: new Intl.DateTimeFormat(LOCALE, { weekday: "short" }),
  monthLong: new Intl.DateTimeFormat(LOCALE, { month: "long" }),
  monthShort: new Intl.DateTimeFormat(LOCALE, { month: "short" }),
};

/*
 * Dates are written as "Friday 12 March 2027" and "Fri 12 Mar". They are assembled from
 * their parts because Intl's own patterns add a comma after the weekday in some engines.
 */

/** "Friday 12 March 2027", for screen readers and full sentences. */
export function formatLongDate(iso: IsoDate): string {
  const date = fromIsoDate(iso);
  return `${names.weekdayLong.format(date)} ${date.getDate()} ${names.monthLong.format(date)} ${date.getFullYear()}`;
}

/** "Fri 12 Mar", or "Fri 12 Mar 2027" with the year. */
export function formatMediumDate(iso: IsoDate, withYear = false): string {
  const date = fromIsoDate(iso);
  const text = `${names.weekdayShort.format(date)} ${date.getDate()} ${names.monthShort.format(date)}`;
  return withYear ? `${text} ${date.getFullYear()}` : text;
}

export function formatWeekday(iso: IsoDate): string {
  return names.weekdayShort.format(fromIsoDate(iso));
}

export function formatDayOfMonth(iso: IsoDate): string {
  return String(fromIsoDate(iso).getDate());
}

export function formatMonthYear({ year, month }: YearMonth): string {
  return `${names.monthLong.format(new Date(year, month, 1))} ${year}`;
}

/** "Fri 12 – Tue 16 Mar 2027", shortened when both dates share a month or year. */
export function formatDateRange(start: IsoDate, end: IsoDate): string {
  if (start === end) return formatMediumDate(start, true);
  const a = fromIsoDate(start);
  const b = fromIsoDate(end);
  const sameYear = a.getFullYear() === b.getFullYear();
  return `${formatMediumDate(start, !sameYear)} – ${formatMediumDate(end, true)}`;
}

/** "5 days, 4 nights" or "1 day". */
export function formatTripLength(days: number): string {
  if (days <= 1) return "1 day";
  const nights = days - 1;
  return `${days} days, ${nights} ${nights === 1 ? "night" : "nights"}`;
}
