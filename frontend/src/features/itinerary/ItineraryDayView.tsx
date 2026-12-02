"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import type {
  GeneratedItinerary,
  ItineraryDay,
  ScheduledItineraryItem,
  TimeSlotName,
} from "@/types/itinerary";

type ItineraryDayViewProps = {
  itinerary: GeneratedItinerary | null;
  selectedPoiId?: string | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  onSelectVisit?: (item: ScheduledItineraryItem) => void;
};

const SLOT_LABELS: Record<TimeSlotName, string> = {
  morning: "Morning",
  afternoon: "Afternoon",
  evening: "Evening",
};

function formatTime(raw: string): string {
  return raw.slice(0, 5);
}

function formatDestinationTitle(slug: string): string {
  return slug
    .split("-")
    .map((part) => (part ? part[0].toUpperCase() + part.slice(1) : ""))
    .join(" ");
}

function formatVisitCost(item: ScheduledItineraryItem): string {
  if (item.admission_fee_status === "free" || item.admission_cost_eur === 0) return "Free";
  if (item.admission_fee_status === "known_amount" && item.admission_cost_eur !== null) {
    return `€${item.admission_cost_eur}`;
  }
  if (item.admission_fee_status === "paid_unknown_amount") return "Paid (amount unconfirmed)";
  return "Cost unconfirmed";
}

