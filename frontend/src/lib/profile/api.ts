import { API_BASE_URL } from "@/lib/api";
import { createClient } from "@/lib/supabase/client";
import type { ProfileSubmissionPayload, PublicQuestionnaire, UserProfile } from "@/types/profile";

export type ApiErrorDetail = {
  field?: string | null;
  message: string;
  type?: string | null;
};

export class ProfileApiError extends Error {
  status: number;
  details: ApiErrorDetail[];

  constructor(message: string, status: number, details: ApiErrorDetail[] = []) {
    super(message);
    this.name = "ProfileApiError";
    this.status = status;
    this.details = details;
  }
}

async function parseErrorPayload(
  response: Response,
): Promise<{ message: string; details: ApiErrorDetail[] }> {
  try {
    const body = (await response.json()) as { message?: unknown; details?: unknown };
    const message =
      typeof body.message === "string" && body.message.trim()
        ? body.message
        : "Something went wrong while contacting Voyage. Please try again.";
    const details = Array.isArray(body.details)
      ? body.details.filter(
          (item): item is ApiErrorDetail =>
            typeof item === "object" &&
            item !== null &&
            typeof (item as { message?: unknown }).message === "string",
        )
      : [];
    return { message, details };
  } catch {
    // Fall back to a generic message if the response body is not JSON.
  }
  return {
    message: "Something went wrong while contacting Voyage. Please try again.",
    details: [],
  };
}

/** Authenticated JSON request to the Voyage API. Throws `ProfileApiError` on a non-2xx status. */
export async function requestJson<T>(
  path: string,
  accessToken: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${accessToken}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    const { message, details } = await parseErrorPayload(response);
    throw new ProfileApiError(message, response.status, details);
  }

  return (await response.json()) as T;
}

/** Authenticated file download from the Voyage API. Throws `ProfileApiError` on a non-2xx status. */
export async function requestBlob(
  path: string,
  accessToken: string,
  accept: string,
): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { Accept: accept, Authorization: `Bearer ${accessToken}` },
  });

  if (!response.ok) {
    const { message, details } = await parseErrorPayload(response);
    throw new ProfileApiError(message, response.status, details);
  }

  return response.blob();
}

/** Reads the current Supabase access token from the browser session. */
export async function getAccessToken(): Promise<string | null> {
  const { data } = await createClient().auth.getSession();
  return data.session?.access_token ?? null;
}

export function fetchPublicQuestionnaire(accessToken: string): Promise<PublicQuestionnaire> {
  return requestJson<PublicQuestionnaire>("/profile/questionnaire", accessToken);
}

export function fetchUserProfile(accessToken: string): Promise<UserProfile> {
  return requestJson<UserProfile>("/profile", accessToken);
}

export function submitUserProfile(
  accessToken: string,
  payload: ProfileSubmissionPayload,
): Promise<UserProfile> {
  return requestJson<UserProfile>("/profile", accessToken, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}
