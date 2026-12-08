"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button } from "@/components/ui/Button";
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
import {
  clearPlanDraft,
  readPlanDraft,
  rememberTripPlan,
  writePlanDraft,
} from "@/lib/itineraries/trip-plan-storage";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { fetchDestinationPicks } from "@/lib/profile/destination-picks";
import { placeTagsHref } from "@/lib/profile/place-tags";
import { fetchDestinationRecommendations } from "@/lib/recommendations/api";
import { useSession } from "@/lib/session/SessionProvider";
import { assignTripDestination, createTrip, fetchTrip } from "@/lib/trips/api";
import type { Destination } from "@/types/destination";
import type { ClimatePreference, InterestScores } from "@/types/profile";
import type { DestinationRecommendationsResponse } from "@/types/recommendation";
import type { TripTravelGroup } from "@/types/trip";

import { BudgetStep } from "./BudgetStep";
import { DateRangeCalendar } from "./DateRangeCalendar";
import { DestinationChoice } from "./DestinationChoice";
import { type PickLists, profileMatches } from "./destination-match";
import { StartingPointChoice, StepFrame, TripTypeChoice } from "./steps";
import { SuggestionsStep } from "./SuggestionsStep";
import { TravelersStep } from "./TravelersStep";
import {
  budgetFit,
  dailyCost,
  rankSuggestions,
  suggestionsFromRecommendations,
  typicalTier,
} from "./trip-fit";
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
  toCreatePayload,
  travelersComplete,
  travelersFromTrip,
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
import { useTripWeatherPreview } from "./useTripWeatherPreview";
import { weatherCoverageMeta, WeatherPreviewCard } from "./WeatherPreviewCard";

type PlanTripWizardProps = {
  /** Slug of a city to plan, from links such as a city's places page. */
  initialDestinationSlug?: string | null;
  /** Opens on "Help me choose", from the homepage's discovery path. */
  initialStart?: StartingPoint | null;
  /** Existing trip draft ID to attach or change its destination (VOY-100). */
  initialTripId?: string | null;
  /** Today's date, for tests. */
  today?: string;
};

type StepId =
  "start" | "destination" | "type" | "travelers" | "budget" | "dates" | "suggestions" | "review";

const STEP_NAMES: Record<StepId, string> = {
  start: "Start",
  destination: "City",
  type: "Trip type",
  travelers: "Travelers",
  budget: "Budget",
  dates: "Dates",
  suggestions: "Cities",
  review: "Review",
};

const HEADING_IDS: Record<StepId, string> = {
  start: "plan-step-start",
  destination: "plan-step-destination",
  type: "plan-step-type",
  travelers: "plan-step-travelers",
  budget: "plan-step-budget",
  dates: "plan-step-dates",
  suggestions: "plan-step-suggestions",
  review: "plan-step-review",
};

/** The steps for each starting point. Suggestions need the dates, for the weather. */
function stepsFor(startingPoint: StartingPoint | null): StepId[] {
  return startingPoint === "suggest"
    ? ["start", "type", "travelers", "budget", "dates", "suggestions", "review"]
    : ["start", "destination", "travelers", "budget", "dates", "review"];
}

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; destinations: Destination[] };

type ProfileHints = {
  interests: InterestScores | null;
  /** The traveler's destination picks, which shape the matches with the questionnaire. */
  picks: PickLists | null;
  climate: ClimatePreference | null;
  budget: BudgetTier | null;
  /** True once the traveler has saved at least 3 place tags. */
  hasPlaceTags: boolean;
};

const NO_HINTS: ProfileHints = {
  interests: null,
  picks: null,
  climate: null,
  budget: null,
  hasPlaceTags: false,
};

