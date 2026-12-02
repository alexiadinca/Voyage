"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { fetchDestinations } from "@/lib/destinations/api";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import {
  fetchDestinationRatings,
  saveDestinationRating,
  saveTopDestinations,
} from "@/lib/profile/destination-ratings";
import type { Destination } from "@/types/destination";
import type {
  DestinationAnswer,
  DestinationRatings,
  DestinationRatingUpdate,
} from "@/types/destination-rating";

export type RatingsLoadState =
  | { status: "loading" }
  | { status: "locked" }
  | { status: "error"; message: string }
  | { status: "ready"; destinations: Destination[] };

export type SaveFailure = { message: string; update: DestinationRatingUpdate };
export type TopFailure = { message: string; destinationIds: string[] };

type QueuedSave =
  | { kind: "rating"; destinationId: string; update: DestinationRatingUpdate }
  | { kind: "top"; destinationIds: string[] };

type PendingSaves = {
  ratings: Record<string, DestinationRatingUpdate>;
  /** The top list on its way to the backend, if any. */
  top: string[] | null;
};

const TOP_KEY = "top";
const NOTHING_PENDING: PendingSaves = { ratings: {}, top: null };

const NO_RATINGS: DestinationRatings = { ratings: [], top_destination_ids: [] };

/** Only places the traveler visited or wants to visit can be ranked. */
export function isTopEligible(answer: DestinationAnswer | undefined): boolean {
  return answer === "visited" || answer === "want_to_go";
}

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
  const [pending, setPending] = useState<PendingSaves>(NOTHING_PENDING);
  const [failures, setFailures] = useState<Record<string, SaveFailure>>({});
  const [topFailure, setTopFailure] = useState<TopFailure | null>(null);

  const queueRef = useRef(new Map<string, QueuedSave>());
  const runningRef = useRef<Promise<void> | null>(null);
  const onUnauthorizedRef = useRef(onUnauthorized);

  useEffect(() => {
    onUnauthorizedRef.current = onUnauthorized;
  }, [onUnauthorized]);

  const syncPending = useCallback(() => {
    const next: PendingSaves = { ratings: {}, top: null };
    for (const item of queueRef.current.values()) {
      if (item.kind === "top") next.top = item.destinationIds;
      else next.ratings[item.destinationId] = item.update;
    }
    setPending(next);
  }, []);

  // Next.js keeps this page's state after navigating away: every visit starts from the saved data.
  useLayoutEffect(() => {
    return () => {
      setLoadState({ status: "loading" });
      setFailures({});
      setTopFailure(null);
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

  const hasPending = pending.top !== null || Object.keys(pending.ratings).length > 0;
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
      const [key, item] = next.value;
      try {
        const token = await getAccessToken();
        if (!token) throw new ProfileApiError("Please log in again.", 401);
        setSaved(
          item.kind === "top"
            ? await saveTopDestinations(token, item.destinationIds)
            : await saveDestinationRating(token, item.destinationId, item.update),
        );
      } catch (err) {
        if (isUnauthorized(err)) {
          queue.clear();
          syncPending();
          onUnauthorizedRef.current();
          return;
        }
        // A newer edit of the same thing replaces this one, so its failure is moot.
        if (queue.get(key) === item) {
          const message = failureMessage(err);
          if (item.kind === "top") {
            setTopFailure({ message, destinationIds: item.destinationIds });
          } else {
            const failure = { message, update: item.update };
            setFailures((prev) => ({ ...prev, [item.destinationId]: failure }));
          }
        }
        // The request may have been saved even though its answer was lost.
        try {
          const token = await getAccessToken();
          if (token) setSaved(await fetchDestinationRatings(token));
        } catch {
          // Keep showing the last confirmed state.
        }
      }
      if (queue.get(key) === item) queue.delete(key);
      syncPending();
    }
  }, [syncPending]);

  const start = useCallback(() => {
    syncPending();
    runningRef.current ??= drain().finally(() => {
      runningRef.current = null;
    });
  }, [drain, syncPending]);

  const saveTop = useCallback(
    (destinationIds: string[]) => {
      setTopFailure(null);
      // Moved to the end, after the answers that make its destinations eligible.
      queueRef.current.delete(TOP_KEY);
      queueRef.current.set(TOP_KEY, { kind: "top", destinationIds });
      start();
    },
    [start],
  );

  const save = useCallback(
    (destinationId: string, update: DestinationRatingUpdate) => {
      setFailures((prev) => {
        const rest = { ...prev };
        delete rest[destinationId];
        return rest;
      });
      const queue = queueRef.current;
      queue.set(destinationId, { kind: "rating", destinationId, update });
      const top = queue.get(TOP_KEY);
      if (top?.kind === "top" && !isTopEligible(update.answer)) {
        const destinationIds = top.destinationIds.filter((id) => id !== destinationId);
        queue.set(TOP_KEY, { kind: "top", destinationIds });
      }
      start();
    },
    [start],
  );

  const retryLoad = useCallback(() => {
    setLoadState({ status: "loading" });
    setReloadKey((prev) => prev + 1);
  }, []);

  return {
    loadState,
    saved,
    pending,
    hasPending,
    failures,
    topFailure,
    save,
    saveTop,
    retryLoad,
  };
}
