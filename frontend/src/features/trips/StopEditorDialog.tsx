"use client";

import { useMemo, useState } from "react";

import { Button } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { POI_CATEGORIES } from "@/features/destinations/poi-categories";
import { cn } from "@/lib/cn";
import { formatMediumDate } from "@/lib/dates/calendar";
import type { POICategory, POIItem } from "@/types/poi";

import {
  addMinutesToTime,
  deriveTimeSlot,
  detectDayOverlaps,
  type EditableStop,
  findNextOpenSlot,
  normalizeApiTime,
  parseTimeToMinutes,
  toInputTime,
} from "./editor-utils";

export type StopEditorResult = {
  poi: POIItem | null;
  poiId: string;
  scheduledDate: string;
  startTime: string;
  endTime: string;
  notes: string | null;
};

type StopEditorDialogProps = {
  mode: "add" | "edit";
  tripDays: string[];
  pois: POIItem[];
  existingItems: EditableStop[];
  initialStop?: EditableStop;
  initialDate?: string;
  submitting: boolean;
  serverError: string | null;
  onSubmit: (values: StopEditorResult) => void;
  onCancel: () => void;
};

function categoryLabel(category: string): string {
  return POI_CATEGORIES[category as POICategory]?.label ?? category;
}

/** Modal dialog for adding a stop, swapping a place, or editing visit times and notes. */
export function StopEditorDialog({
  mode,
  tripDays,
  pois,
  existingItems,
  initialStop,
  initialDate,
  submitting,
  serverError,
  onSubmit,
  onCancel,
}: StopEditorDialogProps) {
  const defaultDate = initialStop?.scheduled_date ?? initialDate ?? tripDays[0] ?? "";
  const defaultSlot = useMemo(() => {
    if (initialStop) {
      return {
        start_time: toInputTime(initialStop.start_time),
        end_time: toInputTime(initialStop.end_time),
      };
    }
    const dayItems = existingItems.filter((item) => item.scheduled_date === defaultDate);
    return findNextOpenSlot(dayItems, 60) ?? { start_time: "18:00", end_time: "19:00" };
  }, [initialStop, existingItems, defaultDate]);

  const [selectedPoiId, setSelectedPoiId] = useState<string>(initialStop?.poi_id ?? "");
  const [scheduledDate, setScheduledDate] = useState<string>(defaultDate);
  const [startTime, setStartTime] = useState<string>(defaultSlot.start_time);
  const [endTime, setEndTime] = useState<string>(defaultSlot.end_time);
  const [notes, setNotes] = useState<string>(initialStop?.notes ?? "");
  const [showPlacePicker, setShowPlacePicker] = useState<boolean>(mode === "add");
  const [placeSearch, setPlaceSearch] = useState<string>("");

  const selectedPoi = useMemo(
    () => pois.find((poi) => poi.id === selectedPoiId) ?? null,
    [pois, selectedPoiId],
  );

  const filteredPois = useMemo(() => {
    const query = placeSearch.trim().toLowerCase();
    if (!query) return pois;
    return pois.filter((poi) => {
      const label = categoryLabel(poi.category);
      return `${poi.name} ${label}`.toLowerCase().includes(query);
    });
  }, [pois, placeSearch]);

  const timeInvalid =
    !startTime || !endTime || parseTimeToMinutes(endTime) <= parseTimeToMinutes(startTime);

  const hasOverlap = useMemo(() => {
    if (timeInvalid || !scheduledDate) return false;
    const candidateId = initialStop?.id ?? "__candidate__";
    const others = existingItems.filter((item) => item.id !== initialStop?.id);
    const candidate: EditableStop = {
      id: candidateId,
      poi_id: selectedPoiId || "pending",
      name: selectedPoi?.name ?? initialStop?.name ?? "New stop",
      category: selectedPoi?.category ?? initialStop?.category ?? "other",
      latitude: selectedPoi?.latitude ?? initialStop?.latitude ?? 0,
      longitude: selectedPoi?.longitude ?? initialStop?.longitude ?? 0,
      scheduled_date: scheduledDate,
      time_slot: deriveTimeSlot(startTime),
      start_time: normalizeApiTime(startTime),
      end_time: normalizeApiTime(endTime),
      duration_minutes: Math.max(1, parseTimeToMinutes(endTime) - parseTimeToMinutes(startTime)),
      position: 1,
      opening_hours: selectedPoi?.opening_hours ?? initialStop?.opening_hours ?? null,
      opening_hours_status: initialStop?.opening_hours_status ?? "unknown",
      opening_hours_warning: initialStop?.opening_hours_warning ?? null,
      admission_cost_eur:
        selectedPoi?.admission_cost_eur ?? initialStop?.admission_cost_eur ?? null,
      website: selectedPoi?.website ?? initialStop?.website ?? null,
      notes: null,
    };
    return detectDayOverlaps([...others, candidate]).has(candidateId);
  }, [
    timeInvalid,
    scheduledDate,
    initialStop,
    existingItems,
    selectedPoiId,
    selectedPoi,
    startTime,
    endTime,
  ]);

  const displayPlaceName = selectedPoi?.name ?? initialStop?.name ?? "No place selected";
  const displayCategory = selectedPoi
    ? categoryLabel(selectedPoi.category)
    : initialStop
      ? categoryLabel(initialStop.category)
      : null;

  function handleSelectPoi(poi: POIItem) {
    setSelectedPoiId(poi.id);
    setEndTime(addMinutesToTime(startTime, poi.visit_duration_minutes));
    setShowPlacePicker(false);
  }

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedPoiId || timeInvalid || submitting) return;
    const trimmedNotes = notes.trim();
    onSubmit({
      poi: selectedPoi,
      poiId: selectedPoiId,
      scheduledDate,
      startTime: normalizeApiTime(startTime),
      endTime: normalizeApiTime(endTime),
      notes: trimmedNotes ? trimmedNotes : null,
    });
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="stop-editor-heading"
      className="bg-ink/45 fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <div className="rounded-card border-ink/15 bg-ivory shadow-soft max-h-[90vh] w-full max-w-lg overflow-y-auto border p-6">
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h2 id="stop-editor-heading" className="text-ink text-xl font-semibold">
              {mode === "add" ? "Add a stop" : "Edit stop"}
            </h2>
            <p className="text-ink/70 text-sm">
              Choose a place, day, and visit window inside your trip dates.
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close dialog"
            className="rounded-control text-ink/70 hover:bg-sky/25 focus-visible:outline-ink px-2 py-1 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            Close
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {serverError && <StatusMessage tone="error">{serverError}</StatusMessage>}

          <div className="rounded-control border-ink/15 bg-sky/10 flex flex-col gap-2 border p-3.5">
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="text-ink/65 text-xs font-semibold tracking-wide uppercase">Place</p>
                <p className="text-ink text-sm font-semibold">{displayPlaceName}</p>
                {displayCategory && (
                  <p className="text-ink/70 text-xs">
                    {displayCategory}
                    {selectedPoi ? ` · ~${selectedPoi.visit_duration_minutes} min` : ""}
                    {selectedPoi?.opening_hours ? ` · Hours: ${selectedPoi.opening_hours}` : ""}
                  </p>
                )}
              </div>
              <Button
                variant="secondary"
                size="md"
                onClick={() => setShowPlacePicker((prev) => !prev)}
              >
                {showPlacePicker ? "Hide list" : selectedPoiId ? "Change place" : "Choose place"}
              </Button>
            </div>

            {showPlacePicker && (
              <div className="border-ink/10 mt-2 flex flex-col gap-2 border-t pt-3">
                <input
                  type="search"
                  value={placeSearch}
                  onChange={(event) => setPlaceSearch(event.target.value)}
                  aria-label="Search city places"
                  placeholder="Search places by name or category…"
                  className="rounded-control border-ink/20 bg-ivory text-ink placeholder:text-ink/50 focus-visible:outline-ink border px-3 py-1.5 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
                />
                {filteredPois.length === 0 ? (
                  <p className="text-ink/70 text-xs">No matching places found.</p>
                ) : (
                  <ul className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
                    {filteredPois.map((poi) => {
                      const active = poi.id === selectedPoiId;
                      return (
                        <li key={poi.id}>
                          <button
                            type="button"
                            onClick={() => handleSelectPoi(poi)}
                            className={cn(
                              "rounded-control focus-visible:outline-ink flex w-full items-center justify-between gap-2 border px-3 py-2 text-left text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2",
                              active
                                ? "border-lagoon bg-lagoon text-ivory"
                                : "border-ink/12 bg-ivory text-ink hover:bg-sky/20",
                            )}
                          >
                            <span className="truncate font-medium">{poi.name}</span>
                            <span
                              className={cn(
                                "shrink-0 text-xs",
                                active ? "text-ivory/85" : "text-ink/65",
                              )}
                            >
                              {categoryLabel(poi.category)} · {poi.visit_duration_minutes}m
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            )}
          </div>

          <label className="flex flex-col gap-1 text-sm">
            <span className="text-ink font-semibold">Day</span>
            <select
              aria-label="Day"
              value={scheduledDate}
              onChange={(event) => setScheduledDate(event.target.value)}
              className="rounded-control border-ink/20 bg-ivory text-ink focus-visible:outline-ink border px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
            >
              {tripDays.map((day, idx) => (
                <option key={day} value={day}>
                  Day {idx + 1} – {formatMediumDate(day)}
                </option>
              ))}
            </select>
          </label>

          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-ink font-semibold">Start time</span>
              <input
                type="time"
                aria-label="Start time"
                value={startTime}
                onChange={(event) => setStartTime(event.target.value)}
                className="rounded-control border-ink/20 bg-ivory text-ink focus-visible:outline-ink border px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-ink font-semibold">End time</span>
              <input
                type="time"
                aria-label="End time"
                value={endTime}
                onChange={(event) => setEndTime(event.target.value)}
                className="rounded-control border-ink/20 bg-ivory text-ink focus-visible:outline-ink border px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
              />
            </label>
          </div>

          {timeInvalid && (
            <StatusMessage tone="error">End time must be after start time.</StatusMessage>
          )}
          {hasOverlap && (
            <StatusMessage tone="warning" label="Time overlap">
              This time window overlaps another stop on {formatMediumDate(scheduledDate)}.
            </StatusMessage>
          )}

          <label className="flex flex-col gap-1 text-sm">
            <span className="text-ink font-semibold">Notes (optional)</span>
            <textarea
              aria-label="Notes"
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              maxLength={500}
              rows={3}
              placeholder="Booking reference, ticket tip, or meeting spot…"
              className="rounded-control border-ink/20 bg-ivory text-ink placeholder:text-ink/50 focus-visible:outline-ink border px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
            />
          </label>

          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={onCancel} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" disabled={!selectedPoiId || timeInvalid || submitting}>
              {submitting ? "Saving…" : mode === "add" ? "Add to itinerary" : "Save stop"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
