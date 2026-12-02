import { API_BASE_URL } from "@/lib/api";
import type {
  AdminDestinationDetail,
  AdminDestinationSummary,
  DestinationFeatureChangeList,
  DestinationFeaturePatch,
  DestinationFeaturesUpdateResponse,
} from "@/types/admin-destinations";

export type ApiErrorDetail = {
  field: string | null;
  message: string;
  type: string | null;
};

export class AdminDestinationApiError extends Error {
  status: number;
  details: ApiErrorDetail[];

  constructor(message: string, status: number, details: ApiErrorDetail[] = []) {
    super(message);
    this.name = "AdminDestinationApiError";
    this.status = status;
    this.details = details;
  }
}

async function parseErrorResponse(response: Response): Promise<AdminDestinationApiError> {
  try {
    const body = (await response.json()) as {
      message?: unknown;
      details?: ApiErrorDetail[];
    };
    const message =
      typeof body.message === "string" && body.message.trim()
        ? body.message
        : `Request failed with status ${response.status}.`;
    const details = Array.isArray(body.details) ? body.details : [];
    return new AdminDestinationApiError(message, response.status, details);
  } catch {
    return new AdminDestinationApiError(
      `Request failed with status ${response.status}.`,
      response.status,
    );
  }
}

export async function fetchReviewDestinations(
  signal?: AbortSignal,
): Promise<AdminDestinationSummary[]> {
  const response = await fetch(`${API_BASE_URL}/destinations`, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw await parseErrorResponse(response);
  const body = (await response.json()) as { items: AdminDestinationSummary[] };
  return body.items;
}

export async function fetchReviewDestinationDetail(
  slug: string,
  signal?: AbortSignal,
): Promise<AdminDestinationDetail> {
  const response = await fetch(`${API_BASE_URL}/destinations/${encodeURIComponent(slug)}`, {
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw await parseErrorResponse(response);
  return (await response.json()) as AdminDestinationDetail;
}

export async function updateDestinationFeatures(
  accessToken: string,
  slug: string,
  patch: DestinationFeaturePatch,
): Promise<DestinationFeaturesUpdateResponse> {
  const response = await fetch(
    `${API_BASE_URL}/admin/destinations/${encodeURIComponent(slug)}/features`,
    {
      method: "PATCH",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${accessToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(patch),
    },
  );
  if (!response.ok) throw await parseErrorResponse(response);
  return (await response.json()) as DestinationFeaturesUpdateResponse;
}

export async function fetchDestinationFeatureChanges(
  accessToken: string,
  limit = 200,
  signal?: AbortSignal,
): Promise<DestinationFeatureChangeList> {
  const response = await fetch(
    `${API_BASE_URL}/admin/destinations/changes?limit=${encodeURIComponent(String(limit))}`,
    {
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${accessToken}`,
      },
      signal,
    },
  );
  if (!response.ok) throw await parseErrorResponse(response);
  return (await response.json()) as DestinationFeatureChangeList;
}
