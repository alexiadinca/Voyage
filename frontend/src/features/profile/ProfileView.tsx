"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { EDIT_DESTINATION_PICKS_HREF } from "@/lib/profile/destination-picks";
import { fetchPlaceTags, PLACE_TAGS_PATH } from "@/lib/profile/place-tags";
import { useSession } from "@/lib/session/SessionProvider";
import type { InterestScores, TravelPreferences, UserProfile } from "@/types/profile";

import {
  InterestScoresCard,
  ProfileSummary,
  strongestInterests,
  TravelStyleCard,
} from "../onboarding/ProfileSummary";
import { AccountDetails } from "./AccountDetails";
import { AccountSection } from "./AccountSection";
import { SavedItineraries } from "./SavedItineraries";

type ProfileState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; profile: UserProfile };

/**
 * The account page. Open to every signed-in traveler: account details are always editable,
 * and the travel profile shows a blurred preview with a reminder until the quiz is saved.
 */
export function ProfileView() {
  const router = useRouter();
  const session = useSession();

  const [profileState, setProfileState] = useState<ProfileState>({ status: "loading" });
  const [placeTagLabels, setPlaceTagLabels] = useState<Record<string, string>>({});
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/profile"));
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
          router.replace(withNext("/login", "/profile"));
          return;
        }
        const [profile, tagSet] = await Promise.all([
          fetchUserProfile(token),
          fetchPlaceTags(token).catch(() => null),
        ]);
        if (cancelled) return;
        if (tagSet?.groups) {
          const labels: Record<string, string> = {};
          for (const group of tagSet.groups) {
            for (const tag of group.tags) {
              labels[tag.id] = tag.label;
            }
          }
          setPlaceTagLabels(labels);
        }
        setProfileState({ status: "ready", profile });
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ProfileApiError && err.status === 401) {
          router.replace(withNext("/login", "/profile"));
          return;
        }
        setProfileState({
          status: "error",
          message: err instanceof Error ? err.message : "Your travel profile could not be loaded.",
        });
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, reloadKey, router]);

  function handleRetry() {
    setProfileState({ status: "loading" });
    setReloadKey((prev) => prev + 1);
  }

  if (session.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading your account…
        </p>
      </Container>
    );
  }

  if (session.status === "signed-out" || !session.user) return null;

  const { user } = session;
  const quizCompleted =
    profileState.status === "ready" && profileState.profile.onboarding_completed;

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-4xl flex-col gap-8">
        <header className="flex flex-col gap-2">
          <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
            Your account
          </h1>
          {user.email && (
            <p className="text-ink/75 text-base">
              Signed in as <span className="text-ink font-semibold">{user.email}</span>
            </p>
          )}
        </header>

        <div className="border-ink/12 border-y">
          <TravelProfileSection
            state={profileState}
            placeTagLabels={placeTagLabels}
            onRetry={handleRetry}
          />

          <ModifyPreferencesSection state={profileState} />

          {quizCompleted && <SavedItineraries />}

          <AccountSection title="Account details" summary="Name, email and password">
            <AccountDetails user={user} />
          </AccountSection>
        </div>
      </div>
    </Container>
  );
}

function PreferenceRow({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="grid items-center gap-4 p-6 sm:p-8 md:grid-cols-[15rem_1fr] md:gap-10">
      <div className="flex flex-col gap-1">
        <h3 className="text-ink text-lg font-semibold">{title}</h3>
        <p className="text-ink/75 text-sm">{description}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </div>
  );
}

function ModifyPreferencesSection({ state }: { state: ProfileState }) {
  const profile = state.status === "ready" ? state.profile : null;
  const quizCompleted = Boolean(profile?.onboarding_completed);

  return (
    <AccountSection
      title="Modify preferences"
      summary="Retake questionnaire, rate destinations and manage place tags"
    >
      <div className="rounded-card border-ink/12 bg-ivory shadow-soft divide-ink/10 divide-y border">
        <PreferenceRow
          title="Travel questionnaire"
          description="Update your answers to recalculate your interest scores and travel style."
        >
          <ButtonLink
            href={
              quizCompleted
                ? "/onboarding?mode=edit&next=%2Fprofile"
                : "/onboarding?next=%2Fprofile"
            }
            variant="secondary"
          >
            Retake questionnaire
          </ButtonLink>
        </PreferenceRow>
        <PreferenceRow
          title="Destination ratings"
          description="Pick your favourite destinations and the ones that appeal to you least."
        >
          <RateDestinationsAction state={state} />
        </PreferenceRow>
        <PreferenceRow
          title="Place tags"
          description="Choose the types of venues, cuisines and sights you enjoy most."
        >
          <PlaceTagsAction state={state} />
        </PreferenceRow>
      </div>
    </AccountSection>
  );
}

