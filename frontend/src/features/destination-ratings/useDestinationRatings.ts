"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { fetchDestinations } from "@/lib/destinations/api";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { fetchDestinationRatings, saveDestinationRating } from "@/lib/profile/destination-ratings";
import type { Destination } from "@/types/destination";
import type { DestinationRatings, DestinationRatingUpdate } from "@/types/destination-rating";

export type RatingsLoadState =
  | { status: "loading" }
  | { status: "locked" }
  | { status: "error"; message: string }
  | { status: "ready"; destinations: Destination[] };

export type SaveFailure = { message: string; update: DestinationRatingUpdate };

const NO_RATINGS: DestinationRatings = { ratings: [], top_destination_ids: [] };

function failureMessage(err: unknown): string {
  // Anything else is a network failure, whose browser message would not help the traveler.
  return err instanceof ProfileApiError
    ? err.message
    : "We could not reach Voyage. Check your connection.";
}

function isUnauthorized(err: unknown): boolean {
  return err instanceof ProfileApiError && err.status === 401;
}

/**
 * Loads the catalog with the saved ratings and saves every edit as it is made.
 *
 * `saved` only ever holds what the backend confirmed. Edits wait in `pending` and are sent one at
 * a time, so they reach the backend in the order they were made.
 */
export function useDestinationRatings(userId: string | null, onUnauthorized: () => void) {
  const [loadState, setLoadState] = useState<RatingsLoadState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);
  const [saved, setSaved] = useState<DestinationRatings>(NO_RATINGS);
  const [pending, setPending] = useState<Record<string, DestinationRatingUpdate>>({});
  const [failures, setFailures] = useState<Record<string, SaveFailure>>({});

  const queueRef = useRef(new Map<string, DestinationRatingUpdate>());
  const runningRef = useRef<Promise<void> | null>(null);
  const onUnauthorizedRef = useRef(onUnauthorized);

  useEffect(() => {
    onUnauthorizedRef.current = onUnauthorized;
  }, [onUnauthorized]);

  const syncPending = useCallback(() => {
    setPending(Object.fromEntries(queueRef.current));
  }, []);

  // Next.js keeps this page's state after navigating away: every visit starts from the saved data.
  useLayoutEffect(() => {
    return () => {
      setLoadState({ status: "loading" });
      setFailures({});
    };
  }, []);

  useEffect(() => {
    if (!userId) {
      // Unsent edits of one account must never be saved to the next one.
      queueRef.current.clear();
      return;
    }
    const controller = new AbortController();

    async function load() {
      try {
        // Saves from an earlier visit may still be on their way.
        await runningRef.current;
        const token = await getAccessToken();
        if (controller.signal.aborted) return;
        if (!token) {
          onUnauthorizedRef.current();
          return;
        }
        const [ratings, destinations] = await Promise.all([
          fetchDestinationRatings(token),
          fetchDestinations(controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setSaved(ratings);
        setLoadState({ status: "ready", destinations });
      } catch (err) {
        if (controller.signal.aborted) return;
        if (isUnauthorized(err)) {
          onUnauthorizedRef.current();
        } else if (err instanceof ProfileApiError && err.status === 409) {
          setLoadState({ status: "locked" });
        } else {
          setLoadState({ status: "error", message: failureMessage(err) });
        }
      }
    }

    void load();
    return () => {
      controller.abort();
    };
  }, [userId, reloadKey]);

  const hasPending = Object.keys(pending).length > 0;
  useEffect(() => {
    if (!hasPending) return;
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasPending]);

  const drain = useCallback(async () => {
    const queue = queueRef.current;
    for (let next = queue.entries().next(); !next.done; next = queue.entries().next()) {
      const [destinationId, update] = next.value;
      try {
        const token = await getAccessToken();
        if (!token) throw new ProfileApiError("Please log in again.", 401);
        setSaved(await saveDestinationRating(token, destinationId, update));
      } catch (err) {
        if (isUnauthorized(err)) {
          queue.clear();
          syncPending();
          onUnauthorizedRef.current();
          return;
        }
        // A newer choice for the same destination replaces this one, so its failure is moot.
        if (queue.get(destinationId) === update) {
          const failure = { message: failureMessage(err), update };
          setFailures((prev) => ({ ...prev, [destinationId]: failure }));
        }
        // The request may have been saved even though its answer was lost.
        try {
          const token = await getAccessToken();
          if (token) setSaved(await fetchDestinationRatings(token));
        } catch {
          // Keep showing the last confirmed state.
        }
      }
      if (queue.get(destinationId) === update) queue.delete(destinationId);
      syncPending();
    }
  }, [syncPending]);

  const save = useCallback(
    (destinationId: string, update: DestinationRatingUpdate) => {
      setFailures((prev) => {
        const rest = { ...prev };
        delete rest[destinationId];
        return rest;
      });
      queueRef.current.set(destinationId, update);
      syncPending();
      runningRef.current ??= drain().finally(() => {
        runningRef.current = null;
      });
    },
    [drain, syncPending],
  );

  const retryLoad = useCallback(() => {
    setLoadState({ status: "loading" });
    setReloadKey((prev) => prev + 1);
  }, []);

  return { loadState, saved, pending, hasPending, failures, save, retryLoad };
}
