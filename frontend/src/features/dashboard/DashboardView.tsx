"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { EDIT_DESTINATION_PICKS_HREF } from "@/lib/profile/destination-picks";
import { PLACE_TAGS_PATH } from "@/lib/profile/place-tags";
import { useSession } from "@/lib/session/SessionProvider";
import type { InterestKey, UserProfile } from "@/types/profile";

const INTEREST_NAMES: Record<InterestKey, string> = {
  culture: "Culture",
  nature: "Nature",
  adventure: "Adventure",
  relaxation: "Relaxation",
  gastronomy: "Gastronomy",
  nightlife: "Nightlife",
  beach: "Beach",
  winter_sports: "Winter sports",
};

export function DashboardView() {
  const router = useRouter();
  const session = useSession();

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/dashboard"));
    }
  }, [session.status, router]);

  useEffect(() => {
    if (session.status !== "signed-in") return;
    let cancelled = false;

    async function run() {
      try {
        const token = await getAccessToken();
        if (cancelled) return;
        if (!token) {
          router.replace(withNext("/login", "/dashboard"));
          return;
        }
        const data = await fetchUserProfile(token);
        if (cancelled) return;
        if (!data.onboarding_completed) {
          router.replace("/onboarding?next=%2Fdashboard");
          return;
        }
        setProfile(data);
        setError(null);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ProfileApiError && err.status === 401) {
          router.replace(withNext("/login", "/dashboard"));
          return;
        }
        setError(err instanceof Error ? err.message : "Could not load your dashboard.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, reloadKey, router]);

  function handleRetry() {
    setLoading(true);
    setError(null);
    setReloadKey((prev) => prev + 1);
  }

  if (session.status === "loading" || (session.status === "signed-in" && loading)) {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading your Voyage dashboard…
        </p>
      </Container>
    );
  }

  if (session.status === "signed-out") return null;

  if (error || !profile) {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col gap-4 border p-8">
          <StatusMessage tone="error">{error ?? "Could not load your dashboard."}</StatusMessage>
          <div>
            <Button variant="primary" onClick={handleRetry}>
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  const topInterests = profile.interest_scores
    ? (Object.entries(profile.interest_scores) as [InterestKey, number][])
        .sort((a, b) => b[1] - a[1])
        .slice(0, 3)
    : [];
  const placeTagsCount = profile.place_tags?.length ?? 0;

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-5xl flex-col gap-8">
        <header className="flex flex-col gap-2">
          <p className="text-lagoon text-sm font-semibold">Voyage dashboard</p>
          <h1 className="text-ink font-serif text-[2rem] leading-tight sm:text-[2.5rem]">
            {session.user?.firstName ? `Welcome back, ${session.user.firstName}` : "Welcome back"}
          </h1>
          <p className="text-ink/80 max-w-[var(--container-prose)] text-base">
            Explore destinations on the map, review your travel profile, and fine-tune your
            preferences from one place.
          </p>
        </header>

        <section
          aria-labelledby="dashboard-map-heading"
          className="rounded-card border-ink/12 bg-sky/20 shadow-soft flex flex-col justify-between gap-6 border p-6 sm:flex-row sm:items-center sm:p-8"
        >
          <div className="flex flex-col gap-2">
            <h2 id="dashboard-map-heading" className="text-ink font-serif text-2xl">
              Plan a trip &amp; explore the city map
            </h2>
            <p className="text-ink/80 max-w-[var(--container-prose)] text-[0.9375rem]">
              Start a day-by-day itinerary or explore destinations on the interactive map, filter by
              category, and browse curated points of interest in every city.
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-3">
            <ButtonLink href="/plan" variant="primary" size="lg">
              Plan a trip
            </ButtonLink>
            <ButtonLink href="/destinations" variant="secondary" size="lg">
              Explore city map
            </ButtonLink>
          </div>
        </section>

        <div className="grid gap-6 md:grid-cols-2">
          <section className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col justify-between border p-6">
            <div>
              <h2 className="text-ink text-lg font-semibold">Your travel profile</h2>
              <p className="text-ink/75 mt-1 text-sm">
                Questionnaire v{profile.questionnaire_version} · Revision {profile.profile_revision}
              </p>
              {topInterests.length > 0 && (
                <ul className="mt-4 flex flex-wrap gap-2" aria-label="Top interests">
                  {topInterests.map(([key, score]) => (
                    <li
                      key={key}
                      className="rounded-control border-sky bg-sky/30 text-ink border px-3 py-1.5 text-sm font-semibold"
                    >
                      {INTEREST_NAMES[key]} · {Math.round(score * 100)}%
                    </li>
                  ))}
                </ul>
              )}
              <p className="text-ink/75 mt-4 text-sm">
                {profile.destination_picks_completed
                  ? "Destination ratings saved"
                  : "Destinations not rated yet"}{" "}
                ·{" "}
                {placeTagsCount > 0
                  ? `${placeTagsCount} place ${placeTagsCount === 1 ? "tag" : "tags"} saved`
                  : "No place tags saved yet"}
              </p>
            </div>
            <div className="mt-6 flex flex-wrap gap-3">
              <ButtonLink href="/profile" variant="primary" size="md">
                View full profile
              </ButtonLink>
            </div>
          </section>

          <section className="rounded-card border-ink/12 bg-ivory shadow-soft flex flex-col justify-between border p-6">
            <div>
              <h2 className="text-ink text-lg font-semibold">Personalize your tastes</h2>
              <p className="text-ink/80 mt-2 text-[0.9375rem]">
                Rate destinations, pick the kinds of places you enjoy, or retake the travel
                questionnaire anytime.
              </p>
            </div>
            <div className="mt-6 flex flex-wrap gap-3">
              <ButtonLink href={EDIT_DESTINATION_PICKS_HREF} variant="secondary" size="md">
                {profile.destination_picks_completed
                  ? "See and re-rate destinations"
                  : "Rate destinations"}
              </ButtonLink>
              <ButtonLink href={PLACE_TAGS_PATH} variant="secondary" size="md">
                {placeTagsCount > 0 ? "Edit place tags" : "Add place tags"}
              </ButtonLink>
              <ButtonLink
                href="/onboarding?mode=edit&next=%2Fdashboard"
                variant="secondary"
                size="md"
              >
                Retake questionnaire
              </ButtonLink>
            </div>
          </section>
        </div>

        {profile.is_admin === true && (
          <section
            aria-labelledby="dashboard-admin-heading"
            className="rounded-card border-lagoon/30 bg-ivory shadow-soft flex flex-col justify-between gap-4 border p-6 sm:flex-row sm:items-center"
          >
            <div className="flex flex-col gap-1">
              <h2 id="dashboard-admin-heading" className="text-ink text-lg font-semibold">
                Admin panel
              </h2>
              <p className="text-ink/80 text-sm">
                Manage user roles, inspect traveler profiles, and review destination scores and
                costs.
              </p>
            </div>
            <div className="shrink-0">
              <ButtonLink href="/admin" variant="secondary" size="md">
                Open admin dashboard
              </ButtonLink>
            </div>
          </section>
        )}
      </div>
    </Container>
  );
}
