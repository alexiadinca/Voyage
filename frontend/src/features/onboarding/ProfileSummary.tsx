"use client";

import { Button, ButtonLink } from "@/components/ui/Button";
import type { InterestKey, InterestScores, TravelPreferences, UserProfile } from "@/types/profile";

const INTEREST_LABELS: { key: InterestKey; label: string }[] = [
  { key: "culture", label: "Culture" },
  { key: "nature", label: "Nature" },
  { key: "adventure", label: "Adventure" },
  { key: "relaxation", label: "Relaxation" },
  { key: "gastronomy", label: "Gastronomy" },
  { key: "nightlife", label: "Nightlife" },
  { key: "beach", label: "Beach" },
  { key: "winter_sports", label: "Winter sports" },
];

const PREFERENCE_LABELS: {
  key: keyof TravelPreferences;
  label: string;
  values: Record<string, string>;
}[] = [
  {
    key: "travel_pace",
    label: "Travel pace",
    values: { relaxed: "Relaxed", balanced: "Balanced", active: "Active" },
  },
  {
    key: "preferred_environment",
    label: "Preferred environment",
    values: { urban: "Urban", nature: "Nature", mixed: "Mixed" },
  },
  {
    key: "climate_preference",
    label: "Climate preference",
    values: {
      cold: "Cold and snowy",
      cool: "Cool and crisp",
      mild: "Mild and temperate",
      warm: "Warm and sunny",
      no_preference: "No particular preference",
    },
  },
  {
    key: "crowd_tolerance",
    label: "Crowd tolerance",
    values: { low: "Low", medium: "Medium", high: "High" },
  },
  {
    key: "planning_style",
    label: "Planning style",
    values: {
      structured: "Structured",
      flexible: "Flexible",
      spontaneous: "Spontaneous",
    },
  },
  {
    key: "comfort_preference",
    label: "Accommodation style",
    values: { economy: "Economy", standard: "Standard", premium: "Premium" },
  },
];

type CardHeading = "h2" | "h3";

