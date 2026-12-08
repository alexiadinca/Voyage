"use client";

import { useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { withNext } from "@/lib/auth/redirect";
import { cn } from "@/lib/cn";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import {
  fetchPlaceTags,
  PLACE_TAGS_PATH,
  placeTagsHref,
  placeTagsOnboardingHref,
  savePlaceTags,
} from "@/lib/profile/place-tags";
import { useSession } from "@/lib/session/SessionProvider";
import type { PlaceTagGroup, PlaceTags } from "@/types/place-tags";

type PlaceTagsPickerProps = {
  /** Safe same-site path to continue to. Defaults to the account page (or city map during onboarding). */
  next: string | null;
  /** True when visited as the final step of initial onboarding. */
  onboarding?: boolean;
};

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; tagSet: PlaceTags };

/** Page where the traveler picks the kinds of places they enjoy. */
export function PlaceTagsPicker({ next, onboarding = false }: PlaceTagsPickerProps) {
  const router = useRouter();
  const session = useSession();

  const [loadState, setLoadState] = useState<LoadState>({ status: "loading" });
  const [reloadKey, setReloadKey] = useState(0);
  const [selected, setSelected] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const savingRef = useRef(false);
  const visitRef = useRef(0);

  const exitHref = next ?? (onboarding ? "/destinations" : "/profile");
  const returnPath = onboarding
    ? placeTagsOnboardingHref(exitHref)
    : next
      ? placeTagsHref(next)
      : PLACE_TAGS_PATH;
  const loginHref = withNext("/login", returnPath);

  // Next.js keeps this page's state after navigating away: every visit starts from the saved tags.
  useLayoutEffect(() => {
    return () => {
      visitRef.current += 1;
      setLoadState({ status: "loading" });
      setSelected([]);
      setSaved(false);
      setSaveError(null);
    };
  }, []);

  useEffect(() => {
    if (session.status === "signed-out") router.replace(loginHref);
  }, [session.status, loginHref, router]);

  useEffect(() => {
    if (session.status !== "signed-in") return;
    let cancelled = false;

    async function run() {
      try {
        const token = await getAccessToken();
        if (cancelled) return;
        if (!token) {
          router.replace(loginHref);
          return;
        }
        const tagSet = await fetchPlaceTags(token);
        if (cancelled) return;
        setSelected(tagSet.selected);
        setSaved(false);
        setSaveError(null);
        setLoadState({ status: "ready", tagSet });
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ProfileApiError && err.status === 401) {
          router.replace(loginHref);
          return;
        }
        setLoadState({
          status: "error",
          message: err instanceof Error ? err.message : "The place tags could not be loaded.",
        });
      }
    }

    void run();
    return () => {
      cancelled = true;
    };
  }, [session.status, reloadKey, loginHref, router]);

  function handleRetry() {
    setLoadState({ status: "loading" });
    setReloadKey((prev) => prev + 1);
  }

  function handleToggle(tagId: string) {
    setSaved(false);
    setSaveError(null);
    setSelected((prev) =>
      prev.includes(tagId) ? prev.filter((id) => id !== tagId) : [...prev, tagId],
    );
  }

  async function handleSave(version: number) {
    if (savingRef.current) return;
    savingRef.current = true;
    const visit = visitRef.current;
    setSaving(true);
    setSaved(false);
    setSaveError(null);
    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(loginHref);
        return;
      }
      const tagSet = await savePlaceTags(token, { version, tags: selected });
      if (visit !== visitRef.current) return;
      setSelected(tagSet.selected);
      setLoadState({ status: "ready", tagSet });
      if (onboarding || (next && next !== "/profile")) {
        router.push(exitHref);
        return;
      }
      setSaved(true);
    } catch (err) {
      if (visit !== visitRef.current) return;
      if (err instanceof ProfileApiError && err.status === 401) {
        router.replace(loginHref);
        return;
      }
      setSaveError(err instanceof Error ? err.message : "Your place tags could not be saved.");
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  if (session.status === "signed-out") return null;

  if (session.status === "loading" || loadState.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading place tags…
        </p>
      </Container>
    );
  }

  if (loadState.status === "error") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="mx-auto flex max-w-2xl flex-col items-start gap-4">
          <StatusMessage tone="error" className="w-full">
            {loadState.message}
          </StatusMessage>
          <Button onClick={handleRetry}>Try again</Button>
        </div>
      </Container>
    );
  }

  const { tagSet } = loadState;
  const { limits } = tagSet;
  const total = selected.length;
  const totalFull = total >= limits.max_total;
  const tooFew = total < limits.min_total;

  return (
    <Container className="py-12 sm:py-16">
      <div className="mx-auto flex max-w-4xl flex-col gap-8">
        <header className="flex flex-col gap-3">
          <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight sm:text-[2.5rem]">
            Which places do you enjoy?
          </h1>
          <p className="text-ink/80 max-w-[var(--container-prose)] text-base">
            Voyage will use your tags to personalise the places it suggests. Pick {limits.min_total}{" "}
            to {limits.max_total}, with up to {limits.max_per_group} in each group. You can change
            them at any time.
          </p>
        </header>

        {!tagSet.onboarding_completed ? (
          <div className="flex flex-col items-start gap-4">
            <StatusMessage tone="info" className="w-full">
              Take the travel quiz first, then come back to pick your place tags.
            </StatusMessage>
            <ButtonLink href={`/onboarding?next=${encodeURIComponent(PLACE_TAGS_PATH)}`} size="lg">
              Take the travel quiz
            </ButtonLink>
          </div>
        ) : (
          <>
            <div className="border-ink/12 divide-ink/12 divide-y border-y">
              {tagSet.groups.map((group) => (
                <TagGroup
                  key={group.id}
                  group={group}
                  selected={selected}
                  maxPerGroup={limits.max_per_group}
                  totalFull={totalFull}
                  disabled={saving}
                  onToggle={handleToggle}
                />
              ))}
            </div>

            <div className="rounded-card border-ink/12 bg-ivory shadow-float sticky bottom-4 flex flex-col gap-4 border p-4 sm:p-5">
              {saveError && <StatusMessage tone="error">{saveError}</StatusMessage>}
              {saved && <StatusMessage tone="success">Your place tags are saved.</StatusMessage>}
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div aria-live="polite" className="flex flex-col">
                  <p className="text-ink font-semibold tabular-nums">
                    {total} of {limits.max_total} selected
                  </p>
                  {tooFew && (
                    <p id="place-tags-minimum" className="text-ink/80 text-sm">
                      Pick at least {limits.min_total} tags to save.
                    </p>
                  )}
                  {totalFull && (
                    <p className="text-ink/80 text-sm">Remove a tag to pick a different one.</p>
                  )}
                </div>
                <div className="flex flex-wrap gap-3">
                  <ButtonLink href={exitHref} variant="secondary" size="lg">
                    {onboarding
                      ? "Skip to city map"
                      : next && next !== "/profile"
                        ? "Continue"
                        : "Back to your account"}
                  </ButtonLink>
                  <Button
                    size="lg"
                    disabled={tooFew || saving}
                    aria-describedby={tooFew ? "place-tags-minimum" : undefined}
                    onClick={() => void handleSave(tagSet.version)}
                  >
                    {saving ? "Saving tags…" : "Save tags"}
                  </Button>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </Container>
  );
}

type TagGroupProps = {
  group: PlaceTagGroup;
  selected: string[];
  maxPerGroup: number;
  totalFull: boolean;
  disabled: boolean;
  onToggle: (tagId: string) => void;
};

function TagGroup({ group, selected, maxPerGroup, totalFull, disabled, onToggle }: TagGroupProps) {
  const count = group.tags.filter((tag) => selected.includes(tag.id)).length;
  const full = totalFull || count >= maxPerGroup;
  const headingId = `place-tags-${group.id}`;

  return (
    <section aria-labelledby={headingId} className="py-7">
      <div className="mb-4 flex items-baseline justify-between gap-4">
        <h2 id={headingId} className="text-ink font-serif text-[1.5rem]">
          {group.label}
        </h2>
        <p className="text-ink/75 text-sm font-semibold tabular-nums">
          {count} of {maxPerGroup}
        </p>
      </div>
      <div className="flex flex-wrap gap-2.5">
        {group.tags.map((tag) => {
          const isSelected = selected.includes(tag.id);
          return (
            <button
              key={tag.id}
              type="button"
              title={tag.hint}
              aria-pressed={isSelected}
              disabled={disabled || (full && !isSelected)}
              onClick={() => onToggle(tag.id)}
              className={cn(
                "focus-visible:outline-ink inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-left text-[0.9375rem] font-medium transition-[background-color,border-color] duration-150 ease-out focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50 motion-reduce:transition-none",
                isSelected
                  ? "border-lagoon bg-lagoon text-ivory enabled:hover:bg-lagoon/90"
                  : "border-ink/25 text-ink enabled:hover:border-lagoon enabled:hover:bg-sky/25",
              )}
            >
              {isSelected && (
                <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" className="size-4">
                  <path
                    d="m3 8.5 3.5 3.5L13 5"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
              {tag.label}
            </button>
          );
        })}
      </div>
    </section>
  );
}
