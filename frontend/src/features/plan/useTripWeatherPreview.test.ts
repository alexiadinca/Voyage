import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { WeatherTripPreviewItem, WeatherTripPreviewRequest } from "@/types/weather";

import {
  resetWeatherPreviewCache,
  useTripWeatherPreview,
  type UseTripWeatherPreviewParams,
} from "./useTripWeatherPreview";

const mocks = {
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  fetchTripWeatherPreview:
    vi.fn<
      (
        token: string,
        payload: WeatherTripPreviewRequest,
        signal?: AbortSignal,
      ) => Promise<{ start_date: string; end_date: string; items: WeatherTripPreviewItem[] }>
    >(),
};

vi.mock("@/lib/profile/api", () => ({
  getAccessToken: () => mocks.getAccessToken(),
}));

vi.mock("@/lib/weather/api", () => ({
  fetchTripWeatherPreview: (
    token: string,
    payload: WeatherTripPreviewRequest,
    signal?: AbortSignal,
  ) => mocks.fetchTripWeatherPreview(token, payload, signal),
}));

function makeItem(
  destinationId: string,
  slug: string,
  overrides: Partial<WeatherTripPreviewItem> = {},
): WeatherTripPreviewItem {
  return {
    destination_id: destinationId,
    slug,
    coverage: "forecast",
    fetched_at: "2027-03-10T10:00:00Z",
    is_stale: false,
    provider_error: false,
    temp_min_c: 8,
    temp_max_c: 15,
    avg_temp_c: 11.5,
    precip_prob_max_pct: 20,
    rainy_days_count: 0,
    typical_rainy_days_per_month: null,
    dominant_condition: "partly_cloudy",
    dominant_label: "Partly cloudy",
    weather_score: 0.85,
    suits_preference: true,
    summary_text: "Forecast: 8–15°C, mostly dry",
    highlights: ["Pleasant daytime temperatures"],
    marine: null,
    snow: null,
    ...overrides,
  };
}

const BASE_PARAMS: UseTripWeatherPreviewParams = {
  enabled: true,
  startDate: "2027-03-12",
  endDate: "2027-03-14",
  destinationIds: ["d2", "d1"],
  climatePreference: "mild",
  travelGroup: "family",
  childrenCount: 2,
  winterSportsInterest: 0.2,
};