/** Card listing each interest score as a labeled bar. */
export function InterestScoresCard({
  scores,
  headingAs: Heading = "h2",
}: {
  scores: InterestScores;
  headingAs?: CardHeading;
}) {
  return (
    <div className="rounded-card border-ink/12 bg-ivory shadow-soft border p-6">
      <Heading className="text-ink text-lg font-semibold">Interest scores</Heading>
      <p className="text-ink/75 mt-1 text-sm">
        Each interest is measured independently from 0% to 100% based on your answers.
      </p>
      <ul className="mt-5 flex flex-col gap-4">
        {INTEREST_LABELS.map(({ key, label }) => {
          const percent = Math.round(scores[key] * 100);
          return (
            <li key={key} className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-4 text-[0.9375rem]">
                <span className="text-ink font-medium">{label}</span>
                <span className="text-ink font-semibold tabular-nums">{percent}%</span>
              </div>
              <div
                role="progressbar"
                aria-label={label}
                aria-valuenow={percent}
                aria-valuemin={0}
                aria-valuemax={100}
                className="bg-sky/30 h-2.5 w-full overflow-hidden rounded-full"
              >
                <div
                  className="bg-lagoon h-full rounded-full transition-[width] duration-200 ease-out motion-reduce:transition-none"
                  style={{ width: `${percent}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Card listing the practical travel-style preferences. */
export function TravelStyleCard({
  preferences,
  headingAs: Heading = "h2",
}: {
  preferences: TravelPreferences;
  headingAs?: CardHeading;
}) {
  return (
    <div className="rounded-card border-ink/12 bg-ivory shadow-soft border p-6">
      <Heading className="text-ink text-lg font-semibold">Travel style preferences</Heading>
      <p className="text-ink/75 mt-1 text-sm">
        Practical preferences used alongside your trip dates and budget.
      </p>
      <dl className="mt-5 grid gap-3 sm:grid-cols-2">
        {PREFERENCE_LABELS.map(({ key, label, values }) => (
          <div key={key} className="rounded-control border-ink/10 bg-sky/15 border px-4 py-3">
            <dt className="text-ink/70 text-xs font-semibold tracking-wide uppercase">{label}</dt>
            <dd className="text-ink mt-1 text-[0.9375rem] font-semibold">
              {values[preferences[key]] ?? preferences[key]}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

type ProfileSummaryProps = {
  profile: UserProfile;
  title?: string;
  subtitle?: string;
  primaryHref?: string;
  primaryLabel?: string;
  onEdit?: () => void;
  editHref?: string;
  /**
   * "page" renders its own h1 title. "embedded" drops the title, for when a surrounding
   * section already names it (the account page).
   */
  variant?: "page" | "embedded";
};

/** Labels of up to three interests scoring 60% or more, strongest first. */
export function strongestInterests(scores: InterestScores): string[] {
  return [...INTEREST_LABELS]
    .sort((a, b) => scores[b.key] - scores[a.key])
    .filter((item) => scores[item.key] >= 0.6)
    .slice(0, 3)
    .map((item) => item.label);
}

export function ProfileSummary({
  profile,
  title = "Your travel preferences",
  subtitle = "These independent scores and preferences shape your future destination recommendations.",
  primaryHref = "/dashboard",
  primaryLabel = "Continue to dashboard",
  onEdit,
  editHref,
  variant = "page",
}: ProfileSummaryProps) {
  const scores = profile.interest_scores;
  const prefs = profile.travel_preferences;

  if (!scores || !prefs) return null;

  const strongest = strongestInterests(scores);
  const embedded = variant === "embedded";
  const cardHeading: CardHeading = embedded ? "h3" : "h2";

  return (
    <section
      aria-labelledby={embedded ? undefined : "profile-summary-heading"}
      className="flex flex-col gap-8"
    >
      <header className="flex flex-col gap-3">
        <div className="text-ink/70 flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-control bg-sage/60 text-ink px-3 py-1 font-semibold">
            Profile saved
          </span>
          {profile.questionnaire_version !== null && (
            <span>
              Questionnaire v{profile.questionnaire_version} · Revision {profile.profile_revision}
            </span>
          )}
        </div>
        {!embedded && (
          <h1
            id="profile-summary-heading"
            className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.25rem]"
          >
            {title}
          </h1>
        )}
        <p className="text-ink/80 max-w-[var(--container-prose)] text-base">{subtitle}</p>
      </header>

      {/* Embedded, the surrounding section header already lists the strongest interests. */}
      {!embedded && strongest.length > 0 && (
        <div className="flex flex-wrap items-center gap-2" aria-label="Strongest interests">
          <span className="text-ink/75 text-sm font-semibold">Strongest interests:</span>
          {strongest.map((label) => (
            <span
              key={label}
              className="rounded-control border-sky bg-sky/35 text-ink border px-3 py-1 text-sm font-semibold"
            >
              {label}
            </span>
          ))}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <InterestScoresCard scores={scores} headingAs={cardHeading} />
        <TravelStyleCard preferences={prefs} headingAs={cardHeading} />
      </div>

      <p className="text-ink/70 text-sm">
        These results reflect your stated travel preferences for planning purposes and are not a
        psychological or personality assessment. You can update your answers at any time.
      </p>

      <div className="flex flex-wrap items-center gap-3">
        <ButtonLink href={primaryHref} variant="primary" size="lg">
          {primaryLabel}
        </ButtonLink>
        {onEdit && (
          <Button variant="secondary" size="lg" onClick={onEdit}>
            Edit answers
          </Button>
        )}
        {!onEdit && editHref && (
          <ButtonLink href={editHref} variant="secondary" size="lg">
            Edit preferences
          </ButtonLink>
        )}
      </div>
    </section>
  );
}
