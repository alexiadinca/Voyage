import { ProfileApiError } from "@/lib/profile/api";
import type {
  InfeasibleSelection,
  ItineraryItem,
  ItineraryItemInput,
  TimeSlot,
  TripItineraryGenerateResponse,
  TripSavePayload,
  TripShortlistItemInput,
} from "@/types/trip";

export type EditableStop = ItineraryItem & { isUnsaved?: boolean };

/**
 * Places the traveler pinned or selected that did not make it into the itinerary.
 * Suggestions the generator considered but did not need are left out, and so are repeat
 * visits of a place that is already scheduled.
 */
export function unscheduledUserPicks(selections: InfeasibleSelection[]): InfeasibleSelection[] {
  return selections.filter(
    (item) =>
      (item.pinned || item.selected_by_user) && item.reason_code !== "duplicate_unrequested_repeat",
  );
}

const DAY_START_MINUTES = 9 * 60; // 09:00
const DAY_END_MINUTES = 22 * 60; // 22:00
const TRANSITION_MINUTES = 15;

export function parseTimeToMinutes(value: string): number {
  const [hourStr = "0", minStr = "0"] = value.split(":");
  const hours = Number.parseInt(hourStr, 10);
  const mins = Number.parseInt(minStr, 10);
  if (!Number.isFinite(hours) || !Number.isFinite(mins)) return 0;
  return hours * 60 + mins;
}

export function formatMinutesToHHMM(totalMinutes: number): string {
  const clamped = Math.max(0, Math.min(23 * 60 + 59, Math.round(totalMinutes)));
  const hours = Math.floor(clamped / 60);
  const mins = clamped % 60;
  return `${String(hours).padStart(2, "0")}:${String(mins).padStart(2, "0")}`;
}

export function toInputTime(value: string): string {
  return value.slice(0, 5);
}

export function normalizeApiTime(value: string): string {
  const hhmm = value.trim().slice(0, 5);
  return hhmm.length === 5 ? `${hhmm}:00` : value;
}

export function deriveTimeSlot(startTime: string): TimeSlot {
  const minutes = parseTimeToMinutes(startTime);
  if (minutes < 12 * 60) return "morning";
  if (minutes < 18 * 60) return "afternoon";
  return "evening";
}

export function computeDurationMinutes(startTime: string, endTime: string): number {
  return Math.max(1, parseTimeToMinutes(endTime) - parseTimeToMinutes(startTime));
}

export function addMinutesToTime(startTime: string, durationMinutes: number): string {
  const start = parseTimeToMinutes(startTime);
  return formatMinutesToHHMM(Math.min(23 * 60 + 59, start + Math.max(1, durationMinutes)));
}

export function generatedToEditableItems(response: TripItineraryGenerateResponse): EditableStop[] {
  const stops: EditableStop[] = [];
  for (const day of response.days) {
    for (const item of day.items) {
      stops.push({
        id: `draft-${day.scheduled_date}-${item.position}-${item.poi_id}`,
        poi_id: item.poi_id,
        name: item.name,
        category: item.category,
        latitude: item.latitude,
        longitude: item.longitude,
        scheduled_date: item.scheduled_date,
        time_slot: item.time_slot,
        start_time: item.start_time,
        end_time: item.end_time,
        duration_minutes: item.duration_minutes,
        position: item.position,
        opening_hours: item.opening_hours,
        opening_hours_status: item.opening_hours_status,
        opening_hours_warning: item.opening_hours_warning,
        admission_cost_eur: item.admission_cost_eur,
        admission_fee_status: item.admission_fee_status,
        indoor_outdoor: item.indoor_outdoor,
        website: item.website,
        notes: null,
        isUnsaved: true,
      });
    }
  }
  return stops;
}

export function repositionItemsByDay(items: EditableStop[]): EditableStop[] {
  const byDay = new Map<string, EditableStop[]>();
  for (const item of items) {
    const list = byDay.get(item.scheduled_date) ?? [];
    list.push(item);
    byDay.set(item.scheduled_date, list);
  }

  const orderedDates = [...byDay.keys()].sort();
  const result: EditableStop[] = [];
  for (const date of orderedDates) {
    const dayList = byDay.get(date) ?? [];
    dayList.sort(
      (a, b) =>
        a.start_time.localeCompare(b.start_time) ||
        a.end_time.localeCompare(b.end_time) ||
        a.id.localeCompare(b.id),
    );
    dayList.forEach((item, idx) => {
      result.push({
        ...item,
        position: idx + 1,
        time_slot: deriveTimeSlot(item.start_time),
        duration_minutes: computeDurationMinutes(item.start_time, item.end_time),
      });
    });
  }
  return result;
}

