import { requestJson } from "@/lib/profile/api";
import type {
  DestinationRecommendationRequest,
  DestinationRecommendationsResponse,
  POIRecommendationRequest,
  POIRecommendationsResponse,
} from "@/types/recommendation";

/** Ranks eligible destinations for the signed-in traveler via Model 1 (VOY-99, VOY-100). */
export function fetchDestinationRecommendations(
  accessToken: string,
  payload: DestinationRecommendationRequest,
  signal?: AbortSignal,
): Promise<DestinationRecommendationsResponse> {
  return requestJson<DestinationRecommendationsResponse>(
    "/recommendations/destinations",
    accessToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    },
  );
}

/** Ranks curated destination POIs for the signed-in traveler via Model 2 (VOY-21). */
export function fetchPoiRecommendations(
  accessToken: string,
  payload: POIRecommendationRequest,
  signal?: AbortSignal,
): Promise<POIRecommendationsResponse> {
  return requestJson<POIRecommendationsResponse>("/recommendations/pois", accessToken, {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}
