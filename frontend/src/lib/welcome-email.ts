import { API_BASE_URL } from "@/lib/api";

/** Users already asked for during this page load. */
const requested = new Set<string>();

const storageKey = (userId: string) => `voyage:welcome:${userId}`;

function isDone(userId: string): boolean {
  try {
    return window.sessionStorage.getItem(storageKey(userId)) !== null;
  } catch {
    return false;
  }
}

function markDone(userId: string): void {
  try {
    window.sessionStorage.setItem(storageKey(userId), "done");
  } catch {
    // Storage unavailable: the next page load asks again, and the backend sends nothing twice.
  }
}

async function send(userId: string, accessToken: string): Promise<void> {
  try {
    const response = await fetch(`${API_BASE_URL}/auth/welcome`, {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}` },
      // Finishes even if the traveler moves to another page right away.
      keepalive: true,
    });
    if (response.ok) markDone(userId);
  } catch {
    // Backend unreachable: the next visit tries again.
  }
}

/**
 * Asks the backend to send the welcome email if this traveler has not received it. The backend
 * decides whether to send. Nothing waits for the answer and failures are silent, so this can
 * never get in the way of signing in.
 */
export function requestWelcomeEmail(userId: string, accessToken: string): void {
  if (requested.has(userId) || isDone(userId)) return;
  requested.add(userId);
  void send(userId, accessToken);
}
