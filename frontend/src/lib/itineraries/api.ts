import { fetchTrips } from "@/lib/trips/api";
import type { SavedItinerary } from "@/types/itinerary";

/** The signed-in traveler's trips, saved ones and those still in progress. Archived ones stay out. */
export async function fetchSavedItineraries(accessToken: string): Promise<SavedItinerary[]> {
  const trips = await fetchTrips(accessToken);
  return trips
    .filter((trip) => trip.status !== "archived")
    .map((trip) => ({
      id: trip.id,
      status: trip.status,
      destination: trip.destination,
      country: trip.country,
      start_date: trip.start_date,
      end_date: trip.end_date,
      day_count: trip.day_count,
      stop_count: trip.stop_count,
      saved_at: trip.saved_at,
      created_at: trip.created_at,
    }));
}
