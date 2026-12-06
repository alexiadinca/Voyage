"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { fetchDestinations } from "@/lib/destinations/api";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { fetchDestinationPicks, saveDestinationPicks } from "@/lib/profile/destination-picks";
import type { Destination } from "@/types/destination";
import type { DestinationPicks } from "@/types/destination-picks";

import { cleanPicks, type Picks } from "./picks";

export type PicksLoadState =
  | { status: "loading" }
  | { status: "locked" }
  | { status: "error"; message: string }
  | { status: "ready"; destinations: Destination[]; saved: Picks; completed: boolean };

export type PicksSaveResult =
  { ok: true; picks: DestinationPicks } | { ok: false; message: string };

function failureMessage(err: unknown): string {
  // Anything else is a network failure, whose browser message would not help the traveler.
  return err instanceof ProfileApiError
    ? err.message
    : "We could not reach Voyage. Check your connection.";
}

function isUnauthorized(err: unknown): boolean {
  return err instanceof ProfileApiError && err.status === 401;
}

/** Loads the catalog with the traveler's saved picks, and saves all 15 picks at once. */
export function useDestinationPicks(userId: string | null, onUnauthorized: () => void) {
  const [loadState, setLoadState] = useState<PicksLoadState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);
  const onUnauthorizedRef = useRef(onUnauthorized);

  useEffect(() => {
    onUnauthorizedRef.current = onUnauthorized;
  }, [onUnauthorized]);

  // Next.js keeps this page's state after navigating away: every visit starts from the saved data.
  useLayoutEffect(() => {
    return () => setLoadState({ status: "loading" });
  }, []);

  useEffect(() => {
    if (!userId) return;
    const controller = new AbortController();

    async function load() {
      try {
        const token = await getAccessToken();
        if (controller.signal.aborted) return;
        if (!token) {
          onUnauthorizedRef.current();
          return;
        }
        const [picks, destinations] = await Promise.all([
          fetchDestinationPicks(token),
          fetchDestinations(controller.signal),
        ]);
        if (controller.signal.aborted) return;
        const catalog = [...destinations].sort((a, b) => a.city.localeCompare(b.city));
        setLoadState({
          status: "ready",
          destinations: catalog,
          saved: cleanPicks(picks, new Set(catalog.map((item) => item.id))),
          completed: picks.completed,
        });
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
    return () => controller.abort();
  }, [userId, reloadKey]);

  const save = useCallback(async (picks: Picks): Promise<PicksSaveResult> => {
    try {
      const token = await getAccessToken();
      if (!token) throw new ProfileApiError("Please log in again.", 401);
      const saved = await saveDestinationPicks(token, picks);
      return { ok: true, picks: saved };
    } catch (err) {
      if (isUnauthorized(err)) onUnauthorizedRef.current();
      return { ok: false, message: failureMessage(err) };
    }
  }, []);

  const retryLoad = useCallback(() => {
    setLoadState({ status: "loading" });
    setReloadKey((prev) => prev + 1);
  }, []);

  return { loadState, save, retryLoad };
}
