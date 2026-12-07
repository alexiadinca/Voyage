"use client";

import { useEffect, useMemo, useState } from "react";

import { fetchDestinationBySlug } from "@/lib/destinations/api";
import type { Destination, MonthlyClimate } from "@/types/destination";

// Climate records do not change while the page is open, so each city is fetched once.
const cache = new Map<string, Promise<MonthlyClimate[] | undefined>>();

function loadClimate(slug: string): Promise<MonthlyClimate[] | undefined> {
  let pending = cache.get(slug);
  if (!pending) {
    pending = fetchDestinationBySlug(slug)
      .then((detail) => detail.monthly_climate)
      .catch(() => {
        cache.delete(slug);
        return undefined;
      });
    cache.set(slug, pending);
  }
  return pending;
}

/**
 * The monthly climate of each given city, by destination id. Cities appear as their records
 * arrive; a city whose request fails stays missing, and the planner simply shows no weather.
 */
export function useMonthlyClimate(
  destinations: Destination[],
): Record<string, MonthlyClimate[] | undefined> {
  const [fetched, setFetched] = useState<Record<string, MonthlyClimate[] | undefined>>({});
  const key = destinations.map((d) => d.slug).join(",");

  useEffect(() => {
    let cancelled = false;
    for (const destination of destinations) {
      if (destination.monthly_climate) continue;
      void loadClimate(destination.slug).then((monthly) => {
        if (!cancelled && monthly) {
          setFetched((prev) => ({ ...prev, [destination.id]: monthly }));
        }
      });
    }
    return () => {
      cancelled = true;
    };
    // `key` stands for the list of cities.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return useMemo(() => {
    const known = Object.fromEntries(
      destinations.filter((d) => d.monthly_climate).map((d) => [d.id, d.monthly_climate]),
    );
    return { ...fetched, ...known };
    // `key` stands for the list of cities.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fetched, key]);
}

/** Clears the cache, for tests. */
export function resetClimateCache() {
  cache.clear();
}
