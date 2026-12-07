"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { cn } from "@/lib/cn";
import {
  addMonths,
  formatDateRange,
  formatTripLength,
  inclusiveDayCount,
  monthOf,
  todayIso,
  toIsoDate,
} from "@/lib/dates/calendar";
import { fetchDestinations } from "@/lib/destinations/api";
import { rememberTripPlan } from "@/lib/itineraries/trip-plan-storage";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { destinationPicksHref } from "@/lib/profile/destination-picks";
import { useSession } from "@/lib/session/SessionProvider";
import type { Destination } from "@/types/destination";
import type { InterestScores } from "@/types/profile";

import { BudgetStep } from "./BudgetStep";
import { DateRangeCalendar } from "./DateRangeCalendar";
import { DestinationChoice } from "./DestinationChoice";
import { StartingPointChoice, StepFrame, TripTypeChoice } from "./steps";
import { TravelersStep } from "./TravelersStep";
import {
  budgetForApi,
  budgetTier,
  describeTravelers,
  estimateTotal,
  formatEstimate,
  formatTierRange,
  INITIAL_TRAVELERS,
  MAX_MONTHS_AHEAD,
  MAX_TRIP_DAYS,
  TIER_FOR_COMFORT,
  travelersComplete,
  TRIP_TYPES,
  tripTypeLabel,
  type BudgetTier,
  type DateRange,
  type StartingPoint,
  type Travelers,
  type TripPlanRequest,
  type TripType,
} from "./trip-plan";
import { TripDayStrip } from "./TripDayStrip";

type PlanTripWizardProps = {
  /** Slug of a city to plan, from links such as a city's places page. */
  initialDestinationSlug?: string | null;
  /** Today's date, for tests. */
  today?: string;
};

type StepId = "start" | "destination" | "type" | "travelers" | "budget" | "dates" | "review";

const STEP_NAMES: Record<StepId, string> = {
  start: "Start",
  destination: "City",
  type: "Trip type",
  travelers: "Travelers",
  budget: "Budget",
  dates: "Dates",
  review: "Review",
};

const HEADING_IDS: Record<StepId, string> = {
  start: "plan-step-start",
  destination: "plan-step-destination",
  type: "plan-step-type",
  travelers: "plan-step-travelers",
  budget: "plan-step-budget",
  dates: "plan-step-dates",
  review: "plan-step-review",
};

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; destinations: Destination[] };

