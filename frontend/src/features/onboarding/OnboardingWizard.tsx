"use client";

import { useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { cn } from "@/lib/cn";
import {
  fetchPublicQuestionnaire,
  fetchUserProfile,
  getAccessToken,
  ProfileApiError,
  submitUserProfile,
} from "@/lib/profile/api";
import {
  clearOnboardingDraft,
  readOnboardingDraft,
  writeOnboardingDraft,
} from "@/lib/profile/draft-storage";
import { destinationPicksHref } from "@/lib/profile/destination-picks";
import { placeTagsHref } from "@/lib/profile/place-tags";
import { useSession } from "@/lib/session/SessionProvider";
import { createClient } from "@/lib/supabase/client";
import type { PublicQuestionnaire, UserProfile } from "@/types/profile";

import { ProfileSummary } from "./ProfileSummary";

type OnboardingWizardProps = {
  /** Safe same-site path to continue to after completing onboarding. */
  next: string | null;
  /** When true, opens the 30-step wizard even if a completed profile already exists. */
  editMode: boolean;
  /** Offer the place tag picker above the summary, as the step after the destination picks. */
  offerPlaceTags?: boolean;
};

type LoadState = "loading" | "ready" | "error";

export function OnboardingWizard({
  next,
  editMode,
  offerPlaceTags: offerFromUrl = false,
}: OnboardingWizardProps) {
  const router = useRouter();
  const session = useSession();

  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [questionnaire, setQuestionnaire] = useState<PublicQuestionnaire | null>(null);
  const [savedProfile, setSavedProfile] = useState<UserProfile | null>(null);
  const [isEditing, setIsEditing] = useState(editMode);

  const [stepIndex, setStepIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  // The place tag offer follows the destination picks; "Skip for now" hides it for this visit.
  const [offerSkipped, setOfferSkipped] = useState(false);
  const offerPlaceTags = offerFromUrl && !offerSkipped;
  // The questionnaire is saved and the destination picks are opening.
  const [leaving, setLeaving] = useState(false);
  const submittingRef = useRef(false);

  const userId = session.user?.id ?? null;
  const continueTarget = next && next !== "/onboarding" ? next : "/dashboard";

  // Next.js keeps this page's state after navigating away: every visit starts from the saved
  // profile.
  useLayoutEffect(() => {
    return () => {
      setLeaving(false);
      setOfferSkipped(false);
      setLoadState("loading");
    };
  }, []);

  useEffect(() => {
    if (session.status === "signed-out") {
      const returnPath = next ? `/onboarding?next=${encodeURIComponent(next)}` : "/onboarding";
      router.replace(withNext("/login", returnPath));
    }
  }, [session.status, next, router]);

  useEffect(() => {
    if (session.status !== "signed-in" || !userId) return;
    let cancelled = false;

    async function run() {
      try {
        const token = await getAccessToken();
        if (cancelled) return;
        if (!token) {
          router.replace(withNext("/login", "/onboarding"));
          return;
        }

        const [qData, profileData] = await Promise.all([
          fetchPublicQuestionnaire(token),
          fetchUserProfile(token),
        ]);
        if (cancelled) return;

        setQuestionnaire(qData);

        // A finished questionnaire without destination picks continues with the picks (VOY-145).
        if (
          profileData.onboarding_completed &&
          !editMode &&
          !profileData.destination_picks_completed
        ) {
          router.replace(destinationPicksHref(continueTarget));
          return;
        }

        if (profileData.onboarding_completed && !editMode) {
          setSavedProfile(profileData);
          setIsEditing(false);
        } else {
          setSavedProfile(profileData.onboarding_completed ? profileData : null);
          setIsEditing(true);
          const draft = readOnboardingDraft(userId!, qData.questionnaire_version);
          if (draft) {
            const maxIndex = Math.max(0, qData.questions.length - 1);
            setAnswers(draft.answers);
            setStepIndex(Math.min(draft.stepIndex, maxIndex));
          }
        }
        setLoadError(null);
        setLoadState("ready");
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ProfileApiError && error.status === 401) {
          router.replace(withNext("/login", "/onboarding"));
          return;
        }
        setLoadError(
          error instanceof Error
            ? error.message
            : "Could not load the travel questionnaire. Please try again.",
        );
        setLoadState("error");
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, userId, editMode, reloadKey, router, continueTarget]);

  function handleRetryLoad() {
    setLoadState("loading");
    setLoadError(null);
    setReloadKey((prev) => prev + 1);
  }

  // Persist in-progress draft scoped strictly to this authenticated user.
  useEffect(() => {
    if (!userId || !questionnaire || !isEditing) return;
    if (Object.keys(answers).length === 0 && stepIndex === 0) return;
    writeOnboardingDraft(userId, questionnaire.questionnaire_version, { answers, stepIndex });
  }, [userId, questionnaire, isEditing, answers, stepIndex]);

  function handleSelectOption(questionId: string, optionId: string) {
    setSubmitError(null);
    setAnswers((prev) => ({ ...prev, [questionId]: optionId }));
  }

  function handleBack() {
    setSubmitError(null);
    setStepIndex((prev) => Math.max(0, prev - 1));
  }

  async function handleContinue() {
    if (!questionnaire || !userId) return;
    const currentQuestion = questionnaire.questions[stepIndex];
    if (!currentQuestion || !answers[currentQuestion.id]) return;

    const isLastStep = stepIndex === questionnaire.questions.length - 1;
    if (!isLastStep) {
      setSubmitError(null);
      setStepIndex((prev) => prev + 1);
      return;
    }

    if (submittingRef.current) return;
    submittingRef.current = true;
    setSubmitting(true);
    setSubmitError(null);

    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", "/onboarding"));
        return;
      }

      const updatedProfile = await submitUserProfile(token, {
        questionnaire_version: questionnaire.questionnaire_version,
        answers,
      });

      clearOnboardingDraft(userId, questionnaire.questionnaire_version);

      // Keep Supabase session metadata aligned with the persisted Postgres completion flag.
      try {
        await createClient().auth.updateUser({
          data: { onboarding_completed: true },
        });
      } catch {
        // The authoritative completion state is already saved in PostgreSQL.
      }

      if (!updatedProfile.destination_picks_completed) {
        setLeaving(true);
        router.push(destinationPicksHref(continueTarget));
        return;
      }
      setSavedProfile(updatedProfile);
      setIsEditing(false);
    } catch (error) {
      setSubmitError(
        error instanceof Error
          ? error.message
          : "Could not save your travel preferences. Please try again.",
      );
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  function handleStartRetake() {
    setSubmitError(null);
    setAnswers({});
    setStepIndex(0);
    setIsEditing(true);
  }

  if (
    leaving ||
    session.status === "loading" ||
    (session.status === "signed-in" && loadState === "loading")
  ) {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto max-w-2xl border p-8">
          <p role="status" className="text-ink/75 text-base">
            {leaving
              ? "Preferences saved. Opening your destination picks…"
              : "Loading your travel preferences questionnaire…"}
          </p>
        </div>
      </Container>
    );
  }

  if (session.status === "signed-out") {
    return null;
  }

  if (loadState === "error" || !questionnaire) {
    return (
      <Container className="py-12 sm:py-16">
        <div className="rounded-card border-ink/12 bg-ivory shadow-soft mx-auto flex max-w-2xl flex-col gap-5 border p-8">
          <StatusMessage tone="error">
            {loadError ?? "The questionnaire could not be loaded."}
          </StatusMessage>
          <div>
            <Button variant="primary" onClick={handleRetryLoad}>
              Try again
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  if (!isEditing && savedProfile?.onboarding_completed) {
    const continueLabel = continueTarget === "/dashboard" ? "Continue to dashboard" : "Continue";

    return (
      <Container className="py-12 sm:py-16">
        <div className="mx-auto flex max-w-4xl flex-col gap-8">
          {offerPlaceTags && (
            <section
              aria-labelledby="place-tags-offer-heading"
              className="rounded-card border-sky bg-sky/25 flex flex-col gap-4 border p-6 sm:p-8"
            >
              <div className="flex flex-col gap-1.5">
                <h2 id="place-tags-offer-heading" className="text-ink text-xl font-semibold">
                  Next, pick the kinds of places you enjoy
                </h2>
                <p className="text-ink/80 max-w-[var(--container-prose)] text-[0.9375rem]">
                  Voyage will use your place tags to personalise the places it suggests. You can
                  also do this later from your account.
                </p>
              </div>
              <div className="flex flex-wrap gap-3">
                <ButtonLink href={placeTagsHref(continueTarget)} size="lg">
                  Pick place tags
                </ButtonLink>
                <Button variant="secondary" size="lg" onClick={() => setOfferSkipped(true)}>
                  Skip for now
                </Button>
              </div>
            </section>
          )}
          <ProfileSummary
            profile={savedProfile}
            primaryHref={continueTarget}
            primaryLabel={continueLabel}
            onEdit={handleStartRetake}
          />
        </div>
      </Container>
    );
  }

  const currentQuestion = questionnaire.questions[stepIndex];
  const selectedOptionId = currentQuestion ? answers[currentQuestion.id] : undefined;
  const totalQuestions = questionnaire.total_questions;
  const progressPercent = Math.round(((stepIndex + 1) / totalQuestions) * 100);
  const isFirstStep = stepIndex === 0;
  const isLastStep = stepIndex === questionnaire.questions.length - 1;

  return (
    <Container className="py-10 sm:py-14">
      <div className="mx-auto flex max-w-2xl flex-col gap-6">
        <header className="flex flex-col gap-2">
          <p className="text-lagoon text-sm font-semibold">
            Question {stepIndex + 1} of {totalQuestions}
          </p>
          <div
            role="progressbar"
            aria-label="Questionnaire progress"
            aria-valuenow={stepIndex + 1}
            aria-valuemin={1}
            aria-valuemax={totalQuestions}
            className="bg-sky/35 h-2 w-full overflow-hidden rounded-full"
          >
            <div
              className="bg-lagoon h-full rounded-full transition-[width] duration-150 ease-out motion-reduce:transition-none"
              style={{ width: `${progressPercent}%` }}
            />
          </div>
          {isFirstStep && (
            <div className="mt-2 flex flex-col gap-1">
              <h1 className="text-ink font-serif text-[1.75rem] leading-tight sm:text-[2rem]">
                {questionnaire.title}
              </h1>
              <p className="text-ink/75 text-[0.9375rem]">{questionnaire.description}</p>
            </div>
          )}
        </header>

        {submitError && <StatusMessage tone="error">{submitError}</StatusMessage>}

        {currentQuestion && (
          <div className="rounded-card border-ink/12 bg-ivory shadow-soft border p-6 sm:p-8">
            {/* A <legend> is not a flex item of its fieldset, so `gap` never reaches it: space it with a margin. */}
            <fieldset>
              <legend className="text-ink mb-6 text-lg leading-snug font-semibold sm:text-[1.25rem]">
                {currentQuestion.prompt}
              </legend>

              <div
                role="radiogroup"
                aria-label={currentQuestion.prompt}
                className="flex flex-col gap-3"
              >
                {currentQuestion.options.map((option) => {
                  const selected = selectedOptionId === option.id;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      disabled={submitting}
                      onClick={() => handleSelectOption(currentQuestion.id, option.id)}
                      className={cn(
                        "rounded-control text-ink focus-visible:outline-ink flex min-h-12 w-full items-center gap-3 border px-4 py-3 text-left text-[0.9375rem] transition-[background-color,border-color] duration-150 ease-out focus-visible:outline-2 focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-60 motion-reduce:transition-none",
                        selected
                          ? "border-lagoon bg-sky/35 font-semibold"
                          : "border-ink/18 bg-ivory hover:border-lagoon/60 hover:bg-sky/15",
                      )}
                    >
                      <span
                        aria-hidden="true"
                        className={cn(
                          "flex size-5 shrink-0 items-center justify-center rounded-full border-2",
                          selected ? "border-lagoon bg-lagoon" : "border-ink/40 bg-ivory",
                        )}
                      >
                        {selected && <span className="bg-ivory size-2 rounded-full" />}
                      </span>
                      <span>{option.label}</span>
                    </button>
                  );
                })}
              </div>
            </fieldset>

            <div className="border-ink/10 mt-8 flex items-center justify-between gap-4 border-t pt-6">
              <Button
                variant="secondary"
                size="md"
                onClick={handleBack}
                disabled={isFirstStep || submitting}
              >
                Back
              </Button>
              <Button
                variant="primary"
                size="lg"
                onClick={() => void handleContinue()}
                disabled={!selectedOptionId || submitting}
              >
                {submitting ? "Saving preferences…" : isLastStep ? "Save preferences" : "Continue"}
              </Button>
            </div>
          </div>
        )}
      </div>
    </Container>
  );
}
