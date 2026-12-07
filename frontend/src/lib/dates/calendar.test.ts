import { describe, expect, it } from "vitest";

import {
  addDays,
  addMonthsToDate,
  eachDay,
  formatDateRange,
  formatTripLength,
  inclusiveDayCount,
  isIsoDate,
  monthWeeks,
  startOfWeek,
} from "./calendar";

describe("calendar dates", () => {
  it("adds days across month, year and daylight-saving boundaries", () => {
    expect(addDays("2027-01-31", 1)).toBe("2027-02-01");
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2027-03-27", 2)).toBe("2027-03-29");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
  });

  it("counts trip days including both ends", () => {
    expect(inclusiveDayCount("2027-03-12", "2027-03-12")).toBe(1);
    expect(inclusiveDayCount("2027-03-12", "2027-03-18")).toBe(7);
    expect(inclusiveDayCount("2027-03-26", "2027-04-01")).toBe(7);
    expect(eachDay("2027-02-27", "2027-03-02")).toEqual([
      "2027-02-27",
      "2027-02-28",
      "2027-03-01",
      "2027-03-02",
    ]);
  });

  it("keeps the day when moving by months where the month allows it", () => {
    expect(addMonthsToDate("2027-01-31", 1)).toBe("2027-02-28");
    expect(addMonthsToDate("2027-03-15", -1)).toBe("2027-02-15");
    expect(addMonthsToDate("2027-05-10", 12)).toBe("2028-05-10");
  });

  it("lays out a month in Monday-first weeks", () => {
    // March 2027 starts on a Monday and has 31 days.
    const weeks = monthWeeks({ year: 2027, month: 2 });
    expect(weeks[0][0]).toBe("2027-03-01");
    expect(weeks.every((week) => week.length === 7)).toBe(true);
    expect(weeks.flat().filter(Boolean)).toHaveLength(31);
    // February 2027 starts on a Monday too; December 2026 starts on a Tuesday.
    expect(monthWeeks({ year: 2026, month: 11 })[0]).toEqual([
      null,
      "2026-12-01",
      "2026-12-02",
      "2026-12-03",
      "2026-12-04",
      "2026-12-05",
      "2026-12-06",
    ]);
    expect(startOfWeek("2027-03-14")).toBe("2027-03-08");
  });

  it("validates ISO dates", () => {
    expect(isIsoDate("2027-02-28")).toBe(true);
    expect(isIsoDate("2027-02-30")).toBe(false);
    expect(isIsoDate("27-2-1")).toBe(false);
  });

  it("formats ranges and lengths for people", () => {
    expect(formatDateRange("2027-03-12", "2027-03-16")).toBe("Fri 12 Mar – Tue 16 Mar 2027");
    expect(formatDateRange("2026-12-30", "2027-01-02")).toBe("Wed 30 Dec 2026 – Sat 2 Jan 2027");
    expect(formatTripLength(1)).toBe("1 day");
    expect(formatTripLength(2)).toBe("2 days, 1 night");
    expect(formatTripLength(5)).toBe("5 days, 4 nights");
  });
});