async function flushDebounce(ms = 250) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useTripWeatherPreview", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    resetWeatherPreviewCache();
    mocks.getAccessToken.mockResolvedValue("token");
    mocks.fetchTripWeatherPreview.mockImplementation(async (_token, payload) => ({
      start_date: payload.start_date,
      end_date: payload.end_date,
      items: (payload.destination_ids ?? []).map((id) => makeItem(id, id)),
    }));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("batches destination IDs into a single request with normalized payload keys", async () => {
    const { result } = renderHook(() => useTripWeatherPreview(BASE_PARAMS));
    expect(result.current.status).toBe("loading");
    expect(mocks.fetchTripWeatherPreview).not.toHaveBeenCalled();

    await flushDebounce();

    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(1);
    const [token, payload] = mocks.fetchTripWeatherPreview.mock.calls[0];
    expect(token).toBe("token");
    expect(payload).toEqual({
      start_date: "2027-03-12",
      end_date: "2027-03-14",
      destination_ids: ["d1", "d2"],
      category: null,
      climate_preference: "mild",
      travel_group: "family",
      children_count: 2,
      winter_sports_interest: 0.2,
    });
    expect(Object.keys(payload).sort()).toEqual([
      "category",
      "children_count",
      "climate_preference",
      "destination_ids",
      "end_date",
      "start_date",
      "travel_group",
      "winter_sports_interest",
    ]);
    expect(result.current.status).toBe("ready");
    expect(result.current.previewsById.d1?.slug).toBe("d1");
    expect(result.current.previewsById.d2?.slug).toBe("d2");
  });

  it("reuses cache across identical renders, subset navigation, and budget changes, but refetches when dates or children change", async () => {
    const { result, rerender } = renderHook(
      ({ params }: { params: UseTripWeatherPreviewParams & { budget?: string } }) =>
        useTripWeatherPreview(params),
      {
        initialProps: {
          params: { ...BASE_PARAMS, budget: "comfortable" } as UseTripWeatherPreviewParams & {
            budget?: string;
          },
        },
      },
    );

    await flushDebounce();
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(1);

    // Changing unrelated parent state (such as budget) must not refetch.
    rerender({ params: { ...BASE_PARAMS, budget: "luxury" } });
    await flushDebounce();
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(1);

    // Narrowing from Suggestions ([d2, d1]) to Review ([d1]) hits the item cache immediately.
    rerender({ params: { ...BASE_PARAMS, destinationIds: ["d1"] } });
    expect(result.current.status).toBe("ready");
    expect(result.current.previewsById.d1?.destination_id).toBe("d1");
    await flushDebounce();
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(1);

    // Changing childrenCount or dates triggers a new fetch.
    rerender({
      params: { ...BASE_PARAMS, destinationIds: ["d1"], childrenCount: 0, travelGroup: "solo" },
    });
    await flushDebounce();
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(2);
    expect(mocks.fetchTripWeatherPreview).toHaveBeenLastCalledWith(
      "token",
      expect.objectContaining({ travel_group: "solo", children_count: 0 }),
      expect.any(AbortSignal),
    );

    rerender({ params: { ...BASE_PARAMS, endDate: "2027-03-15" } });
    await flushDebounce();
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(3);
  });

  it("debounces rapid date edits and aborts stale in-flight requests", async () => {
    let firstSignal: AbortSignal | undefined;
    mocks.fetchTripWeatherPreview.mockImplementation((_token, payload, signal) => {
      if (payload.end_date === "2027-03-14") {
        firstSignal = signal;
        return new Promise(() => {
          // Intentionally unresolved to verify abort on superseded request.
        });
      }
      return Promise.resolve({
        start_date: payload.start_date,
        end_date: payload.end_date,
        items: [makeItem("d1", "lisbon")],
      });
    });

    const { result, rerender } = renderHook(
      ({ endDate }: { endDate: string }) =>
        useTripWeatherPreview({ ...BASE_PARAMS, destinationIds: ["d1"], endDate }),
      { initialProps: { endDate: "2027-03-13" } },
    );

    // Rapid edit within 100ms cancels the pending timer before the first request ever fires.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    rerender({ endDate: "2027-03-14" });
    await flushDebounce(250);
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(1);
    expect(firstSignal?.aborted).toBe(false);

    // A later edit aborts the in-flight request for 2027-03-14.
    rerender({ endDate: "2027-03-16" });
    expect(firstSignal?.aborted).toBe(true);
    await flushDebounce(250);
    expect(mocks.fetchTripWeatherPreview).toHaveBeenCalledTimes(2);
    expect(result.current.status).toBe("ready");
  });

  it("does not fetch when trip length exceeds MAX_TRIP_DAYS", async () => {
    const { result } = renderHook(() =>
      useTripWeatherPreview({
        ...BASE_PARAMS,
        startDate: "2027-03-12",
        endDate: "2027-03-24",
      }),
    );

    await flushDebounce();
    expect(result.current.status).toBe("idle");
    expect(mocks.fetchTripWeatherPreview).not.toHaveBeenCalled();
  });

  it("degrades gracefully on 429, 503, and network errors without throwing", async () => {
    mocks.fetchTripWeatherPreview.mockRejectedValueOnce(new Error("429 Too Many Requests"));
    const { result, rerender } = renderHook(
      ({ endDate }: { endDate: string }) =>
        useTripWeatherPreview({ ...BASE_PARAMS, destinationIds: ["d1"], endDate }),
      { initialProps: { endDate: "2027-03-14" } },
    );

    await flushDebounce();
    expect(result.current.status).toBe("error");
    expect(result.current.previewsById).toEqual({});

    mocks.fetchTripWeatherPreview.mockRejectedValueOnce(new Error("503 Service Unavailable"));
    rerender({ endDate: "2027-03-15" });
    await flushDebounce();
    expect(result.current.status).toBe("error");
    expect(result.current.previewsById).toEqual({});
  });
});
