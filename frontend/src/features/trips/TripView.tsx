"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Container } from "@/components/layout/Container";
import { MapView } from "@/components/map/MapView";
import type { MapMarker } from "@/components/map/types";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { cn } from "@/lib/cn";
import {
  eachDay,
  formatDateRange,
  formatMediumDate,
  formatTripLength,
  inclusiveDayCount,
} from "@/lib/dates/calendar";
import { readTripPlan } from "@/lib/itineraries/trip-plan-storage";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";
import { fetchTripItinerary } from "@/lib/trips/api";
import { POI_CATEGORIES } from "@/features/destinations/poi-categories";
import { TripDayStrip } from "@/features/plan/TripDayStrip";
import {
  budgetTier,
  describeTravelers,
  formatTierRange,
  travelersFromTrip,
} from "@/features/plan/trip-plan";
import type { POICategory } from "@/types/poi";
import type { ItineraryItem, SavedTripDetail, TimeSlot } from "@/types/trip";

type LoadState =
  | { status: "loading" }
  | { status: "not-found" }
  | { status: "error" }
  | { status: "ready"; trip: SavedTripDetail };

const SLOTS: { id: TimeSlot; label: string }[] = [
  { id: "morning", label: "Morning" },
  { id: "afternoon", label: "Afternoon" },
  { id: "evening", label: "Evening" },
];

const euros = new Intl.NumberFormat("en-GB", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});

const money = (value: number | string) => euros.format(Number(value));

/** "09:30" from "09:30:00". */
const clock = (time: string) => time.slice(0, 5);

function categoryLabel(category: string) {
  return POI_CATEGORIES[category as POICategory]?.label ?? category;
}

function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const mins = minutes % 60;
  if (hours === 0) return `${mins} min`;
  return mins === 0 ? `${hours}h` : `${hours}h ${mins}m`;
}

function openingHoursAlert(item: ItineraryItem): string | null {
  if (item.opening_hours_warning) return item.opening_hours_warning;
  if (item.opening_hours_status === "unknown") {
    return "Opening hours are not known. Check before you go.";
  }
  if (item.opening_hours_status === "unverified") {
    return "Opening hours could not be verified. Check before you go.";
  }
  return null;
}

