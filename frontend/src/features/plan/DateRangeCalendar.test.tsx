import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { DateRangeCalendar } from "./DateRangeCalendar";
import type { DateRange } from "./trip-plan";

beforeAll(() => {
  // jsdom has no matchMedia; report a wide screen so two months show.
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: true,
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
});

function Harness({ onChange }: { onChange?: (range: DateRange) => void }) {
  const [range, setRange] = useState<DateRange>({ start: null, end: null });
  return (
    <DateRangeCalendar
      value={range}
      onChange={(next) => {
        setRange(next);
        onChange?.(next);
      }}
      minDate="2027-03-10"
      maxDate="2028-09-30"
      maxDays={7}
    />
  );
}

const day = (name: RegExp) => screen.getByRole("button", { name });

describe("DateRangeCalendar", () => {
  it("shows two months and marks today", () => {
    render(<Harness />);
    expect(screen.getByText("March 2027")).toBeInTheDocument();
    expect(screen.getByText("April 2027")).toBeInTheDocument();
    expect(day(/^Wednesday 10 March 2027, today$/)).toBeInTheDocument();
  });

  it("picks a first and a last day", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    await user.click(day(/^Friday 12 March 2027/));
    expect(onChange).toHaveBeenLastCalledWith({ start: "2027-03-12", end: null });
    expect(screen.getByRole("status")).toHaveTextContent(
      "Now choose your last day, up to Thu 18 Mar.",
    );

    await user.click(day(/^Tuesday 16 March 2027/));
    expect(onChange).toHaveBeenLastCalledWith({ start: "2027-03-12", end: "2027-03-16" });
    expect(screen.getByRole("status")).toHaveTextContent(
      "5 days, 4 nights, from Fri 12 Mar to Tue 16 Mar.",
    );
    expect(day(/^Friday 12 March 2027, first day$/)).toBeInTheDocument();
    expect(day(/^Tuesday 16 March 2027, last day$/)).toBeInTheDocument();
  });

  it("starts a new trip when the second day is past the longest trip", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    await user.click(day(/^Friday 12 March 2027/));
    await user.click(day(/^Friday 26 March 2027/));
    expect(onChange).toHaveBeenLastCalledWith({ start: "2027-03-26", end: null });
    expect(screen.getByRole("status")).toHaveTextContent("Trips can last up to 7 days");
  });

  it("ignores days before today", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    const past = day(/^Monday 8 March 2027, unavailable$/);
    expect(past).toHaveAttribute("aria-disabled", "true");
    await user.click(past);
    expect(onChange).not.toHaveBeenCalled();
  });

  it("moves between days with the keyboard and picks with Enter", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    // Only one day is in the tab order: today.
    await user.tab();
    await user.tab();
    expect(day(/^Wednesday 10 March 2027/)).toHaveFocus();

    await user.keyboard("{ArrowDown}{ArrowRight}");
    expect(day(/^Thursday 18 March 2027/)).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenLastCalledWith({ start: "2027-03-18", end: null });

    await user.keyboard("{PageDown}");
    expect(day(/^Sunday 18 April 2027/)).toHaveFocus();
  });

  it("clears the dates", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    await user.click(day(/^Friday 12 March 2027/));
    await user.click(screen.getByRole("button", { name: "Clear dates" }));
    expect(onChange).toHaveBeenLastCalledWith({ start: null, end: null });
    expect(screen.getByRole("status")).toHaveTextContent("Choose the first day of your trip.");
  });
});