export function toSavePayload(
  items: EditableStop[],
  shortlist?: TripShortlistItemInput[],
): TripSavePayload {
  const mappedItems: ItineraryItemInput[] = items.map((item) => ({
    poi_id: item.poi_id,
    scheduled_date: item.scheduled_date,
    start_time: normalizeApiTime(item.start_time),
    end_time: normalizeApiTime(item.end_time),
    time_slot: deriveTimeSlot(item.start_time),
    opening_hours_status: item.opening_hours_status,
    opening_hours_warning: item.opening_hours_warning ?? null,
    notes: item.notes ?? null,
  }));

  if (shortlist !== undefined) {
    return {
      items: mappedItems,
      shortlist: shortlist.map((entry) => ({
        poi_id: entry.poi_id,
        selected_by_user: entry.selected_by_user,
        pinned: entry.pinned,
      })),
    };
  }
  return { items: mappedItems };
}

function findGapWithBuffer(
  sortedIntervals: { start: number; end: number }[],
  duration: number,
  buffer: number,
): { start: number; end: number } | null {
  let cursor = DAY_START_MINUTES;
  for (const block of sortedIntervals) {
    const gapEnd = block.start - buffer;
    if (gapEnd - cursor >= duration) {
      return { start: cursor, end: cursor + duration };
    }
    cursor = Math.max(cursor, block.end + buffer);
  }
  if (DAY_END_MINUTES - cursor >= duration) {
    return { start: cursor, end: cursor + duration };
  }
  return null;
}

export function findNextOpenSlot(
  dayItems: EditableStop[],
  durationMinutes: number,
): { start_time: string; end_time: string; time_slot: TimeSlot } | null {
  const duration = Math.max(15, Math.min(durationMinutes, DAY_END_MINUTES - DAY_START_MINUTES));
  const sortedIntervals = dayItems
    .map((item) => ({
      start: parseTimeToMinutes(item.start_time),
      end: parseTimeToMinutes(item.end_time),
    }))
    .sort((a, b) => a.start - b.start || a.end - b.end);

  const gap =
    findGapWithBuffer(sortedIntervals, duration, TRANSITION_MINUTES) ??
    findGapWithBuffer(sortedIntervals, duration, 0);

  if (!gap) return null;
  const start_time = formatMinutesToHHMM(gap.start);
  const end_time = formatMinutesToHHMM(gap.end);
  return {
    start_time,
    end_time,
    time_slot: deriveTimeSlot(start_time),
  };
}

export function detectDayOverlaps(items: EditableStop[]): Set<string> {
  const overlappingIds = new Set<string>();
  const byDay = new Map<string, EditableStop[]>();

  for (const item of items) {
    const list = byDay.get(item.scheduled_date) ?? [];
    list.push(item);
    byDay.set(item.scheduled_date, list);
  }

  for (const dayList of byDay.values()) {
    const sorted = [...dayList].sort(
      (a, b) =>
        parseTimeToMinutes(a.start_time) - parseTimeToMinutes(b.start_time) ||
        parseTimeToMinutes(a.end_time) - parseTimeToMinutes(b.end_time),
    );
    let activeItem: EditableStop | null = null;
    let activeEnd = -1;

    for (const item of sorted) {
      const start = parseTimeToMinutes(item.start_time);
      const end = parseTimeToMinutes(item.end_time);
      if (activeItem !== null && start < activeEnd) {
        overlappingIds.add(activeItem.id);
        overlappingIds.add(item.id);
        if (end > activeEnd) {
          activeItem = item;
          activeEnd = end;
        }
      } else {
        activeItem = item;
        activeEnd = end;
      }
    }
  }

  return overlappingIds;
}

export function formatApiError(error: unknown, fallback: string): string {
  if (error instanceof ProfileApiError) {
    if (error.details.length > 0) {
      const uniqueMessages = [...new Set(error.details.map((detail) => detail.message))];
      return uniqueMessages.join(" ");
    }
    if (error.message.trim()) return error.message;
  } else if (error instanceof Error && error.message.trim()) {
    return error.message;
  }
  return fallback;
}