export function ItineraryDayView({
  itinerary,
  selectedPoiId = null,
  loading = false,
  error = null,
  onRetry,
  onSelectVisit,
}: ItineraryDayViewProps) {
  const [selectedDay, setSelectedDay] = useState<number | "all">(1);

  if (loading) {
    return (
      <p role="status" className="text-ink/75 text-base">
        Building your day-by-day itinerary…
      </p>
    );
  }

  if (error) {
    return (
      <div
        className={
          "rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-4 border p-6"
        }
      >
        <StatusMessage tone="error">{error}</StatusMessage>
        {onRetry && (
          <div>
            <Button variant="primary" onClick={onRetry}>
              Try again
            </Button>
          </div>
        )}
      </div>
    );
  }

  if (!itinerary) {
    return (
      <StatusMessage tone="info">
        No itinerary has been generated yet for this trip.
      </StatusMessage>
    );
  }

  const totalScheduled = itinerary.days.reduce((sum, day) => sum + day.items.length, 0);
  const visibleDays: ItineraryDay[] =
    selectedDay === "all" || itinerary.days.length === 1
      ? itinerary.days
      : itinerary.days.filter((day) => day.day_index === selectedDay);

  const displayedDays = visibleDays.length > 0 ? visibleDays : itinerary.days.slice(0, 1);

  return (
    <section aria-labelledby="itinerary-heading" className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <p className="text-lagoon text-sm font-semibold">Day-by-day itinerary</p>
        <h2 id="itinerary-heading" className="text-ink font-serif text-2xl sm:text-3xl">
          {formatDestinationTitle(itinerary.destination_slug)} ({itinerary.day_count}{" "}
          {itinerary.day_count === 1 ? "day" : "days"})
        </h2>
        <p className="text-ink/75 text-sm">
          {itinerary.start_date} to {itinerary.end_date} · {itinerary.timezone} ·{" "}
          {totalScheduled} {totalScheduled === 1 ? "visit" : "visits"} scheduled
        </p>
      </header>

      {itinerary.warnings.map((warning) => (
        <StatusMessage key={warning} tone="warning">
          {warning}
        </StatusMessage>
      ))}

      {itinerary.days.length > 1 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Select itinerary day">
          {itinerary.days.map((day) => (
            <Button
              key={day.day_index}
              size="md"
              variant={selectedDay === day.day_index ? "primary" : "secondary"}
              aria-pressed={selectedDay === day.day_index}
              onClick={() => setSelectedDay(day.day_index)}
            >
              Day {day.day_index} ({day.items.length})
            </Button>
          ))}
          <Button
            size="md"
            variant={selectedDay === "all" ? "primary" : "secondary"}
            aria-pressed={selectedDay === "all"}
            onClick={() => setSelectedDay("all")}
          >
            All days
          </Button>
        </div>
      )}

      <div className="flex flex-col gap-6">
        {displayedDays.map((day) => (
          <article
            key={day.day_index}
            aria-label={`Day ${day.day_index}`}
            className="rounded-card border-ink/12 bg-ivory shadow-soft border p-6"
          >
            <header
              className={
                "border-ink/10 mb-4 flex flex-wrap items-baseline " +
                "justify-between gap-2 border-b pb-3"
              }
            >
              <h3 className="text-ink text-xl font-semibold">
                Day {day.day_index} · {day.scheduled_date}
              </h3>
              <p className="text-ink/75 text-sm tabular-nums">
                {day.items.length} {day.items.length === 1 ? "visit" : "visits"} ·{" "}
                {day.free_minutes} min free
              </p>
            </header>

            {day.items.length === 0 ? (
              <p className="text-ink/75 text-[0.9375rem]">
                No visits scheduled for this day — {day.free_minutes} minutes of free time
                available.
              </p>
            ) : (
              <ol className="flex flex-col gap-4">
                {day.items.map((item) => {
                  const isSelected = selectedPoiId === item.poi_id;
                  return (
                    <li
                      key={`${day.day_index}-${item.position}-${item.poi_id}`}
                      className={cn(
                        "rounded-control border p-4 transition-colors",
                        isSelected
                          ? "border-lagoon bg-sky/20"
                          : "border-ink/12 bg-ivory",
                      )}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="flex min-w-0 flex-1 flex-col gap-1">
                          <div
                            className={
                              "flex flex-wrap items-center gap-2 text-xs font-semibold"
                            }
                          >
                            <span
                              className={
                                "rounded-control bg-lagoon text-ivory px-2 py-0.5 tabular-nums"
                              }
                            >
                              #{item.position}
                            </span>
                            <span className="text-ink tabular-nums">
                              {formatTime(item.start_time)}–{formatTime(item.end_time)}
                            </span>
                            <span className="rounded-control bg-sky/40 text-ink px-2 py-0.5">
                              {SLOT_LABELS[item.time_slot]}
                            </span>
                            {item.pinned && (
                              <span className="rounded-control bg-sun/70 text-ink px-2 py-0.5">
                                Pinned
                              </span>
                            )}
                            {!item.pinned && item.selected_by_user && (
                              <span className="rounded-control bg-sage/60 text-ink px-2 py-0.5">
                                Selected
                              </span>
                            )}
                          </div>

                          <h4 className="text-ink text-lg font-semibold">{item.name}</h4>

                          <p className="text-ink/75 text-sm">
                            {item.category} · {item.duration_minutes} min · {formatVisitCost(item)}
                          </p>

                          {item.opening_hours_status !== "known" && (
                            <p className="text-ink/80 text-xs font-medium">
                              Opening hours unconfirmed
                              {item.opening_hours_warning
                                ? ` — ${item.opening_hours_warning}`
                                : ""}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          {onSelectVisit && (
                            <Button
                              size="md"
                              variant={isSelected ? "primary" : "secondary"}
                              aria-pressed={isSelected}
                              onClick={() => onSelectVisit(item)}
                            >
                              {isSelected ? "Selected stop" : "Show on map"}
                            </Button>
                          )}
                        </div>
                      </div>

                      {item.website && (
                        <p className="mt-2 text-sm">
                          <a
                            href={item.website}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-lagoon font-semibold underline underline-offset-4"
                          >
                            Visit website
                          </a>
                        </p>
                      )}
                    </li>
                  );
                })}
              </ol>
            )}
          </article>
        ))}
      </div>

      {itinerary.infeasible_selections.length > 0 && (
        <section
          aria-labelledby="unscheduled-selections-heading"
          className="rounded-card border-apricot bg-apricot/30 border p-5"
        >
          <h3 id="unscheduled-selections-heading" className="text-ink text-lg font-semibold">
            Could not be scheduled
          </h3>
          <ul className="mt-3 flex flex-col gap-2">
            {itinerary.infeasible_selections.map((entry) => (
              <li key={`${entry.poi_id}-${entry.reason_code}`} className="text-ink text-sm">
                <strong className="font-semibold">{entry.name}:</strong> {entry.explanation}
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}
