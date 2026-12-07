"use client";

import { useEffect, useState } from "react";

import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import { fetchSavedItineraries, USE_SAMPLE_ITINERARIES } from "@/lib/itineraries/api";
import { getAccessToken } from "@/lib/profile/api";
import type { SavedItinerary } from "@/types/itinerary";

import { AccountSection } from "./AccountSection";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: SavedItinerary[] };

const dayMonth = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long" });
const shortDay = new Intl.DateTimeFormat("en-GB", { day: "numeric" });
const shortMonth = new Intl.DateTimeFormat("en-GB", { month: "short" });
const fullRange = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
});
const savedOn = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

/** Parses "2027-03-14" as a local calendar day, not as UTC midnight. */
function localDate(isoDate: string): Date {
  return new Date(`${isoDate}T00:00:00`);
}

function startOfToday(): Date {
  const now = new Date();
  return new Date(now.getFullYear(), now.getMonth(), now.getDate());
}

/** Upcoming trips first (soonest at the top), then past trips (most recent first). */
function sortTrips(items: SavedItinerary[], today: Date) {
  const upcoming = items
    .filter((trip) => localDate(trip.end_date) >= today)
    .sort((a, b) => a.start_date.localeCompare(b.start_date));
  const past = items
    .filter((trip) => localDate(trip.end_date) < today)
    .sort((a, b) => b.start_date.localeCompare(a.start_date));
  return { upcoming, past };
}

function plural(count: number, one: string, many: string) {
  return `${count} ${count === 1 ? one : many}`;
}

export function SavedItineraries() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      try {
        const token = await getAccessToken();
        if (!token) throw new Error("Log in again to see your saved trips.");
        const items = await fetchSavedItineraries(token);
        if (!cancelled) setState({ status: "ready", items });
      } catch (err) {
        if (cancelled) return;
        setState({
          status: "error",
          message: err instanceof Error ? err.message : "Your saved trips could not be loaded.",
        });
      }
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  const today = startOfToday();
  const trips = state.status === "ready" ? sortTrips(state.items, today) : null;

  let summary: string;
  if (state.status === "loading") summary = "Loading your saved trips…";
  else if (state.status === "error") summary = "Your saved trips could not be loaded.";
  else if (state.items.length === 0) summary = "No saved trips yet.";
  else {
    const next = trips?.upcoming[0];
    const count = plural(state.items.length, "saved trip", "saved trips");
    summary = next
      ? `${count}. Next: ${next.destination} on ${dayMonth.format(localDate(next.start_date))}.`
      : `${count}.`;
  }

  return (
    <AccountSection title="Saved itineraries" summary={summary}>
      {state.status === "loading" && (
        <p role="status" className="text-ink/75 text-[0.9375rem]">
          Loading your saved trips…
        </p>
      )}

      {state.status === "error" && (
        <div className="flex flex-col items-start gap-4">
          <StatusMessage tone="error" className="w-full">
            {state.message}
          </StatusMessage>
          <Button
            onClick={() => {
              setState({ status: "loading" });
              setReloadKey((key) => key + 1);
            }}
          >
            Try again
          </Button>
        </div>
      )}

      {state.status === "ready" && state.items.length === 0 && (
        <div className="flex flex-col items-start gap-4">
          <p className="text-ink/80 max-w-[var(--container-prose)] text-[0.9375rem]">
            Trips you save from the itinerary planner appear here, with their dates and the number
            of places to visit.
          </p>
          <ButtonLink href="/plan">Plan a trip</ButtonLink>
        </div>
      )}

      {trips && state.status === "ready" && state.items.length > 0 && (
        <div className="flex flex-col gap-4">
          {USE_SAMPLE_ITINERARIES && (
            <StatusMessage tone="info" label="Sample trips">
              These trips are examples. Itineraries you save in the planner will replace them.
            </StatusMessage>
          )}
          <ul className="rounded-card border-ink/12 bg-ivory shadow-soft divide-ink/10 divide-y border">
            {trips.upcoming.map((trip) => (
              <TripRow key={trip.id} trip={trip} past={false} />
            ))}
            {trips.past.map((trip) => (
              <TripRow key={trip.id} trip={trip} past />
            ))}
          </ul>
          <div>
            <ButtonLink href="/plan">Plan a new trip</ButtonLink>
          </div>
        </div>
      )}
    </AccountSection>
  );
}

function TripRow({ trip, past }: { trip: SavedItinerary; past: boolean }) {
  const start = localDate(trip.start_date);
  const end = localDate(trip.end_date);

  return (
    <li className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:gap-6 sm:p-6">
      {/* Tear-off calendar leaf with the first day of the trip. */}
      <div
        aria-hidden="true"
        className={cn(
          "rounded-control flex w-16 shrink-0 flex-col items-center overflow-hidden border text-center",
          past ? "border-ink/12 text-ink/60" : "border-lagoon/40 text-ink",
        )}
      >
        <span
          className={cn(
            "w-full py-0.5 text-xs font-semibold",
            past ? "bg-ink/8" : "bg-lagoon text-ivory",
          )}
        >
          {shortMonth.format(start)}
        </span>
        <span className="py-1.5 font-serif text-2xl leading-none tabular-nums">
          {shortDay.format(start)}
        </span>
      </div>

      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className={cn("text-lg font-semibold", past ? "text-ink/70" : "text-ink")}>
            {trip.destination}, {trip.country}
          </h3>
          {past && (
            <span className="rounded-control bg-ink/8 text-ink/70 px-2 py-0.5 text-xs font-semibold">
              Past trip
            </span>
          )}
        </div>
        <p className="text-ink/75 text-[0.9375rem]">
          <time dateTime={trip.start_date}>{fullRange.formatRange(start, end)}</time>
        </p>
      </div>

      <div className="text-ink/75 flex flex-col gap-0.5 text-sm sm:items-end sm:text-right">
        <span className="text-ink font-semibold">
          {plural(trip.day_count, "day", "days")}, {plural(trip.stop_count, "stop", "stops")}
        </span>
        <span>
          Saved <time dateTime={trip.saved_at}>{savedOn.format(new Date(trip.saved_at))}</time>
        </span>
      </div>
    </li>
  );
}
