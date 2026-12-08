"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Container } from "@/components/layout/Container";
import { MapView } from "@/components/map/MapView";
import type { MapMarker } from "@/components/map/types";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { POI_CATEGORIES } from "@/features/destinations/poi-categories";
import { TripDayStrip } from "@/features/plan/TripDayStrip";
import {
  budgetTier,
  describeTravelers,
  formatTierRange,
  travelersFromTrip,
} from "@/features/plan/trip-plan";
import { withNext } from "@/lib/auth/redirect";
import { cn } from "@/lib/cn";
import {
  eachDay,
  formatDateRange,
  formatMediumDate,
  formatTripLength,
  inclusiveDayCount,
} from "@/lib/dates/calendar";
import { fetchDestinationPois } from "@/lib/destinations/api";
import { readTripPlan } from "@/lib/itineraries/trip-plan-storage";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";
import {
  fetchTripItinerary,
  generateTripItinerary,
  patchItineraryItem,
  saveTripItinerary,
} from "@/lib/trips/api";
import type { POICategory, POIItem } from "@/types/poi";
import type {
  InfeasibleSelection,
  ItineraryItem,
  SavedTripDetail,
  TimeSlot,
  TripCostEstimate,
  TripShortlistItemInput,
} from "@/types/trip";

import {
  deriveTimeSlot,
  detectDayOverlaps,
  type EditableStop,
  formatApiError,
  generatedToEditableItems,
  repositionItemsByDay,
  toSavePayload,
  unscheduledUserPicks,
} from "./editor-utils";
import { StopEditorDialog, type StopEditorResult } from "./StopEditorDialog";
import { TripPlacesPicker } from "./TripPlacesPicker";

type LoadState =
  | { status: "loading" }
  | { status: "not-found" }
  | { status: "error" }
  | { status: "ready"; trip: SavedTripDetail };

type EditorState = { mode: "add"; date: string } | { mode: "edit"; stop: EditableStop } | null;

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

function shortlistInputsFromTrip(trip: SavedTripDetail): TripShortlistItemInput[] {
  return (trip.shortlist ?? []).map((item) => ({
    poi_id: item.poi_id,
    selected_by_user: item.selected_by_user,
    pinned: item.pinned,
  }));
}