/** Opens the place tag picker. Stays disabled until the quiz is saved. */
function PlaceTagsAction({ state }: { state: ProfileState }) {
  const profile = state.status === "ready" ? state.profile : null;
  const count = profile?.place_tags?.length ?? 0;
  const label = count > 0 ? "Edit place tags" : "Add place tags";

  if (!profile?.onboarding_completed) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="secondary"
          disabled
          aria-describedby={profile ? "place-tags-hint" : undefined}
        >
          {label}
        </Button>
        {profile && (
          <p id="place-tags-hint" className="text-ink/75 text-sm">
            Take the travel quiz first to add place tags.
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <ButtonLink href={PLACE_TAGS_PATH} variant="secondary">
        {label}
      </ButtonLink>
      {count > 0 && (
        <p className="text-ink/75 text-sm">
          {count} {count === 1 ? "tag" : "tags"} saved
        </p>
      )}
    </div>
  );
}

/** Opens the destination rating page. Stays disabled until the quiz is saved. */
function RateDestinationsAction({ state }: { state: ProfileState }) {
  const profile = state.status === "ready" ? state.profile : null;
  const label = profile?.destination_picks_completed
    ? "See and re-rate destinations"
    : "Rate destinations";

  if (profile?.onboarding_completed) {
    return (
      <div>
        <ButtonLink href={EDIT_DESTINATION_PICKS_HREF} variant="secondary">
          {label}
        </ButtonLink>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button
        variant="secondary"
        disabled
        aria-describedby={profile ? "rate-destinations-hint" : undefined}
      >
        {label}
      </Button>
      {profile && (
        <p id="rate-destinations-hint" className="text-ink/75 text-sm">
          Take the travel quiz first to rate destinations.
        </p>
      )}
    </div>
  );
}

function TravelProfileSection({
  state,
  placeTagLabels,
  onRetry,
}: {
  state: ProfileState;
  placeTagLabels: Record<string, string>;
  onRetry: () => void;
}) {
  if (state.status === "ready" && state.profile.onboarding_completed) {
    const strongest = state.profile.interest_scores
      ? strongestInterests(state.profile.interest_scores)
      : [];
    return (
      <AccountSection
        key="ready"
        title="Your travel profile"
        summary={
          strongest.length > 0
            ? `Strongest interests: ${strongest.join(", ")}`
            : "Interest scores and travel style from your quiz answers"
        }
      >
        <ProfileSummary
          profile={state.profile}
          placeTagLabels={placeTagLabels}
          variant="embedded"
          primaryHref="/dashboard"
          primaryLabel="Back to dashboard"
        />
      </AccountSection>
    );
  }

  // Until the quiz is saved there is nothing to expand: the locked preview stays in view.
  return (
    <AccountSection
      key="locked"
      title="Your travel profile"
      collapsible={false}
      summary={state.status === "ready" ? "Locked until you take the travel quiz" : undefined}
    >
      {state.status === "loading" && (
        <p role="status" className="text-ink/75 text-[0.9375rem]">
          Loading your travel profile…
        </p>
      )}

      {state.status === "error" && (
        <div className="flex flex-col items-start gap-4">
          <StatusMessage tone="error" className="w-full">
            {state.message}
          </StatusMessage>
          <Button variant="primary" onClick={onRetry}>
            Try again
          </Button>
        </div>
      )}

      {state.status === "ready" && <QuizReminder />}
    </AccountSection>
  );
}

// Placeholder numbers behind the blur. They only hint at the shape of a real profile.
const PREVIEW_SCORES: InterestScores = {
  culture: 0.82,
  nature: 0.64,
  adventure: 0.41,
  relaxation: 0.7,
  gastronomy: 0.88,
  nightlife: 0.23,
  beach: 0.56,
  winter_sports: 0.12,
};

const PREVIEW_PREFERENCES: TravelPreferences = {
  travel_pace: "balanced",
  climate_preference: "mild",
  crowd_tolerance: "medium",
  comfort_preference: "standard",
};

/** Blurred sample statistics with a prompt to take the quiz on top. */
function QuizReminder() {
  return (
    <div className="relative">
      <div
        aria-hidden="true"
        inert
        className="pointer-events-none grid gap-6 opacity-60 blur-[6px] select-none lg:grid-cols-2"
      >
        <InterestScoresCard scores={PREVIEW_SCORES} headingAs="h3" />
        <TravelStyleCard preferences={PREVIEW_PREFERENCES} headingAs="h3" />
      </div>

      <div className="absolute inset-0 flex items-center justify-center p-4">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft flex max-w-md flex-col gap-4 border p-6 text-center sm:p-8">
          <h3 className="text-ink text-xl leading-snug font-semibold">
            Take the quiz to fill in your travel profile
          </h3>
          <p className="text-ink/80 text-[0.9375rem]">
            Answer 20 short questions about how you like to travel. Your interest scores and travel
            style appear here, and Voyage uses them to suggest destinations.
          </p>
          <div className="flex justify-center">
            <ButtonLink href="/onboarding?next=%2Fprofile" variant="primary" size="lg">
              Take the travel quiz
            </ButtonLink>
          </div>
        </div>
      </div>
    </div>
  );
}