export function PlanTripWizard({ initialDestinationSlug = null, today }: PlanTripWizardProps) {
  const router = useRouter();
  const session = useSession();
  const userId = session.user?.id ?? null;

  const selfPath = initialDestinationSlug
    ? `/plan?destination=${encodeURIComponent(initialDestinationSlug)}`
    : "/plan";

  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);

  const [startingPoint, setStartingPoint] = useState<StartingPoint | null>(null);
  const [destinationId, setDestinationId] = useState<string | null>(null);
  const [tripType, setTripType] = useState<TripType | null>(null);
  const [travelers, setTravelers] = useState<Travelers>(INITIAL_TRAVELERS);
  const [budget, setBudget] = useState<BudgetTier | null>(null);
  const [suggestedBudget, setSuggestedBudget] = useState<BudgetTier | null>(null);
  const [profileInterests, setProfileInterests] = useState<InterestScores | null>(null);
  const [range, setRange] = useState<DateRange>({ start: null, end: null });
  const [stepIndex, setStepIndex] = useState(0);
  const [confirmed, setConfirmed] = useState<TripPlanRequest | null>(null);

  const headingRef = useRef<HTMLDivElement>(null);
  const moveFocusRef = useRef(false);

  const minDate = today ?? todayIso();
  const maxDate = useMemo(() => {
    const last = addMonths(monthOf(minDate), MAX_MONTHS_AHEAD);
    return toIsoDate(new Date(last.year, last.month + 1, 0));
  }, [minDate]);

  useEffect(() => {
    if (session.status === "signed-out") router.replace(withNext("/login", selfPath));
  }, [session.status, router, selfPath]);

  useEffect(() => {
    if (session.status !== "signed-in" || !userId) return;
    const controller = new AbortController();
    let cancelled = false;

    async function run() {
      try {
        const token = await getAccessToken();
        if (cancelled) return;
        if (!token) {
          router.replace(withNext("/login", selfPath));
          return;
        }
        const [profile, destinations] = await Promise.all([
          fetchUserProfile(token),
          fetchDestinations(controller.signal),
        ]);
        if (cancelled) return;

        // The itinerary follows the traveler profile, so it has to exist first.
        if (!profile.onboarding_completed) {
          router.replace(`/onboarding?next=${encodeURIComponent(selfPath)}`);
          return;
        }
        if (!profile.destination_picks_completed) {
          router.replace(destinationPicksHref(selfPath));
          return;
        }

        const comfort = profile.travel_preferences?.comfort_preference;
        setSuggestedBudget(comfort ? TIER_FOR_COMFORT[comfort] : null);
        setProfileInterests(profile.interest_scores);

        const preset = initialDestinationSlug
          ? destinations.find((d) => d.slug === initialDestinationSlug)
          : undefined;
        if (preset) {
          // Arriving from a city: that choice is made, so the planner opens on the travelers.
          setStartingPoint("known");
          setDestinationId(preset.id);
          setStepIndex(2);
        }
        setLoad({ status: "ready", destinations });
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ProfileApiError && error.status === 401) {
          router.replace(withNext("/login", selfPath));
          return;
        }
        setLoad({
          status: "error",
          message: "We could not load the planner. Check your connection and try again.",
        });
      }
    }

    void run();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [session.status, userId, reloadKey, router, selfPath, initialDestinationSlug]);

  const steps: StepId[] = [
    "start",
    startingPoint === "suggest" ? "type" : "destination",
    "travelers",
    "budget",
    "dates",
    "review",
  ];
  const step = steps[stepIndex];

  // Moving between steps puts focus on the new step's heading, so it is announced.
  useEffect(() => {
    if (!moveFocusRef.current) return;
    moveFocusRef.current = false;
    headingRef.current?.querySelector<HTMLElement>("h2")?.focus();
  }, [stepIndex, startingPoint, confirmed]);

  function goTo(index: number) {
    moveFocusRef.current = true;
    setStepIndex(index);
  }

  if (
    session.status === "loading" ||
    (session.status === "signed-in" && load.status === "loading")
  ) {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto max-w-3xl border p-8">
          <p role="status" className="text-ink/75 text-base">
            Loading the trip planner…
          </p>
        </div>
      </Container>
    );
  }

  if (session.status === "signed-out") return null;

  if (load.status === "error" || load.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-3xl flex-col gap-5 border p-8">
          <StatusMessage tone="error">
            {load.status === "error" ? load.message : "We could not load the planner."}
          </StatusMessage>
          <div>
            <Button
              onClick={() => {
                setLoad({ status: "loading" });
                setReloadKey((key) => key + 1);
              }}
            >
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  const { destinations } = load;
  const destination = destinations.find((d) => d.id === destinationId) ?? null;
  const cityCounts = Object.fromEntries(
    TRIP_TYPES.map(({ id }) => [id, destinations.filter((d) => d.primary_category === id).length]),
  ) as Record<TripType, number>;

  const canContinue: Record<StepId, boolean> = {
    start: startingPoint !== null,
    destination: destination !== null,
    type: tripType !== null,
    travelers: travelersComplete(travelers),
    budget: budget !== null,
    dates: range.start !== null && range.end !== null,
    review: true,
  };

  function handleContinue() {
    if (!canContinue[step]) return;
    if (step !== "review") {
      goTo(stepIndex + 1);
      return;
    }
    const request = buildRequest();
    if (!request) return;
    rememberTripPlan(request);
    moveFocusRef.current = true;
    setConfirmed(request);
  }

  function buildRequest(): TripPlanRequest | null {
    if (!range.start || !range.end || !budget || !travelersComplete(travelers)) return null;
    const days = inclusiveDayCount(range.start, range.end);
    const tier = budgetTier(budget);
    const common = {
      travelers,
      budget: {
        tier: budget,
        perPersonPerDay: { min: tier.min, max: tier.max },
        totalEur: budgetForApi(budget, days, travelers.count),
      },
      startDate: range.start,
      endDate: range.end,
    };
    if (startingPoint === "known" && destination) {
      const { id, slug, city, country } = destination;
      return { ...common, startingPoint: "known", destination: { id, slug, city, country } };
    }
    if (startingPoint === "suggest" && tripType) {
      return { ...common, startingPoint: "suggest", tripType };
    }
    return null;
  }

  const headingIds = HEADING_IDS;
  const stepOf = (id: StepId) => steps.indexOf(id);

  return (
    <Container className="py-10 sm:py-14">
      <div className="mx-auto flex max-w-3xl flex-col gap-6">
        <header className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <p className="text-lagoon text-sm font-semibold">Itinerary planner</p>
            <h1 className="text-ink font-serif text-[2rem] leading-tight sm:text-[2.5rem]">
              Plan a new trip
            </h1>
          </div>
          {!confirmed && <StepList steps={steps} current={stepIndex} onSelect={goTo} />}
        </header>

        <div
          ref={headingRef}
          className="rounded-card border-ink/12 bg-ivory shadow-soft border p-5 sm:p-8"
        >
          {confirmed ? (
            <Confirmation
              request={confirmed}
              headingId="plan-confirmed"
              onEdit={() => {
                setConfirmed(null);
                goTo(steps.indexOf("review"));
              }}
            />
          ) : (
            <>
              {step === "start" && (
                <StepFrame
                  headingId={headingIds.start}
                  heading="Do you already know where you want to go?"
                  hint="Either way, the itinerary follows your travel profile."
                >
                  <StartingPointChoice
                    value={startingPoint}
                    onChange={setStartingPoint}
                    labelledBy={headingIds.start}
                  />
                </StepFrame>
              )}

              {step === "destination" && (
                <StepFrame
                  headingId={headingIds.destination}
                  heading="Which city are you visiting?"
                  hint="These are the cities Voyage has enough places for to plan full days."
                >
                  <DestinationChoice
                    destinations={destinations}
                    value={destinationId}
                    onChange={setDestinationId}
                    labelledBy={headingIds.destination}
                    profileInterests={profileInterests}
                    onSuggestInstead={() => {
                      setStartingPoint("suggest");
                      moveFocusRef.current = true;
                    }}
                  />
                </StepFrame>
              )}

              {step === "type" && (
                <StepFrame
                  headingId={headingIds.type}
                  heading="What kind of trip do you want?"
                  hint="Voyage ranks the cities of this kind against your travel profile."
                >
                  <TripTypeChoice
                    value={tripType}
                    onChange={setTripType}
                    labelledBy={headingIds.type}
                    cityCounts={cityCounts}
                  />
                </StepFrame>
              )}

              {step === "travelers" && (
                <StepFrame
                  headingId={headingIds.travelers}
                  heading="Who is travelling?"
                  hint="Voyage paces the days and picks places that suit your group."
                >
                  <TravelersStep value={travelers} onChange={setTravelers} />
                </StepFrame>
              )}

              {step === "budget" && (
                <StepFrame
                  headingId={headingIds.budget}
                  heading="What is your budget?"
                  hint="Choose what each person expects to spend a day on places to stay, food, local transport and entrance fees, without flights. You can still change the plan once your itinerary is ready."
                >
                  <BudgetStep
                    value={budget}
                    onChange={setBudget}
                    labelledBy={headingIds.budget}
                    travelerCount={travelers.count}
                    suggested={suggestedBudget}
                  />
                </StepFrame>
              )}

              {step === "dates" && (
                <StepFrame
                  headingId={headingIds.dates}
                  heading={
                    destination && startingPoint === "known"
                      ? `When are you going to ${destination.city}?`
                      : "When are you travelling?"
                  }
                  hint={`Choose your first and last day. Trips can last up to ${MAX_TRIP_DAYS} days.`}
                >
                  <DateRangeCalendar
                    value={range}
                    onChange={setRange}
                    minDate={minDate}
                    maxDate={maxDate}
                    maxDays={MAX_TRIP_DAYS}
                    labelledBy={headingIds.dates}
                  />
                  {range.start && range.end && <TripDayStrip start={range.start} end={range.end} />}
                </StepFrame>
              )}

              {step === "review" && (
                <StepFrame
                  headingId={headingIds.review}
                  heading="Check your trip"
                  hint="Change anything that is not right, then create your itinerary."
                >
                  <dl className="border-ink/10 divide-ink/10 divide-y border-y">
                    <ReviewRow
                      term="Starting point"
                      onChange={() => goTo(0)}
                      changeLabel="Change starting point"
                    >
                      {startingPoint === "known" ? "I know where I want to go" : "Help me choose"}
                    </ReviewRow>
                    {startingPoint === "known" && destination ? (
                      <ReviewRow term="City" onChange={() => goTo(1)} changeLabel="Change city">
                        {destination.city}, {destination.country}
                      </ReviewRow>
                    ) : (
                      tripType && (
                        <ReviewRow
                          term="Trip type"
                          onChange={() => goTo(1)}
                          changeLabel="Change trip type"
                        >
                          {tripTypeLabel(tripType)}
                        </ReviewRow>
                      )
                    )}
                    <ReviewRow
                      term="Travelers"
                      onChange={() => goTo(stepOf("travelers"))}
                      changeLabel="Change travelers"
                    >
                      {describeTravelers(travelers)}
                    </ReviewRow>
                    {budget && (
                      <ReviewRow
                        term="Budget"
                        onChange={() => goTo(stepOf("budget"))}
                        changeLabel="Change budget"
                      >
                        {budgetTier(budget).label}, {formatTierRange(budget)} per person a day
                        {range.start && range.end && (
                          <span className="text-ink/70 block text-sm font-normal">
                            {sentenceCase(
                              formatEstimate(
                                estimateTotal(
                                  budget,
                                  inclusiveDayCount(range.start, range.end),
                                  travelers.count,
                                ),
                              ),
                            )}{" "}
                            in total for the whole trip
                          </span>
                        )}
                      </ReviewRow>
                    )}
                    {range.start && range.end && (
                      <ReviewRow
                        term="Dates"
                        onChange={() => goTo(stepOf("dates"))}
                        changeLabel="Change dates"
                      >
                        {formatDateRange(range.start, range.end)}
                        <span className="text-ink/70 block text-sm font-normal">
                          {formatTripLength(inclusiveDayCount(range.start, range.end))}
                        </span>
                      </ReviewRow>
                    )}
                  </dl>
                </StepFrame>
              )}

              <div className="border-ink/10 mt-8 flex items-center justify-between gap-4 border-t pt-6">
                <Button
                  variant="secondary"
                  size="md"
                  onClick={() => goTo(Math.max(0, stepIndex - 1))}
                  disabled={stepIndex === 0}
                >
                  Back
                </Button>
                <Button size="lg" onClick={handleContinue} disabled={!canContinue[step]}>
                  {step === "review" ? "Create itinerary" : "Continue"}
                </Button>
              </div>
            </>
          )}
        </div>
      </div>
    </Container>
  );
}

