"use client";

import { useEffect, useMemo, useState } from "react";

import { inclusiveDayCount, type IsoDate } from "@/lib/dates/calendar";
import { getAccessToken } from "@/lib/profile/api";
import { fetchTripWeatherPreview } from "@/lib/weather/api";
import type { ClimatePreference } from "@/types/profile";
import type { TripTravelGroup } from "@/types/trip";
import type { WeatherTripPreviewItem, WeatherTripPreviewRequest } from "@/types/weather";

import { MAX_TRIP_DAYS } from "./trip-plan";

export type WeatherPreviewStatus = "idle" | "loading" | "ready" | "error";

export type UseTripWeatherPreviewParams = {
  enabled: boolean;
  startDate: IsoDate | null;
  endDate: IsoDate | null;
  destinationIds: string[];
  climatePreference: ClimatePreference | null;
  travelGroup: TripTravelGroup | null;
  childrenCount: number;
  winterSportsInterest: number | null;
  debounceMs?: number;
};

export type TripWeatherPreviewState = {
  previewsById: Record<string, WeatherTripPreviewItem>;
  status: WeatherPreviewStatus;
};

type FetchResultState = {
  key: string;
  status: "ready" | "error";
  items: Record<string, WeatherTripPreviewItem>;
};

const EMPTY_PREVIEWS: Record<string, WeatherTripPreviewItem> = {};
const MAX_BATCH_IDS = 35;
const DEFAULT_DEBOUNCE_MS = 250;

const batchCache = new Map<string, Record<string, WeatherTripPreviewItem>>();
const itemCache = new Map<string, Map<string, WeatherTripPreviewItem>>();

function readCachedSubset(
  contextKey: string,
  ids: string[],
): Record<string, WeatherTripPreviewItem> | null {
  const byId = itemCache.get(contextKey);
  if (!byId) return null;
  const subset: Record<string, WeatherTripPreviewItem> = {};
  for (const id of ids) {
    const item = byId.get(id);
    if (!item) return null;
    subset[id] = item;
  }
  return subset;
}

/**
 * Fetches batched weather previews for the chosen dates and traveler context.
 * Budget is intentionally excluded so changing budget never refetches weather.
 */
export function useTripWeatherPreview({
  enabled,
  startDate,
  endDate,
  destinationIds,
  climatePreference,
  travelGroup,
  childrenCount,
  winterSportsInterest,
  debounceMs = DEFAULT_DEBOUNCE_MS,
}: UseTripWeatherPreviewParams): TripWeatherPreviewState {
  const [fetchResult, setFetchResult] = useState<FetchResultState | null>(null);

  const idsKey = destinationIds.join(",");
  const sortedIds = useMemo(
    () =>
      Array.from(new Set(idsKey ? idsKey.split(",") : []))
        .filter(Boolean)
        .sort()
        .slice(0, MAX_BATCH_IDS),
    [idsKey],
  );

  const canFetch =
    enabled &&
    startDate !== null &&
    endDate !== null &&
    sortedIds.length > 0 &&
    endDate >= startDate &&
    inclusiveDayCount(startDate, endDate) <= MAX_TRIP_DAYS;

  const contextKey = useMemo(
    () =>
      JSON.stringify({
        startDate,
        endDate,
        climatePreference: climatePreference ?? null,
        travelGroup: travelGroup ?? null,
        childrenCount,
        winterSportsInterest: winterSportsInterest ?? null,
      }),
    [startDate, endDate, climatePreference, travelGroup, childrenCount, winterSportsInterest],
  );

  const fullCacheKey = useMemo(
    () => JSON.stringify({ contextKey, destinationIds: sortedIds }),
    [contextKey, sortedIds],
  );

  const cachedState = useMemo((): TripWeatherPreviewState | null => {
    if (!canFetch) {
      return { previewsById: EMPTY_PREVIEWS, status: "idle" };
    }
    const exact = batchCache.get(fullCacheKey);
    if (exact) {
      return { previewsById: exact, status: "ready" };
    }
    const subset = readCachedSubset(contextKey, sortedIds);
    if (subset) {
      return { previewsById: subset, status: "ready" };
    }
    return null;
  }, [canFetch, fullCacheKey, contextKey, sortedIds]);

  const hasCached = cachedState !== null;

  useEffect(() => {
    if (!canFetch || hasCached || !startDate || !endDate) return;

    const controller = new AbortController();

    async function run() {
      try {
        const token = await getAccessToken();
        if (controller.signal.aborted) return;
        if (!token) {
          setFetchResult({ key: fullCacheKey, status: "error", items: EMPTY_PREVIEWS });
          return;
        }

        const payload: WeatherTripPreviewRequest = {
          start_date: startDate!,
          end_date: endDate!,
          destination_ids: sortedIds,
          category: null,
          climate_preference: climatePreference ?? null,
          travel_group: travelGroup ?? null,
          children_count: childrenCount,
          winter_sports_interest: winterSportsInterest ?? null,
        };

        const response = await fetchTripWeatherPreview(token, payload, controller.signal);
        if (controller.signal.aborted) return;

        const itemsById: Record<string, WeatherTripPreviewItem> = {};
        let contextItems = itemCache.get(contextKey);
        if (!contextItems) {
          contextItems = new Map<string, WeatherTripPreviewItem>();
          itemCache.set(contextKey, contextItems);
        }
        for (const item of response.items) {
          itemsById[item.destination_id] = item;
          contextItems.set(item.destination_id, item);
        }
        batchCache.set(fullCacheKey, itemsById);

        setFetchResult({ key: fullCacheKey, status: "ready", items: itemsById });
      } catch (error) {
        if (controller.signal.aborted || (error instanceof Error && error.name === "AbortError")) {
          return;
        }
        setFetchResult({ key: fullCacheKey, status: "error", items: EMPTY_PREVIEWS });
      }
    }

    const timer = setTimeout(() => {
      void run();
    }, debounceMs);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [
    canFetch,
    hasCached,
    fullCacheKey,
    contextKey,
    startDate,
    endDate,
    sortedIds,
    climatePreference,
    travelGroup,
    childrenCount,
    winterSportsInterest,
    debounceMs,
  ]);

  if (cachedState) return cachedState;
  if (fetchResult && fetchResult.key === fullCacheKey) {
    return { previewsById: fetchResult.items, status: fetchResult.status };
  }
  return { previewsById: EMPTY_PREVIEWS, status: "loading" };
}

/** Clears the weather preview cache, for tests. */
export function resetWeatherPreviewCache() {
  batchCache.clear();
  itemCache.clear();
}
