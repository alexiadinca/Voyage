import { describe, expect, it } from "vitest";

import type { TripItineraryGenerateResponse } from "@/types/trip";

import {
  deriveTimeSlot,
  detectDayOverlaps,
  type EditableStop,
  findNextOpenSlot,
  generatedToEditableItems,
  toSavePayload,
  unscheduledUserPicks,
} from "./editor-utils";

const SAMPLE_GENERATED: TripItineraryGenerateResponse = {
  trip_id: "trip-1",
  destination_slug: "lisbon",
  timezone: "Europe/Lisbon",
  start_date: "2027-03-12",
  end_date: "2027-03-13",
  day_count: 2,
  days: [
    {
      day_index: 1,
      scheduled_date: "2027-03-12",
      total_scheduled_minutes: 90,
      free_minutes: 390,
      items: [
        {
          poi_id: "poi-1",
          name: "Belém Tower",
          category: "landmark",
          latitude: 38.69,
          longitude: -9.21,
          scheduled_date: "2027-03-12",
          time_slot: "morning",
          start_time: "09:00:00",
          end_time: "10:30:00",
          duration_minutes: 90,
          position: 1,
          priority_tier: "pinned",
          pinned: true,
          selected_by_user: true,
          opening_hours: "10:00-17:30",
          opening_hours_status: "known",
          opening_hours_warning: null,
          admission_cost_eur: 8,
          admission_fee_status: "known_amount",
          indoor_outdoor: "outdoor",
          website: null,
        },
      ],
    },
    {
      day_index: 2,
      scheduled_date: "2027-03-13",
      total_scheduled_minutes: 0,
      free_minutes: 480,
      items: [],
    },
  ],
  infeasible_selections: [],
  warnings: [],
  cost_estimate: {
    estimated_total_eur: 400,
    user_budget_eur: 800,
    remaining_budget_eur: 400,
    warnings: [],
    exclusions: [],
    is_indicative: true,
  },
  scorer_version: "curated_heuristic_v1",
};

describe("editor-utils", () => {
  it("derives morning, afternoon, and evening slots consistently with backend", () => {
    expect(deriveTimeSlot("09:00")).toBe("morning");
    expect(deriveTimeSlot("11:59")).toBe("morning");
    expect(deriveTimeSlot("12:00")).toBe("afternoon");
    expect(deriveTimeSlot("17:59")).toBe("afternoon");
    expect(deriveTimeSlot("18:00")).toBe("evening");
  });

  it("converts generated response to editable stops and strips client-only fields in toSavePayload", () => {
    const editable = generatedToEditableItems(SAMPLE_GENERATED);
    expect(editable).toHaveLength(1);
    expect(editable[0].isUnsaved).toBe(true);
    expect(editable[0].notes).toBeNull();

    const payload = toSavePayload(editable, [
      { poi_id: "poi-1", selected_by_user: true, pinned: true },
    ]);
    expect(Object.keys(payload)).toEqual(["items", "shortlist"]);
    expect(Object.keys(payload.items[0]).sort()).toEqual([
      "end_time",
      "notes",
      "opening_hours_status",
      "opening_hours_warning",
      "poi_id",
      "scheduled_date",
      "start_time",
      "time_slot",
    ]);
    expect(payload.shortlist).toEqual([{ poi_id: "poi-1", selected_by_user: true, pinned: true }]);
  });

  it("finds next open slot on empty, busy, and full days", () => {
    expect(findNextOpenSlot([], 60)).toEqual({
      start_time: "09:00",
      end_time: "10:00",
      time_slot: "morning",
    });

    const [stop] = generatedToEditableItems(SAMPLE_GENERATED);
    expect(findNextOpenSlot([stop], 60)).toEqual({
      start_time: "10:45",
      end_time: "11:45",
      time_slot: "morning",
    });

    const fullDayStop: EditableStop = {
      ...stop,
      start_time: "09:00:00",
      end_time: "22:00:00",
    };
    expect(findNextOpenSlot([fullDayStop], 60)).toBeNull();
  });

  it("detects overlapping stops on the same day only", () => {
    const [base] = generatedToEditableItems(SAMPLE_GENERATED);
    const items: EditableStop[] = [
      { ...base, id: "a", start_time: "09:00:00", end_time: "11:00:00" },
      { ...base, id: "b", start_time: "10:30:00", end_time: "12:00:00" },
      {
        ...base,
        id: "c",
        scheduled_date: "2027-03-13",
        start_time: "10:30:00",
        end_time: "12:00:00",
      },
    ];
    const overlaps = detectDayOverlaps(items);
    expect(overlaps.has("a")).toBe(true);
    expect(overlaps.has("b")).toBe(true);
    expect(overlaps.has("c")).toBe(false);
  });
});

describe("unscheduledUserPicks", () => {
  const base = {
    category: "museum",
    explanation: "Could not be scheduled.",
  } as const;

  it("keeps only the traveler's own picks that were not scheduled", () => {
    const result = unscheduledUserPicks([
      {
        ...base,
        poi_id: "pinned",
        name: "Pinned",
        priority_tier: "pinned",
        pinned: true,
        selected_by_user: true,
        reason_code: "closed_during_trip_dates",
      },
      {
        ...base,
        poi_id: "selected",
        name: "Selected",
        priority_tier: "selected",
        pinned: false,
        selected_by_user: true,
        reason_code: "insufficient_time_capacity",
      },
      {
        ...base,
        poi_id: "suggested",
        name: "Suggested",
        priority_tier: "recommended",
        pinned: false,
        selected_by_user: false,
        reason_code: "insufficient_time_capacity",
      },
      {
        ...base,
        poi_id: "repeat",
        name: "Repeat",
        priority_tier: "selected",
        pinned: false,
        selected_by_user: true,
        reason_code: "duplicate_unrequested_repeat",
      },
    ]);

    expect(result.map((item) => item.poi_id)).toEqual(["pinned", "selected"]);
  });
});
