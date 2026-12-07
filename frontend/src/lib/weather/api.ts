import { requestJson } from "@/lib/profile/api";
import type { WeatherTripPreviewRequest, WeatherTripPreviewResponse } from "@/types/weather";

/** Batched live forecast or historical weather preview for candidate or chosen cities. */
export function fetchTripWeatherPreview(
  accessToken: string,
  payload: WeatherTripPreviewRequest,
  signal?: AbortSignal,
): Promise<WeatherTripPreviewResponse> {
  return requestJson<WeatherTripPreviewResponse>("/weather/trip-preview", accessToken, {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}