export function PlanTripWizard({
  initialDestinationSlug = null,
  initialStart = null,
  initialTripId = null,
  today,
}: PlanTripWizardProps) {
  const router = useRouter();
  const session = useSession();
  const userId = session.user?.id ?? null;

  const selfPath = initialTripId
    ? `/plan?tripId=${encodeURIComponent(initialTripId)}`
    : initialDestinationSlug
      ? `/plan?destination=${encodeURIComponent(initialDestinationSlug)}`
      : initialStart === "suggest"
        ? "/plan?start=suggest"
        : "/plan";

  const [load, setLoad] = useState<LoadState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);
  const [hints, setHints] = useState<ProfileHints>(NO_HINTS);

  const [startingPoint, setStartingPoint] = useState<StartingPoint | null>(null);
  const [destinationId, setDestinationId] = useState<string | null>(null);
  const [tripType, setTripType] = useState<TripType | null>(null);
  const [travelers, setTravelers] = useState<Travelers>(INITIAL_TRAVELERS);
  const [budget, setBudget] = useState<BudgetTier | null>(null);
  const [range, setRange] = useState<DateRange>({ start: null, end: null });
  const [stepIndex, setStepIndex] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [mlRanking, setMlRanking] = useState<{
    key: string;
    loading: boolean;
    response: DestinationRecommendationsResponse | null;
  }>({ key: "", loading: false, response: null });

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
        const [profile, destinations, picks, existingDraft] = await Promise.all([
          fetchUserProfile(token),
          fetchDestinations(controller.signal),
          // Matches still work from the questionnaire alone if the picks cannot be read.
          fetchDestinationPicks(token).catch(() => null),
          initialTripId ? fetchTrip(token, initialTripId) : Promise.resolve(null),
        ]);
        if (cancelled) return;

        // The itinerary follows the traveler profile, so it has to exist first.
        if (!profile.onboarding_completed) {
          router.replace(`/onboarding?next=${encodeURIComponent(selfPath)}`);
          return;
        }

        const comfort = profile.travel_preferences?.comfort_preference;
        const hasPlaceTags = (profile.place_tags?.length ?? 0) >= 3;
        setHints({
          interests: profile.interest_scores,
          picks: picks?.completed
            ? { top: picks.top, liked: picks.liked, least: picks.least }
            : null,
          climate: profile.travel_preferences?.climate_preference ?? null,
          budget: comfort ? TIER_FOR_COMFORT[comfort] : null,
          hasPlaceTags,
        });

        const preset = initialDestinationSlug
          ? destinations.find((d) => d.slug === initialDestinationSlug)
          : undefined;
        const draft = readPlanDraft(userId!);
        if (existingDraft) {
          const perDay =
            Number(existingDraft.budget_per_person_eur) / Math.max(1, existingDraft.trip_days);
          const inferredTier: BudgetTier = !Number.isFinite(perDay)
            ? comfort
              ? TIER_FOR_COMFORT[comfort]
              : "comfortable"
            : perDay < 80
              ? "budget"
              : perDay < 150
                ? "comfortable"
                : perDay < 300
                  ? "premium"
                  : "luxury";
          setTravelers(travelersFromTrip(existingDraft));
          setBudget(inferredTier);
          setRange({ start: existingDraft.start_date, end: existingDraft.end_date });
          if (existingDraft.destination_id) {
            setStartingPoint("known");
            setDestinationId(existingDraft.destination_id);
            setStepIndex(5);
          } else if (hasPlaceTags) {
            setStartingPoint("suggest");
            setStepIndex(1);
          } else {
            setStartingPoint(null);
            setStepIndex(0);
          }
        } else if (preset) {
          // Arriving from a city: that choice is made, so the planner opens on the travelers.
          setStartingPoint("known");
          setDestinationId(preset.id);
          setStepIndex(2);
        } else if (initialStart === "suggest" && hasPlaceTags) {
          setStartingPoint("suggest");
          setStepIndex(1);
        } else if (draft) {
          // Back after a refresh: everything answered so far is still there.
          const blockedSuggest = draft.startingPoint === "suggest" && !hasPlaceTags;
          setStartingPoint(blockedSuggest ? null : draft.startingPoint);
          setDestinationId(draft.destinationId);
          setTripType(draft.tripType);
          setTravelers(draft.travelers);
          setBudget(draft.budget);
          setRange(draft.range);
          setStepIndex(
            blockedSuggest
              ? 0
              : Math.min(draft.stepIndex, stepsFor(draft.startingPoint).length - 1),
          );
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
  }, [
    session.status,
    userId,
    reloadKey,
    router,
    selfPath,
    initialDestinationSlug,
    initialStart,
    initialTripId,
  ]);

  // Keeps the answers for this tab session, so a refresh does not lose them.
  useEffect(() => {
    if (load.status !== "ready" || !userId) return;
    writePlanDraft({
      userId,
      stepIndex,
      startingPoint,
      destinationId,
      tripType,
      travelers,
      budget,
      range,
    });
  }, [
    load.status,
    userId,
    stepIndex,
    startingPoint,
    destinationId,
    tripType,
    travelers,
    budget,
    range,
  ]);

  const steps = stepsFor(startingPoint);
  const step = steps[stepIndex];

  // Moving between steps puts focus on the new step's heading, so it is announced.
  useEffect(() => {
    if (!moveFocusRef.current) return;
    moveFocusRef.current = false;
    headingRef.current?.querySelector<HTMLElement>("h2")?.focus();
  }, [stepIndex, startingPoint]);

  const destinations = useMemo(() => (load.status === "ready" ? load.destinations : []), [load]);
  const destination = destinations.find((d) => d.id === destinationId) ?? null;
  const taste = useMemo(
    () => ({ interests: hints.interests, picks: hints.picks }),
    [hints.interests, hints.picks],
  );
  const matchIds = useMemo(() => profileMatches(destinations, taste), [destinations, taste]);
  const datesChosen = range.start !== null && range.end !== null;
  const candidates = useMemo(
    () =>
      startingPoint === "suggest" && tripType
        ? destinations.filter((d) => d.primary_category === tripType)
        : [],
    [destinations, startingPoint, tripType],
  );
  // Weather is only needed once the dates are known, on steps that surface it.
  const weatherEnabled =
    datesChosen &&
    ((startingPoint === "known" && (step === "dates" || step === "review")) ||
      (startingPoint === "suggest" && (step === "suggestions" || step === "review")));
  const weatherDestinationIds = useMemo(() => {
    if (!weatherEnabled) return [];
    if (startingPoint === "suggest" && step === "suggestions") {
      return candidates.map((d) => d.id);
    }
    return destination ? [destination.id] : [];
  }, [weatherEnabled, startingPoint, step, candidates, destination]);
  const normalizedTravelGroup: TripTravelGroup | null =
    travelers.count === 1 ? "solo" : travelers.group;
  const normalizedChildrenCount = travelers.withChildren ? travelers.children : 0;
  const weather = useTripWeatherPreview({
    enabled: weatherEnabled,
    startDate: range.start,
    endDate: range.end,
    destinationIds: weatherDestinationIds,
    climatePreference: hints.climate,
    travelGroup: normalizedTravelGroup,
    childrenCount: normalizedChildrenCount,
    winterSportsInterest: hints.interests?.winter_sports ?? null,
  });

  const recommendationKey =
    step === "suggestions" && tripType && budget && range.start && range.end
      ? `${tripType}|${budget}|${travelers.count}|${range.start}|${range.end}`
      : "";

  useEffect(() => {
    if (!recommendationKey || !tripType || !budget || !range.start || !range.end) return;
    if (load.status !== "ready") return;

    const startDate = range.start;
    const endDate = range.end;
    const tripDays = inclusiveDayCount(startDate, endDate);
    const totalBudgetEur = budgetForApi(budget, tripDays, travelers.count);
    const controller = new AbortController();
    let cancelled = false;

    async function fetchRanking() {
      setMlRanking({ key: recommendationKey, loading: true, response: null });
      try {
        const token = await getAccessToken();
        if (cancelled || !token) return;
        const response = await fetchDestinationRecommendations(
          token,
          {
            start_date: startDate,
            end_date: endDate,
            budget_eur: totalBudgetEur,
            traveler_count: travelers.count,
            category: tripType,
          },
          controller.signal,
        );
        if (cancelled) return;
        setMlRanking({ key: recommendationKey, loading: false, response });
      } catch {
        if (cancelled) return;
        // Fall back silently to client-side rankSuggestions() when recommendations fail.
        setMlRanking({ key: recommendationKey, loading: false, response: null });
      }
    }

    void fetchRanking();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [recommendationKey, tripType, budget, travelers.count, range.start, range.end, load.status]);

  function goTo(index: number) {
    moveFocusRef.current = true;
    setSubmitError(null);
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

  const cityCounts = Object.fromEntries(
    TRIP_TYPES.map(({ id }) => [id, destinations.filter((d) => d.primary_category === id).length]),
  ) as Record<TripType, number>;

  const activeMlResponse =
    recommendationKey && mlRanking.key === recommendationKey ? mlRanking.response : null;
  const mlSuggestions =
    step === "suggestions" && activeMlResponse
      ? suggestionsFromRecommendations({
          items: activeMlResponse.items,
          destinations: candidates,
          weatherById: weather.previewsById,
        })
      : [];

  const suggestions =
    mlSuggestions.length > 0
      ? mlSuggestions
      : step === "suggestions" && budget && range.start && range.end
        ? rankSuggestions({
            destinations: candidates,
            weatherById: weather.previewsById,
            taste,
            tier: budget,
          })
        : [];
  const selectedWeather = destination ? (weather.previewsById[destination.id] ?? null) : null;
  const hasForecastPreview = suggestions.some(
    (s) => s.weather?.coverage === "forecast" || s.weather?.coverage === "partial_forecast",
  );
  const typical = destination && startingPoint === "known" ? typicalTier(destination) : null;

  const canContinue: Record<StepId, boolean> = {
    start: startingPoint !== null && (startingPoint !== "suggest" || hints.hasPlaceTags),
    destination: destination !== null,
    type: tripType !== null,
    travelers: travelersComplete(travelers),
    budget: budget !== null,
    dates: datesChosen,
    suggestions: destination !== null && destination.primary_category === tripType,
    review: !submitting,
  };

  function buildRequest(): TripPlanRequest | null {
    if (!range.start || !range.end || !budget || !destination || !startingPoint) return null;
    if (!travelersComplete(travelers)) return null;
    const days = inclusiveDayCount(range.start, range.end);
    const tier = budgetTier(budget);
    const { id, slug, city, country } = destination;
    return {
      startingPoint,
      tripType: startingPoint === "suggest" ? tripType : null,
      destination: { id, slug, city, country },
      travelers,
      budget: {
        tier: budget,
        perPersonPerDay: { min: tier.min, max: tier.max },
        totalEur: budgetForApi(budget, days, travelers.count),
      },
      startDate: range.start,
      endDate: range.end,
    };
  }

  async function createItinerary() {
    const request = buildRequest();
    if (!request) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", selfPath));
        return;
      }
      const trip = initialTripId
        ? await assignTripDestination(token, initialTripId, request.destination.id)
        : await createTrip(token, toCreatePayload(request));
      rememberTripPlan(trip.id, request);
      clearPlanDraft();
      router.push(`/trips/${trip.id}`);
    } catch (error) {
      if (error instanceof ProfileApiError && error.status === 401) {
        router.replace(withNext("/login", selfPath));
        return;
      }
      setSubmitError(
        error instanceof Error && error.message
          ? error.message
          : "Your trip could not be created. Try again in a moment.",
      );
      setSubmitting(false);
    }
  }

  function handleContinue() {
    if (!canContinue[step]) return;
    if (step === "review") {
      void createItinerary();
      return;
    }
    goTo(stepIndex + 1);
  }

  function chooseStartingPoint(value: StartingPoint) {
    if (value === "suggest" && !hints.hasPlaceTags) return;
    if (value === startingPoint) return;
    setStartingPoint(value);
    // A city picked on the other path would not belong to the new one.
    setDestinationId(null);
  }

  const headingIds = HEADING_IDS;
  const stepOf = (id: StepId) => steps.indexOf(id);
  const days = range.start && range.end ? inclusiveDayCount(range.start, range.end) : null;
  const fit = destination && budget ? budgetFit(destination, budget) : null;
  const cost = destination ? dailyCost(destination) : null;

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
          <StepList steps={steps} current={stepIndex} onSelect={goTo} />
        </header>

        <div
          ref={headingRef}
          className="rounded-card border-ink/12 bg-ivory shadow-soft border p-5 sm:p-8"
        >
          {step === "start" && (
            <StepFrame
              headingId={headingIds.start}
              heading="Do you already know where you want to go?"
              hint="Either way, the itinerary follows your travel profile."
            >
              <StartingPointChoice
                value={startingPoint}
                onChange={chooseStartingPoint}
                labelledBy={headingIds.start}
                suggestDisabled={!hints.hasPlaceTags}
                placeTagsHref={placeTagsHref(selfPath)}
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
                matchIds={matchIds}
                avoidIds={hints.picks?.least ?? []}
                onSuggestInstead={() => {
                  chooseStartingPoint("suggest");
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
                suggested={hints.budget}
                typical={typical && destination ? { tier: typical, city: destination.city } : null}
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
              {startingPoint === "known" &&
                destination &&
                range.start &&
                range.end &&
                (selectedWeather ? (
                  <WeatherPreviewCard variant="card" preview={selectedWeather} />
                ) : (
                  weather.status === "loading" && (
                    <div
                      role="status"
                      className="rounded-control border-ink/12 bg-ivory text-ink/75 border px-4 py-3 text-sm"
                    >
                      Checking expected weather for {destination.city}…
                    </div>
                  )
                ))}
            </StepFrame>
          )}

          {step === "suggestions" && tripType && (
            <StepFrame
              headingId={headingIds.suggestions}
              heading={`${tripTypeLabel(tripType)} cities that fit you`}
              hint={`Ranked by your travel profile, your budget and the ${hasForecastPreview ? "expected" : "usual"} weather on your dates. Choose one to plan.`}
            >
              <SuggestionsStep
                suggestions={suggestions}
                value={destinationId}
                onChange={setDestinationId}
                labelledBy={headingIds.suggestions}
                matchIds={matchIds}
                days={days}
                travelerCount={travelers.count}
                weatherLoading={weather.status === "loading"}
                rankingLoading={
                  Boolean(recommendationKey) &&
                  mlRanking.key === recommendationKey &&
                  mlRanking.loading
                }
                modelVersion={activeMlResponse?.model_version ?? null}
                isFallbackRanking={activeMlResponse?.is_fallback ?? false}
              />
            </StepFrame>
          )}

          {step === "review" && (
            <StepFrame
              headingId={headingIds.review}
              heading="Check your trip"
              hint="Change anything that is not right, then create your itinerary."
            >
              {submitError && <StatusMessage tone="error">{submitError}</StatusMessage>}
              <dl className="border-ink/10 divide-ink/10 divide-y border-y">
                <ReviewRow
                  term="Starting point"
                  onChange={() => goTo(0)}
                  changeLabel="Change starting point"
                >
                  {startingPoint === "known" ? "I know where I want to go" : "Help me choose"}
                </ReviewRow>
                {startingPoint === "suggest" && tripType && (
                  <ReviewRow
                    term="Trip type"
                    onChange={() => goTo(stepOf("type"))}
                    changeLabel="Change trip type"
                  >
                    {tripTypeLabel(tripType)}
                  </ReviewRow>
                )}
                {destination && (
                  <ReviewRow
                    term="City"
                    onChange={() =>
                      goTo(stepOf(startingPoint === "suggest" ? "suggestions" : "destination"))
                    }
                    changeLabel="Change city"
                  >
                    <span>
                      {destination.city}, {destination.country}
                    </span>
                    <Link
                      href={`/destinations/${destination.slug}`}
                      className="text-lagoon focus-visible:outline-ink mt-1 block text-sm font-semibold underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2"
                    >
                      Explore places in {destination.city}
                    </Link>
                  </ReviewRow>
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
                    {days && (
                      <span className="text-ink/70 block text-sm font-normal">
                        {sentenceCase(formatEstimate(estimateTotal(budget, days, travelers.count)))}{" "}
                        in total for the whole trip
                      </span>
                    )}
                    {destination && cost !== null && fit && (
                      <span
                        className={cn(
                          "mt-1 block text-sm",
                          fit === "within" ? "text-ink/70 font-normal" : "text-ink font-semibold",
                        )}
                      >
                        A typical day in {destination.city} costs about €{Math.round(cost)} for one
                        person,{" "}
                        {fit === "within" ? "which fits your budget." : "above your budget."}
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
                {destination &&
                  range.start &&
                  range.end &&
                  (selectedWeather || weather.status === "loading") && (
                    <div className="flex flex-col gap-1 py-4">
                      <dt className="text-ink/70 text-sm">
                        {selectedWeather
                          ? weatherCoverageMeta(selectedWeather.coverage).title
                          : "Weather"}
                      </dt>
                      <dd className="text-ink text-base font-semibold">
                        {selectedWeather ? (
                          <WeatherPreviewCard variant="review" preview={selectedWeather} />
                        ) : (
                          <p role="status" className="text-ink/75 text-sm font-normal">
                            Checking weather for your dates…
                          </p>
                        )}
                      </dd>
                    </div>
                  )}
              </dl>
            </StepFrame>
          )}

          <div className="border-ink/10 mt-8 flex items-center justify-between gap-4 border-t pt-6">
            <Button
              variant="secondary"
              size="md"
              onClick={() => goTo(Math.max(0, stepIndex - 1))}
              disabled={stepIndex === 0 || submitting}
            >
              Back
            </Button>
            <Button size="lg" onClick={handleContinue} disabled={!canContinue[step]}>
              {step === "review"
                ? submitting
                  ? "Creating your trip…"
                  : "Create itinerary"
                : "Continue"}
            </Button>
          </div>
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