/** One trip: shortlist builder, itinerary generator, interactive day/map editor, and cost summary. */
export function TripView({ tripId }: { tripId: string }) {
  const router = useRouter();
  const session = useSession();
  const userId = session.user?.id ?? null;
  const selfPath = `/trips/${encodeURIComponent(tripId)}`;

  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);

  const [poiCatalogState, setPoiCatalogState] = useState<{
    slug: string;
    items: POIItem[];
    error: string | null;
  } | null>(null);
  const [exploreSelectedPoiId, setExploreSelectedPoiId] = useState<string | null>(null);

  const [workingItems, setWorkingItems] = useState<EditableStop[]>([]);
  const [shortlist, setShortlist] = useState<TripShortlistItemInput[]>([]);
  const [previewCostEstimate, setPreviewCostEstimate] = useState<TripCostEstimate | null>(null);
  const [infeasibleSelections, setInfeasibleSelections] = useState<InfeasibleSelection[]>([]);
  const [generationWarnings, setGenerationWarnings] = useState<string[]>([]);
  const [onlySelectedPlaces, setOnlySelectedPlaces] = useState(false);

  const [isDirty, setIsDirty] = useState(false);
  const [shortlistDirty, setShortlistDirty] = useState(false);
  const [showPlacesPicker, setShowPlacesPicker] = useState(false);
  const [confirmRegenerate, setConfirmRegenerate] = useState(false);

  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const [editorState, setEditorState] = useState<EditorState>(null);
  const [editorSubmitting, setEditorSubmitting] = useState(false);
  const [editorError, setEditorError] = useState<string | null>(null);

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
        if (cancelled) return;
        setState({ status: "ready", trip });
        setWorkingItems(trip.itinerary_items);
        setShortlist(shortlistInputsFromTrip(trip));
        setPreviewCostEstimate(null);
        setInfeasibleSelections([]);
        setGenerationWarnings([]);
        setIsDirty(false);
        setShortlistDirty(false);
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
  const destinationSlug = trip?.destination?.slug ?? null;

  useEffect(() => {
    if (!destinationSlug) return;
    const controller = new AbortController();

    fetchDestinationPois(destinationSlug, { limit: 200 }, controller.signal)
      .then((catalog) => {
        setPoiCatalogState({ slug: destinationSlug, items: catalog.items, error: null });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setPoiCatalogState({
          slug: destinationSlug,
          items: [],
          error:
            error instanceof Error && error.message ? error.message : "Could not load city places.",
        });
      });

    return () => controller.abort();
  }, [destinationSlug]);

  const poisLoading =
    Boolean(destinationSlug) &&
    (poiCatalogState === null || poiCatalogState.slug !== destinationSlug);
  const poisError =
    destinationSlug && poiCatalogState?.slug === destinationSlug ? poiCatalogState.error : null;
  const pois = useMemo(
    () =>
      destinationSlug && poiCatalogState?.slug === destinationSlug ? poiCatalogState.items : [],
    [destinationSlug, poiCatalogState],
  );

  const plan = useMemo(() => (trip ? readTripPlan(trip.id) : null), [trip]);
  const overlappingIds = useMemo(() => detectDayOverlaps(workingItems), [workingItems]);

  const itemsByDay = useMemo(() => {
    const map = new Map<string, EditableStop[]>();
    for (const item of workingItems) {
      map.set(item.scheduled_date, [...(map.get(item.scheduled_date) ?? []), item]);
    }
    for (const items of map.values()) {
      items.sort((a, b) => a.start_time.localeCompare(b.start_time) || a.position - b.position);
    }
    return map;
  }, [workingItems]);

  const selectedPlaceCount = useMemo(
    () => shortlist.filter((entry) => entry.selected_by_user).length,
    [shortlist],
  );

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
  const hasItinerary = workingItems.length > 0;
  const day = selectedDay && days.includes(selectedDay) ? selectedDay : days[0];
  const dayItems = itemsByDay.get(day) ?? [];
  const activeItemId = dayItems.some((item) => item.id === selectedItemId) ? selectedItemId : null;
  const orderByItemId = new Map(dayItems.map((item, index) => [item.id, index + 1]));
  const usedSlots = new Set(dayItems.map((item) => item.time_slot)).size;
  const city = trip.destination?.city ?? "Your trip";
  const travelersText = describeTravelers(travelersFromTrip(trip));
  const activeCostEstimate = previewCostEstimate ?? trip.cost_estimate;

  function handleShortlistChange(next: TripShortlistItemInput[]) {
    setShortlist(next);
    if (trip && trip.status === "saved") {
      setShortlistDirty(true);
      setIsDirty(true);
    }
  }

  async function handleGenerate() {
    if (!trip || generating) return;
    setActionError(null);
    setActionSuccess(null);
    setGenerating(true);

    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", selfPath));
        return;
      }
      const generated = await generateTripItinerary(token, trip.id, {
        include_recommended_fillers: !onlySelectedPlaces,
        ...(trip.status === "saved" || shortlistDirty ? { shortlist_override: shortlist } : {}),
      });
      const nextItems = generatedToEditableItems(generated);
      setWorkingItems(nextItems);
      setPreviewCostEstimate(generated.cost_estimate);
      setInfeasibleSelections(unscheduledUserPicks(generated.infeasible_selections));
      setGenerationWarnings(generated.warnings);
      setIsDirty(true);
      setConfirmRegenerate(false);
      setSelectedDay(generated.days[0]?.scheduled_date ?? days[0] ?? null);
      setSelectedItemId(null);
      setShowPlacesPicker(false);
    } catch (error) {
      setActionError(formatApiError(error, "Could not generate an itinerary. Please try again."));
    } finally {
      setGenerating(false);
    }
  }

  async function handleSaveItinerary() {
    if (!trip || saving || workingItems.length === 0 || overlappingIds.size > 0) return;
    setActionError(null);
    setActionSuccess(null);
    setSaving(true);

    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", selfPath));
        return;
      }
      const saved = await saveTripItinerary(
        token,
        trip.id,
        toSavePayload(
          workingItems,
          shortlistDirty || trip.status === "draft" || shortlist.length > 0 ? shortlist : undefined,
        ),
      );
      setState({ status: "ready", trip: saved });
      setWorkingItems(saved.itinerary_items);
      setShortlist(shortlistInputsFromTrip(saved));
      setPreviewCostEstimate(null);
      setInfeasibleSelections([]);
      setGenerationWarnings([]);
      setIsDirty(false);
      setShortlistDirty(false);
      setActionSuccess("Your itinerary has been saved.");
    } catch (error) {
      setActionError(formatApiError(error, "Could not save your itinerary. Please try again."));
    } finally {
      setSaving(false);
    }
  }

  function handleRemoveStop(stopId: string) {
    if (workingItems.length <= 1) return;
    setActionError(null);
    setActionSuccess(null);
    const remaining = workingItems.filter((item) => item.id !== stopId);
    setWorkingItems(repositionItemsByDay(remaining));
    setPreviewCostEstimate(null);
    setIsDirty(true);
    if (selectedItemId === stopId) setSelectedItemId(null);
  }

  async function handleEditorSubmit(values: StopEditorResult) {
    if (!trip || !editorState) return;
    setEditorError(null);
    setActionError(null);

    if (
      editorState.mode === "edit" &&
      trip.status === "saved" &&
      !isDirty &&
      !editorState.stop.isUnsaved
    ) {
      setEditorSubmitting(true);
      try {
        const token = await getAccessToken();
        if (!token) {
          router.replace(withNext("/login", selfPath));
          return;
        }
        const updated = await patchItineraryItem(token, trip.id, editorState.stop.id, {
          poi_id: values.poiId,
          scheduled_date: values.scheduledDate,
          start_time: values.startTime,
          end_time: values.endTime,
          time_slot: deriveTimeSlot(values.startTime),
          notes: values.notes,
        });
        setState({ status: "ready", trip: updated });
        setWorkingItems(updated.itinerary_items);
        setPreviewCostEstimate(null);
        setSelectedDay(values.scheduledDate);
        setEditorState(null);
        setActionSuccess("Stop updated.");
      } catch (error) {
        setEditorError(formatApiError(error, "Could not update this stop. Please try again."));
      } finally {
        setEditorSubmitting(false);
      }
      return;
    }

    if (editorState.mode === "edit") {
      const target = editorState.stop;
      const poiChanged = values.poiId !== target.poi_id;
      const dateChanged = values.scheduledDate !== target.scheduled_date;
      const updatedList = workingItems.map((item) => {
        if (item.id !== target.id) return item;
        const poi = values.poi;
        return {
          ...item,
          poi_id: values.poiId,
          name: poi?.name ?? item.name,
          category: poi?.category ?? item.category,
          latitude: poi?.latitude ?? item.latitude,
          longitude: poi?.longitude ?? item.longitude,
          scheduled_date: values.scheduledDate,
          start_time: values.startTime,
          end_time: values.endTime,
          time_slot: deriveTimeSlot(values.startTime),
          opening_hours: poi ? poi.opening_hours : item.opening_hours,
          opening_hours_status:
            poiChanged || dateChanged
              ? poi?.opening_hours
                ? ("unverified" as const)
                : ("unknown" as const)
              : item.opening_hours_status,
          opening_hours_warning: poiChanged || dateChanged ? null : item.opening_hours_warning,
          admission_cost_eur: poi ? poi.admission_cost_eur : item.admission_cost_eur,
          admission_fee_status: poi ? poi.admission_fee_status : item.admission_fee_status,
          indoor_outdoor: poi ? poi.indoor_outdoor : item.indoor_outdoor,
          website: poi ? poi.website : item.website,
          notes: values.notes,
        };
      });
      setWorkingItems(repositionItemsByDay(updatedList));
    } else {
      const poi = values.poi;
      if (!poi) return;
      const newStop: EditableStop = {
        id: `added-${Date.now()}-${poi.id}`,
        poi_id: poi.id,
        name: poi.name,
        category: poi.category,
        latitude: poi.latitude,
        longitude: poi.longitude,
        scheduled_date: values.scheduledDate,
        time_slot: deriveTimeSlot(values.startTime),
        start_time: values.startTime,
        end_time: values.endTime,
        duration_minutes: 60,
        position: 1,
        opening_hours: poi.opening_hours,
        opening_hours_status: poi.opening_hours ? "unverified" : "unknown",
        opening_hours_warning: null,
        admission_cost_eur: poi.admission_cost_eur,
        admission_fee_status: poi.admission_fee_status,
        indoor_outdoor: poi.indoor_outdoor,
        website: poi.website,
        notes: values.notes,
        isUnsaved: true,
      };
      setWorkingItems(repositionItemsByDay([...workingItems, newStop]));
    }

    setPreviewCostEstimate(null);
    setIsDirty(true);
    setActionSuccess(null);
    setSelectedDay(values.scheduledDate);
    setEditorState(null);
  }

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

        {actionError && <StatusMessage tone="error">{actionError}</StatusMessage>}
        {actionSuccess && <StatusMessage tone="success">{actionSuccess}</StatusMessage>}

        {!hasItinerary ? (
          <div className="flex flex-col gap-6">
            <section
              aria-labelledby="trip-empty-heading"
              className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col gap-6 border p-6 sm:p-8"
            >
              <div className="flex flex-col gap-2">
                <h2 id="trip-empty-heading" className="text-ink text-xl font-semibold">
                  Your days are not planned yet
                </h2>
                <p className="text-ink/80 max-w-[var(--container-prose)]">
                  Pick any must-visit spots below or generate a day-by-day plan right away. Voyage
                  prioritizes pinned places, includes your selected places, and fills open windows
                  with top spots in {city}.
                </p>
              </div>
              <TripDayStrip start={trip.start_date} end={trip.end_date} />
              {selectedPlaceCount > 0 && (
                <label className="text-ink flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    checked={onlySelectedPlaces}
                    onChange={(event) => setOnlySelectedPlaces(event.target.checked)}
                    className="accent-lagoon size-4"
                  />
                  Use only my selected places ({selectedPlaceCount})
                </label>
              )}
              <div className="flex flex-wrap items-center gap-3">
                {trip.destination && (
                  <Button size="lg" onClick={handleGenerate} disabled={generating}>
                    {generating ? "Generating itinerary…" : "Generate itinerary"}
                  </Button>
                )}
                {trip.destination && (
                  <ButtonLink
                    href={`/destinations/${trip.destination.slug}`}
                    variant="secondary"
                    size="lg"
                  >
                    Explore places in {city}
                  </ButtonLink>
                )}
                <ButtonLink href="/profile" variant="secondary" size="lg">
                  See all your trips
                </ButtonLink>
              </div>
            </section>

            {trip.destination && (
              <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
                <div>
                  {poisLoading ? (
                    <p role="status" className="text-ink/75 py-4 text-sm">
                      Loading places in {city}…
                    </p>
                  ) : poisError ? (
                    <StatusMessage tone="warning">{poisError}</StatusMessage>
                  ) : (
                    <TripPlacesPicker
                      tripId={trip.id}
                      tripStatus={trip.status}
                      destinationSlug={trip.destination.slug}
                      cityName={city}
                      pois={pois}
                      shortlist={shortlist}
                      onShortlistChange={handleShortlistChange}
                      onHighlightPoi={setExploreSelectedPoiId}
                    />
                  )}
                </div>
                {pois.length > 0 && (
                  <MapView
                    label={`Map of places in ${city}`}
                    mode="explore"
                    selectedId={exploreSelectedPoiId}
                    onSelect={setExploreSelectedPoiId}
                    markers={pois.map((poi): MapMarker => ({
                      id: poi.id,
                      latitude: poi.latitude,
                      longitude: poi.longitude,
                      title: poi.name,
                      category: poi.category in POI_CATEGORIES ? poi.category : "other",
                    }))}
                    categories={POI_CATEGORIES}
                    className="rounded-card h-80 overflow-hidden lg:sticky lg:top-24 lg:h-[28rem]"
                  />
                )}
              </div>
            )}
          </div>
        ) : (
          <section aria-labelledby="trip-days-heading" className="flex flex-col gap-5">
            {(isDirty || trip.status === "draft") && (
              <StatusMessage tone="info" label="Draft changes">
                Review or tweak your stops, then save your itinerary to lock it in.
              </StatusMessage>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 id="trip-days-heading" className="text-ink text-xl font-semibold">
                Day by day
              </h2>
              <div className="flex flex-wrap items-center gap-2">
                {(isDirty || trip.status === "draft") && (
                  <Button
                    onClick={handleSaveItinerary}
                    disabled={saving || workingItems.length === 0 || overlappingIds.size > 0}
                  >
                    {saving ? "Saving…" : "Save itinerary"}
                  </Button>
                )}
                {trip.destination && (
                  <>
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setEditorError(null);
                        setEditorState({ mode: "add", date: day });
                      }}
                    >
                      + Add stop
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => setShowPlacesPicker((prev) => !prev)}
                      aria-expanded={showPlacesPicker}
                    >
                      {showPlacesPicker ? "Hide places" : "Edit places & pins"}
                    </Button>
                    {trip.status === "saved" && !isDirty ? (
                      <Button
                        variant="secondary"
                        onClick={() => setConfirmRegenerate((prev) => !prev)}
                        disabled={generating}
                      >
                        Regenerate
                      </Button>
                    ) : (
                      <Button variant="secondary" onClick={handleGenerate} disabled={generating}>
                        {generating ? "Regenerating…" : "Regenerate"}
                      </Button>
                    )}
                  </>
                )}
              </div>
            </div>

            {confirmRegenerate && (
              <div className="rounded-control border-apricot bg-apricot/30 flex flex-wrap items-center justify-between gap-3 border p-4">
                <p className="text-ink text-sm font-medium">
                  Regenerating will replace your current stops with a fresh schedule preview until
                  you save.
                </p>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="md"
                    onClick={() => setConfirmRegenerate(false)}
                    disabled={generating}
                  >
                    Keep current stops
                  </Button>
                  <Button size="md" onClick={handleGenerate} disabled={generating}>
                    {generating ? "Generating…" : "Confirm regenerate"}
                  </Button>
                </div>
              </div>
            )}

            {showPlacesPicker && trip.destination && !poisLoading && !poisError && (
              <TripPlacesPicker
                tripId={trip.id}
                tripStatus={trip.status}
                destinationSlug={trip.destination.slug}
                cityName={city}
                pois={pois}
                shortlist={shortlist}
                onShortlistChange={handleShortlistChange}
              />
            )}

            {infeasibleSelections.length > 0 && (
              <StatusMessage tone="warning" label="Could not schedule">
                {infeasibleSelections.length === 1 ? (
                  infeasibleSelections[0].explanation
                ) : (
                  <ul className="mt-1 list-disc space-y-1 pl-5">
                    {infeasibleSelections.map((item) => (
                      <li key={item.poi_id}>{item.explanation}</li>
                    ))}
                  </ul>
                )}
              </StatusMessage>
            )}

            {generationWarnings.length > 0 && infeasibleSelections.length === 0 && (
              <StatusMessage tone="info">{generationWarnings.join(" ")}</StatusMessage>
            )}

            {overlappingIds.size > 0 && (
              <StatusMessage tone="error" label="Schedule conflict">
                Some stops overlap on the same day. Adjust their times before saving.
              </StatusMessage>
            )}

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
                  <div className="flex flex-col items-start gap-3">
                    <p className="text-ink/80">
                      Nothing is planned on {formatMediumDate(day)}. A free day to wander.
                    </p>
                    {trip.destination && (
                      <Button
                        variant="secondary"
                        size="md"
                        onClick={() => {
                          setEditorError(null);
                          setEditorState({ mode: "add", date: day });
                        }}
                      >
                        + Add stop to {formatMediumDate(day)}
                      </Button>
                    )}
                  </div>
                ) : (
                  <div className="flex flex-col gap-6">
                    {SLOTS.map(({ id, label }) => {
                      const items = dayItems.filter((item) => item.time_slot === id);
                      if (items.length === 0) return null;
                      return (
                        <div key={id} className="flex flex-col gap-3">
                          <h3 className="text-lagoon text-sm font-semibold">{label}</h3>
                          <ol className="flex flex-col gap-3">
                            {items.map((item) => {
                              const order = orderByItemId.get(item.id) ?? item.position;
                              return (
                                <Stop
                                  key={item.id}
                                  item={item}
                                  order={order}
                                  selected={item.id === activeItemId}
                                  hasOverlap={overlappingIds.has(item.id)}
                                  canRemove={workingItems.length > 1}
                                  onSelect={(idToSelect) =>
                                    setSelectedItemId((prev) =>
                                      prev === idToSelect ? null : idToSelect,
                                    )
                                  }
                                  onEdit={() => {
                                    setEditorError(null);
                                    setEditorState({ mode: "edit", stop: item });
                                  }}
                                  onRemove={() => handleRemoveStop(item.id)}
                                />
                              );
                            })}
                          </ol>
                        </div>
                      );
                    })}
                    {usedSlots < SLOTS.length && (
                      <p className="text-ink/70 text-sm">Free time left in the rest of the day.</p>
                    )}
                    {trip.destination && (
                      <div>
                        <Button
                          variant="secondary"
                          size="md"
                          onClick={() => {
                            setEditorError(null);
                            setEditorState({ mode: "add", date: day });
                          }}
                        >
                          + Add stop to {formatMediumDate(day)}
                        </Button>
                      </div>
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

        {activeCostEstimate && (
          <CostSummary
            estimate={activeCostEstimate}
            tripDays={trip.trip_days}
            travelerCount={trip.traveler_count}
          />
        )}
      </div>

      {editorState && (
        <StopEditorDialog
          mode={editorState.mode}
          tripDays={days}
          pois={pois}
          existingItems={workingItems}
          initialStop={editorState.mode === "edit" ? editorState.stop : undefined}
          initialDate={editorState.mode === "add" ? editorState.date : undefined}
          submitting={editorSubmitting}
          serverError={editorError}
          onSubmit={handleEditorSubmit}
          onCancel={() => {
            if (!editorSubmitting) {
              setEditorError(null);
              setEditorState(null);
            }
          }}
        />
      )}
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
  hasOverlap,
  canRemove,
  onSelect,
  onEdit,
  onRemove,
}: {
  item: EditableStop;
  order: number;
  selected: boolean;
  hasOverlap: boolean;
  canRemove: boolean;
  onSelect: (id: string) => void;
  onEdit: () => void;
  onRemove: () => void;
}) {
  const hoursWarning = openingHoursAlert(item);

  return (
    <li
      className={cn(
        "rounded-control flex flex-col gap-2 border p-3 transition-colors duration-150 motion-reduce:transition-none",
        hasOverlap
          ? "border-blush bg-blush/20"
          : selected
            ? "border-lagoon bg-sky/20 ring-lagoon ring-1"
            : "border-ink/10 hover:border-lagoon/50 hover:bg-sky/10",
      )}
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <button
          type="button"
          aria-pressed={selected}
          onClick={() => onSelect(item.id)}
          className="rounded-control focus-visible:outline-ink flex flex-1 flex-col gap-2 p-1 text-left focus-visible:outline-2 focus-visible:outline-offset-2 sm:flex-row sm:gap-4"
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
            {item.opening_hours && (
              <p className="text-ink/70 text-xs">Hours: {item.opening_hours}</p>
            )}
            {hoursWarning && (
              <StatusMessage tone="warning" label="Opening hours" className="mt-1 text-sm">
                {hoursWarning}
              </StatusMessage>
            )}
            {item.notes && <p className="text-ink/80 text-sm">{item.notes}</p>}
          </div>
        </button>
        <div className="flex shrink-0 items-center gap-1.5 self-end sm:self-start">
          <button
            type="button"
            aria-label={`Edit stop ${order}`}
            onClick={onEdit}
            className="rounded-control border-ink/15 bg-ivory text-ink hover:bg-sky/20 focus-visible:outline-ink border px-2.5 py-1 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            Edit
          </button>
          <button
            type="button"
            aria-label={`Remove stop ${order}`}
            onClick={onRemove}
            disabled={!canRemove}
            title={canRemove ? undefined : "Keep at least one stop in your itinerary."}
            className="rounded-control border-ink/15 bg-ivory text-ink hover:bg-blush/35 focus-visible:outline-ink border px-2.5 py-1 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-45"
          >
            Remove
          </button>
        </div>
      </div>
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
