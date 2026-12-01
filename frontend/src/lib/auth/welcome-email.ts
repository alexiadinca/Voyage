import { API_BASE_URL } from "@/lib/api";

const WELCOME_EMAIL_TIMEOUT_MS = 4000;

/**
 * Triggers the backend's idempotent welcome email endpoint once a traveler verifies
 * their email address. Failures are swallowed so verification redirects never break.
 */
export async function triggerWelcomeEmail(accessToken: string): Promise<void> {
  try {
    await fetch(`${API_BASE_URL}/auth/welcome-email`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
      cache: "no-store",
      signal: AbortSignal.timeout(WELCOME_EMAIL_TIMEOUT_MS),
    });
  } catch {
    // Best-effort side effect: never block or fail the verification callback.
  }
}
