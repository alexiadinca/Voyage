import { API_BASE_URL } from "@/lib/api";
import { createClient } from "@/lib/supabase/client";
import type { ProfileSubmissionPayload, PublicQuestionnaire, UserProfile } from "@/types/profile";

export class ProfileApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ProfileApiError";
    this.status = status;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { message?: unknown };
    if (typeof body.message === "string" && body.message.trim()) {
      return body.message;
    }
  } catch {
    // Fall back to a generic message if the response body is not JSON.
  }
  return "Something went wrong while contacting Voyage. Please try again.";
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
    const message = await parseErrorMessage(response);
    throw new ProfileApiError(message, response.status);
  }

  return (await response.json()) as T;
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