/** One trip: its details, and its itinerary day by day with a map of each day. */
export function TripView({ tripId }: { tripId: string }) {
  const router = useRouter();
  const session = useSession();
  const userId = session.user?.id ?? null;
  const selfPath = `/trips/${encodeURIComponent(tripId)}`;

  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);

  useEffect(() => {
    if (session.status === "signed-out") router.replace(withNext("/login", selfPath));
  }, [session.status, router, selfPath]);

  useEffect(() => {
    if (session.status !== "signed-in" || !userId) return;
    let cancelled = false;

    async function run() {
      try {
        const token = await getAccessToken();
        if (cancelled) return;
        if (!token) {
          router.replace(withNext("/login", selfPath));
          return;
        }
        const trip = await fetchTripItinerary(token, tripId);
        if (!cancelled) setState({ status: "ready", trip });
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ProfileApiError && error.status === 401) {
          router.replace(withNext("/login", selfPath));
          return;
        }
        // An id that is not a trip of this traveler reads as a missing trip (404 or 422).
        if (error instanceof ProfileApiError && (error.status === 404 || error.status === 422)) {
          setState({ status: "not-found" });
          return;
        }
        setState({ status: "error" });
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, userId, tripId, attempt, router, selfPath]);

  const trip = state.status === "ready" ? state.trip : null;
  const plan = useMemo(() => (trip ? readTripPlan(trip.id) : null), [trip]);
  const itemsByDay = useMemo(() => {
    const map = new Map<string, ItineraryItem[]>();
    for (const item of trip?.itinerary_items ?? []) {
      map.set(item.scheduled_date, [...(map.get(item.scheduled_date) ?? []), item]);
    }
    for (const items of map.values()) {
      items.sort((a, b) => a.start_time.localeCompare(b.start_time) || a.position - b.position);
    }
    return map;
  }, [trip]);

  if (session.status === "loading" || state.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75">
          Loading your trip…
        </p>
      </Container>
    );
  }
  if (session.status === "signed-out") return null;

  if (state.status === "not-found") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col items-start gap-4 border p-8">
          <h1 className="text-ink text-xl font-semibold">This trip could not be found</h1>
          <p className="text-ink/80">
            It may have been removed, or it belongs to another account. Your trips are listed on
            your account page.
          </p>
          <div className="flex flex-wrap gap-3">
            <ButtonLink href="/profile">Go to your trips</ButtonLink>
            <ButtonLink href="/plan" variant="secondary">
              Plan a trip
            </ButtonLink>
          </div>
        </div>
      </Container>
    );
  }

  if (state.status === "error" || !trip) {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col gap-4 border p-8">
          <StatusMessage tone="error">
            We could not load this trip. Check your connection and try again.
          </StatusMessage>
          <div>
            <Button
              onClick={() => {
                setState({ status: "loading" });
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  const days = eachDay(trip.start_date, trip.end_date);
  const hasItinerary = trip.itinerary_items.length > 0;
  const day = selectedDay && days.includes(selectedDay) ? selectedDay : days[0];
  const dayItems = itemsByDay.get(day) ?? [];
  const activeItemId = dayItems.some((item) => item.id === selectedItemId) ? selectedItemId : null;
  const orderByItemId = new Map(dayItems.map((item, index) => [item.id, index + 1]));
  const usedSlots = new Set(dayItems.map((item) => item.time_slot)).size;
  const city = trip.destination?.city ?? "Your trip";
  const travelersText = describeTravelers(travelersFromTrip(trip));

  return (
    <Container className="py-10 sm:py-14">
      <div className="mx-auto flex max-w-5xl flex-col gap-8">
        <header className="flex flex-col gap-3">
          <p className="text-lagoon text-sm font-semibold">
            {trip.status === "draft" ? "Trip in progress" : "Saved trip"}
          </p>
          <h1 className="text-ink font-serif text-[2rem] leading-tight sm:text-[2.5rem]">
            {city}
            {trip.destination && (
              <span className="text-ink/60 font-sans text-xl"> {trip.destination.country}</span>
            )}
          </h1>
          <dl className="text-ink/80 flex flex-wrap gap-x-8 gap-y-2 text-[0.9375rem]">
            <Fact term="Dates">
              {formatDateRange(trip.start_date, trip.end_date)} (
              {formatTripLength(inclusiveDayCount(trip.start_date, trip.end_date))})
            </Fact>
            <Fact term="Travelers">{travelersText}</Fact>
            <Fact term="Budget">
              {plan
                ? `${budgetTier(plan.budget.tier).label}, ${formatTierRange(plan.budget.tier)} per person a day`
                : `${money(trip.total_budget_eur)} in total`}
            </Fact>
          </dl>
        </header>

        {!hasItinerary ? (
          <section
            aria-labelledby="trip-empty-heading"
            className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-6 border p-6 sm:p-8"
          >
            <div className="flex flex-col gap-2">
              <h2 id="trip-empty-heading" className="text-ink text-xl font-semibold">
                Your days are not planned yet
              </h2>
              <p className="text-ink/80 max-w-[var(--container-prose)]">
                Voyage has saved your trip. The places for each day appear here as soon as your
                itinerary is built. Meanwhile, you can look at what {city} has to offer.
              </p>
            </div>
            <TripDayStrip start={trip.start_date} end={trip.end_date} />
            <div className="flex flex-wrap gap-3">
              {trip.destination && (
                <ButtonLink href={`/destinations/${trip.destination.slug}`} size="lg">
                  Explore places in {city}
                </ButtonLink>
              )}
              <ButtonLink href="/profile" variant="secondary" size="lg">
                See all your trips
              </ButtonLink>
            </div>
          </section>
        ) : (
          <section aria-labelledby="trip-days-heading" className="flex flex-col gap-5">
            <h2 id="trip-days-heading" className="text-ink text-xl font-semibold">
              Day by day
            </h2>
            <div
              role="group"
              aria-label="Choose a day"
              className="-m-1 flex gap-2 overflow-x-auto p-1"
            >
              {days.map((date, i) => {
                const pressed = date === day;
                const count = itemsByDay.get(date)?.length ?? 0;
                return (
                  <button
                    key={date}
                    type="button"
                    aria-pressed={pressed}
                    onClick={() => {
                      setSelectedDay(date);
                      setSelectedItemId(null);
                    }}
                    className={cn(
                      "rounded-control focus-visible:outline-ink flex min-w-[5.5rem] shrink-0 flex-col items-center border px-3 py-2 transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none",
                      pressed
                        ? "border-lagoon bg-lagoon text-ivory"
                        : "border-aqua bg-ivory text-ink hover:bg-sky/20",
                    )}
                  >
                    <span className="text-xs font-semibold">Day {i + 1}</span>
                    <span className="text-sm">{formatMediumDate(date)}</span>
                    <span className={cn("text-xs", pressed ? "text-ivory/80" : "text-ink/65")}>
                      {count === 1 ? "1 stop" : `${count} stops`}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
              <div className="rounded-card border-ink/12 bg-ivory shadow-soft border p-5 sm:p-6">
                {dayItems.length === 0 ? (
                  <p className="text-ink/80">
                    Nothing is planned on {formatMediumDate(day)}. A free day to wander.
                  </p>
                ) : (
                  <div className="flex flex-col gap-6">
                    {SLOTS.map(({ id, label }) => {
                      const items = dayItems.filter((item) => item.time_slot === id);
                      if (items.length === 0) return null;
                      return (
                        <div key={id} className="flex flex-col gap-3">
                          <h3 className="text-lagoon text-sm font-semibold">{label}</h3>
                          <ol className="flex flex-col gap-3">
                            {items.map((item) => (
                              <Stop
                                key={item.id}
                                item={item}
                                order={orderByItemId.get(item.id) ?? item.position}
                                selected={item.id === activeItemId}
                                onSelect={(idToSelect) =>
                                  setSelectedItemId((prev) =>
                                    prev === idToSelect ? null : idToSelect,
                                  )
                                }
                              />
                            ))}
                          </ol>
                        </div>
                      );
                    })}
                    {usedSlots < SLOTS.length && (
                      <p className="text-ink/70 text-sm">Free time left in the rest of the day.</p>
                    )}
                  </div>
                )}
              </div>
              {dayItems.length > 0 && (
                <MapView
                  label={`Map of day ${days.indexOf(day) + 1}`}
                  mode="itinerary"
                  selectedId={activeItemId}
                  selectedZoom={14}
                  onSelect={setSelectedItemId}
                  markers={dayItems.map((item, index): MapMarker => ({
                    id: item.id,
                    latitude: item.latitude,
                    longitude: item.longitude,
                    title: item.name,
                    subtitle: `${clock(item.start_time)}–${clock(item.end_time)}`,
                    category: item.category in POI_CATEGORIES ? item.category : "other",
                    order: index + 1,
                  }))}
                  categories={POI_CATEGORIES}
                  className="rounded-card h-80 overflow-hidden lg:sticky lg:top-24 lg:h-[28rem]"
                />
              )}
            </div>
          </section>
        )}

        {trip.cost_estimate && (
          <CostSummary
            estimate={trip.cost_estimate}
            tripDays={trip.trip_days}
            travelerCount={trip.traveler_count}
          />
        )}
      </div>
    </Container>
  );
}

function Fact({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col">
      <dt className="text-ink/65 text-sm">{term}</dt>
      <dd className="text-ink font-semibold">{children}</dd>
    </div>
  );
}

function Stop({
  item,
  order,
  selected,
  onSelect,
}: {
  item: ItineraryItem;
  order: number;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const hoursWarning = openingHoursAlert(item);

  return (
    <li>
      <button
        type="button"
        aria-pressed={selected}
        onClick={() => onSelect(item.id)}
        className={cn(
          "rounded-control focus-visible:outline-ink flex w-full flex-col gap-2 border p-4 text-left transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none sm:flex-row sm:gap-4",
          selected
            ? "border-lagoon bg-sky/20 ring-lagoon ring-1"
            : "border-ink/10 hover:border-lagoon/50 hover:bg-sky/10",
        )}
      >
        <div className="flex items-center gap-2.5 sm:w-[6rem] sm:shrink-0 sm:items-start">
          <span
            aria-hidden="true"
            className={cn(
              "inline-flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-bold tabular-nums",
              selected ? "bg-lagoon text-ivory" : "bg-sky text-ink",
            )}
          >
            {order}
          </span>
          <span className="text-ink flex gap-1.5 text-sm font-semibold tabular-nums sm:block">
            {clock(item.start_time)}
            <span aria-hidden="true" className="text-ink/60 font-normal sm:hidden">
              –
            </span>
            <span className="text-ink/60 font-normal sm:block">{clock(item.end_time)}</span>
          </span>
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <p className="text-ink font-semibold">{item.name}</p>
          <p className="text-ink/70 text-sm">
            {categoryLabel(item.category)} · {formatDuration(item.duration_minutes)}
            {item.admission_cost_eur !== null
              ? item.admission_cost_eur === 0
                ? ", free entry"
                : `, entry about ${money(item.admission_cost_eur)}`
              : item.admission_fee_status === "unknown"
                ? ", entry price unknown"
                : ""}
          </p>
          {item.opening_hours && <p className="text-ink/70 text-xs">Hours: {item.opening_hours}</p>}
          {hoursWarning && (
            <StatusMessage tone="warning" label="Opening hours" className="mt-1 text-sm">
              {hoursWarning}
            </StatusMessage>
          )}
          {item.notes && <p className="text-ink/80 text-sm">{item.notes}</p>}
        </div>
      </button>
    </li>
  );
}

function CostSummary({
  estimate,
  tripDays,
  travelerCount,
}: {
  estimate: NonNullable<SavedTripDetail["cost_estimate"]>;
  tripDays: number;
  travelerCount: number;
}) {
  const estimatedTotal = Number(estimate.estimated_total_eur);
  const groupBudget = Number(estimate.user_budget_eur);
  const remaining = Number(estimate.remaining_budget_eur);
  const nights = Math.max(0, tripDays - 1);
  const breakdown = estimate.cost_breakdown;
  const exclusions =
    estimate.exclusions.length === 0
      ? ["Flights and intercity transportation"]
      : estimate.exclusions.some((item) => /flight/i.test(item))
        ? estimate.exclusions
        : ["Flights", ...estimate.exclusions];

  return (
    <section
      aria-labelledby="trip-cost-heading"
      className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-5 border p-6 sm:p-8"
    >
      <div className="flex flex-col gap-1">
        <h2 id="trip-cost-heading" className="text-ink text-xl font-semibold">
          Estimated group cost
        </h2>
        <p className="text-ink/70 text-sm">
          {travelerCount} {travelerCount === 1 ? "traveler" : "travelers"} · {tripDays}{" "}
          {tripDays === 1 ? "day" : "days"}, {nights} {nights === 1 ? "night" : "nights"}
          {estimate.is_indicative ? " · Indicative estimate" : ""}
        </p>
      </div>
      <dl className="grid gap-4 sm:grid-cols-3">
        <Fact term="Estimated total">
          <span>{money(estimatedTotal)}</span>
          {travelerCount > 1 && (
            <span className="text-ink/70 block text-xs font-normal">
              About {money(estimatedTotal / travelerCount)} per person
            </span>
          )}
        </Fact>
        <Fact term="Group budget">{money(groupBudget)}</Fact>
        <Fact term={remaining >= 0 ? "Remaining budget" : "Over budget"}>
          {money(Math.abs(remaining))}
        </Fact>
      </dl>
      {breakdown && (
        <dl
          aria-label="Cost breakdown by category"
          className="border-ink/10 grid gap-3 border-t pt-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <Fact term={`Accommodation (${nights} ${nights === 1 ? "night" : "nights"})`}>
            {money(breakdown.accommodation_eur)}
          </Fact>
          <Fact term="Food">{money(breakdown.food_eur)}</Fact>
          <Fact term="Local transport">{money(breakdown.local_transport_eur)}</Fact>
          <Fact term="Attractions & admissions">{money(breakdown.attractions_eur)}</Fact>
        </dl>
      )}
      {breakdown && breakdown.unknown_admission_count > 0 && (
        <StatusMessage tone="warning" label="Unknown prices">
          {breakdown.unknown_admission_count} scheduled{" "}
          {breakdown.unknown_admission_count === 1 ? "visit has" : "visits have"} unknown admission
          prices and {breakdown.unknown_admission_count === 1 ? "is" : "are"} excluded from the
          attractions subtotal.
        </StatusMessage>
      )}
      {estimate.warnings.length > 0 && (
        <StatusMessage tone="warning">{estimate.warnings.join(" ")}</StatusMessage>
      )}
      <p className="text-ink/70 text-sm">Not included: {exclusions.join(", ")}.</p>
    </section>
  );
}