const sentenceCase = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * The steps, in order, in equal columns: every circle has the same size, every label sits
 * centred under its circle, and each line runs between two circles with the same gap at
 * both ends. Steps already passed are buttons that return to them.
 */
function StepList({
  steps,
  current,
  onSelect,
}: {
  steps: StepId[];
  current: number;
  onSelect: (index: number) => void;
}) {
  return (
    <nav aria-label="Planner steps">
      <p className="text-ink/75 mb-3 text-sm sm:sr-only">
        Step {current + 1} of {steps.length}: {STEP_NAMES[steps[current]]}
      </p>
      <ol
        className="grid"
        style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }}
      >
        {steps.map((id, i) => {
          const done = i < current;
          const isCurrent = i === current;
          const marker = (
            <>
              <span
                aria-hidden="true"
                className={cn(
                  "flex size-9 items-center justify-center rounded-full border-2 text-sm font-semibold",
                  isCurrent && "border-lagoon bg-lagoon text-ivory",
                  done && "border-sky bg-sky text-ink",
                  !done && !isCurrent && "border-ink/20 bg-ivory text-ink/60",
                )}
              >
                {i + 1}
              </span>
              <span
                className={cn(
                  "text-sm whitespace-nowrap max-sm:sr-only",
                  isCurrent ? "text-ink font-semibold" : done ? "text-ink" : "text-ink/60",
                )}
              >
                {STEP_NAMES[id]}
              </span>
            </>
          );
          const column = "flex w-full flex-col items-center gap-2 py-1";
          return (
            <li key={id} className="relative flex justify-center">
              {/* From this circle's edge to the next circle's edge: centre ± (18 px radius + a gap of 4 px on phones, 10 px from sm up). */}
              {i < steps.length - 1 && (
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute top-[1.375rem] right-[calc(-50%+1.375rem)] left-[calc(50%+1.375rem)] h-0.5 -translate-y-1/2 rounded-full sm:right-[calc(-50%+1.75rem)] sm:left-[calc(50%+1.75rem)]",
                    done ? "bg-sky" : "bg-ink/15",
                  )}
                />
              )}
              {done ? (
                <button
                  type="button"
                  onClick={() => onSelect(i)}
                  className={cn(
                    column,
                    "rounded-control focus-visible:outline-ink group focus-visible:outline-2 focus-visible:outline-offset-2",
                  )}
                >
                  {marker}
                  <span className="sr-only">, done. Go back to this step</span>
                </button>
              ) : (
                <span className={column} aria-current={isCurrent ? "step" : undefined}>
                  {marker}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function ReviewRow({
  term,
  children,
  onChange,
  changeLabel,
}: {
  term: string;
  children: React.ReactNode;
  onChange: () => void;
  changeLabel: string;
}) {
  return (
    <div className="flex items-start justify-between gap-4 py-4">
      <div className="flex flex-col gap-1">
        <dt className="text-ink/70 text-sm">{term}</dt>
        <dd className="text-ink text-base font-semibold">{children}</dd>
      </div>
      <button
        type="button"
        onClick={onChange}
        aria-label={changeLabel}
        className="rounded-control text-lagoon hover:bg-sky/30 focus-visible:outline-ink min-h-11 shrink-0 px-3 text-[0.9375rem] font-semibold transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none"
      >
        Change
      </button>
    </div>
  );
}

function Confirmation({
  request,
  headingId,
  onEdit,
}: {
  request: TripPlanRequest;
  headingId: string;
  onEdit: () => void;
}) {
  const where =
    request.startingPoint === "known"
      ? `${request.destination.city}, ${request.destination.country}`
      : `${tripTypeLabel(request.tripType)} trip, city to be suggested`;

  return (
    <StepFrame
      headingId={headingId}
      heading="Trip details confirmed"
      hint="Voyage will use them, with your travel profile, to build your day-by-day itinerary."
    >
      <StatusMessage tone="success" label="Confirmed">
        {where}, {formatDateRange(request.startDate, request.endDate)} (
        {formatTripLength(inclusiveDayCount(request.startDate, request.endDate))}).{" "}
        {describeTravelers(request.travelers)},{" "}
        {budgetTier(request.budget.tier).label.toLowerCase()} budget.
      </StatusMessage>
      <TripDayStrip start={request.startDate} end={request.endDate} />
      <div className="flex flex-wrap gap-3">
        {request.startingPoint === "known" ? (
          <ButtonLink href={`/destinations/${request.destination.slug}`} size="lg">
            Explore places in {request.destination.city}
          </ButtonLink>
        ) : (
          <ButtonLink href="/destinations" size="lg">
            See the cities on the map
          </ButtonLink>
        )}
        <Button variant="secondary" size="lg" onClick={onEdit}>
          Change trip details
        </Button>
      </div>
    </StepFrame>
  );
}
