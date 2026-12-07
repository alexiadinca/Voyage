"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";
import { useSession } from "@/lib/session/SessionProvider";
import type { Destination, DestinationCategory } from "@/types/destination";
import type { DestinationPicks } from "@/types/destination-picks";

import { DESTINATION_CATEGORIES } from "../destinations/categories";
import { Icon, IconButton, ICON_DOWN, ICON_REMOVE, ICON_UP, Rank } from "./PickControls";
import {
  lockedBy,
  moveTopPick,
  PICK_STEPS,
  PICKS_PER_STEP,
  togglePick,
  type PickStepKey,
  type Picks,
} from "./picks";
import { useDestinationPicks } from "./useDestinationPicks";

const FULL_MESSAGE = "Remove one of your five to pick a different one.";

const focusStyles =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink";

const DOT_CLASSES: Record<string, string> = {
  lagoon: "bg-lagoon",
  sun: "bg-sun",
  sky: "bg-sky",
  blush: "bg-blush",
};

// Picked cards take the colour of their step.
const PICKED_CARD: Record<PickStepKey, string> = {
  top: "border-lagoon bg-sky/30",
  liked: "border-[#6f9a55] bg-sage/40",
  least: "border-[#c9794a] bg-apricot/35",
};
const PICKED_BADGE: Record<PickStepKey, string> = {
  top: "bg-lagoon text-ivory",
  liked: "bg-sage text-ink",
  least: "bg-apricot text-ink",
};

type Filter = "all" | DestinationCategory;

export type DestinationPicksViewProps = {
  /** Where to log in again, with the way back to this page. */
  loginHref: string;
  /** Where to take the questionnaire when it is not done yet. */
  questionnaireHref: string;
  /** The small line above the steps. */
  kicker: string;
  /** Main button on the summary, shown after the picks are saved. */
  continueLabel: string;
  onContinue: () => void;
  /** "Back" on the first step. Hidden when not given. */
  onExit?: () => void;
  /** Optional skip handler shown during onboarding so users can skip city ratings. */
  onSkip?: () => void;
  skipLabel?: string;
  /** Called once the backend has confirmed the picks. */
  onSaved?: (picks: DestinationPicks) => void;
};

/** Three steps of five destination picks and a summary (VOY-144). */
export function DestinationPicksView(props: DestinationPicksViewProps) {
  const { loginHref, questionnaireHref } = props;
  const router = useRouter();
  const session = useSession();
  const goToLogin = useCallback(() => router.replace(loginHref), [router, loginHref]);

  const userId = session.status === "signed-in" ? (session.user?.id ?? null) : null;
  const { loadState, save, retryLoad } = useDestinationPicks(userId, goToLogin);

  useEffect(() => {
    if (session.status === "signed-out") goToLogin();
  }, [session.status, goToLogin]);

  if (session.status === "signed-out") return null;

  if (session.status === "loading" || loadState.status === "loading") {
    return (
      <Container className="py-12 sm:py-16">
        <p role="status" className="text-ink/75 text-base">
          Loading destinations…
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
          <Button onClick={retryLoad}>Try again</Button>
        </div>
      </Container>
    );
  }

  if (loadState.status === "locked") {
    return (
      <Container className="py-12 sm:py-16">
        <div className="mx-auto flex max-w-2xl flex-col items-start gap-4">
          <h1 className="text-ink font-serif text-[2rem] leading-tight tracking-tight">
            Pick your destinations
          </h1>
          <StatusMessage tone="info" className="w-full">
            Take the travel quiz first, then come back to pick destinations.
          </StatusMessage>
          <ButtonLink href={questionnaireHref} size="lg">
            Take the travel quiz
          </ButtonLink>
        </div>
      </Container>
    );
  }

  return (
    <PicksFlow
      {...props}
      destinations={loadState.destinations}
      initialPicks={loadState.saved}
      save={save}
    />
  );
}

type PicksFlowProps = DestinationPicksViewProps & {
  destinations: Destination[];
  initialPicks: Picks;
  save: ReturnType<typeof useDestinationPicks>["save"];
};

type SaveState = { status: "idle" } | { status: "saving" } | { status: "failed"; message: string };

function PicksFlow({
  destinations,
  initialPicks,
  save,
  kicker,
  continueLabel,
  onContinue,
  onExit,
  onSkip,
  skipLabel = "Skip for now",
  onSaved,
}: PicksFlowProps) {
  const [picks, setPicks] = useState<Picks>(initialPicks);
  const [stepIndex, setStepIndex] = useState(0);
  const [done, setDone] = useState(false);
  const [filter, setFilter] = useState<Filter>("all");
  const [refused, setRefused] = useState(false);
  const [saveState, setSaveState] = useState<SaveState>({ status: "idle" });

  const titleRef = useRef<HTMLHeadingElement>(null);
  const doneRef = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  // After a step change, start reading and viewing from the new step's title.
  useEffect(() => {
    if (!moved.current) return;
    (done ? doneRef : titleRef).current?.focus({ preventScroll: true });
    window.scrollTo?.(0, 0);
  }, [stepIndex, done]);

  const byId = useMemo(() => new Map(destinations.map((item) => [item.id, item])), [destinations]);

  const step = PICK_STEPS[stepIndex];
  const current = picks[step.key];
  const isLast = stepIndex === PICK_STEPS.length - 1;
  const saving = saveState.status === "saving";

  function goTo(index: number) {
    moved.current = true;
    setStepIndex(index);
    setFilter("all");
    setRefused(false);
  }

  function toggle(id: string) {
    const next = togglePick(picks, step.key, id);
    setRefused(next === null);
    if (next) setPicks(next);
  }

  function update(next: Picks) {
    setRefused(false);
    setPicks(next);
  }

  async function finish() {
    setSaveState({ status: "saving" });
    const result = await save(picks);
    if (!result.ok) {
      setSaveState({ status: "failed", message: result.message });
      return;
    }
    setSaveState({ status: "idle" });
    moved.current = true;
    setDone(true);
    onSaved?.(result.picks);
  }

  function next() {
    if (current.length !== PICKS_PER_STEP || saving) return;
    if (isLast) void finish();
    else goTo(stepIndex + 1);
  }

  function back() {
    if (stepIndex > 0) goTo(stepIndex - 1);
    else onExit?.();
  }

  if (done) {
    return (
      <Container className="py-10 sm:py-14">
        <div className="mx-auto flex max-w-5xl flex-col gap-6">
          <div className="flex flex-col gap-2">
            <p className="text-ink/75 text-[0.8125rem] font-bold tracking-[0.06em] uppercase">
              All set
            </p>
            <h1
              ref={doneRef}
              tabIndex={-1}
              className="text-ink max-w-[32ch] font-serif text-[clamp(1.5rem,4.5vw,2rem)] leading-tight text-balance outline-none"
            >
              That is everything we need. Thank you.
            </h1>
            <p className="text-ink/75 max-w-[60ch]">
              Your picks help Voyage learn which destinations suit people with a taste like yours.
              You can change them any time from your account.
            </p>
          </div>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-4">
            <SummaryGroup title="Your top 5" swatch="bg-sky" ordered ids={picks.top} byId={byId} />
            <SummaryGroup
              title="You would also enjoy"
              swatch="bg-sage"
              ids={picks.liked}
              byId={byId}
            />
            <SummaryGroup
              title="Least appealing to you"
              swatch="bg-apricot"
              ids={picks.least}
              byId={byId}
            />
          </div>
          <div className="flex flex-wrap justify-between gap-3">
            <Button
              variant="secondary"
              size="lg"
              onClick={() => {
                setDone(false);
                goTo(0);
              }}
            >
              Change my picks
            </Button>
            <Button size="lg" onClick={onContinue}>
              {continueLabel}
            </Button>
          </div>
        </div>
      </Container>
    );
  }

  const shown = destinations.filter((item) => filter === "all" || item.primary_category === filter);
  const hint = refused
    ? FULL_MESSAGE
    : current.length === PICKS_PER_STEP
      ? ""
      : `${PICKS_PER_STEP - current.length} more to continue`;

  return (
    <Container className="pt-8 sm:pt-10">
      <section aria-labelledby="pick-title" className="mx-auto flex max-w-5xl flex-col gap-6">
        <div className="flex flex-col gap-2">
          <p className="text-ink/75 text-[0.8125rem] font-bold tracking-[0.06em] uppercase">
            {kicker}
          </p>
          <ol aria-label="Destination picks" className="flex flex-wrap gap-2">
            {PICK_STEPS.map((item, index) => {
              const state = index < stepIndex ? "done" : index === stepIndex ? "current" : "next";
              return (
                <li
                  key={item.key}
                  aria-current={state === "current" ? "step" : undefined}
                  className={cn(
                    "bg-ivory flex items-center gap-2 rounded-full border py-1.5 pr-3 pl-1.5 text-sm font-semibold",
                    state === "current" ? "border-lagoon text-ink" : "border-ink/15 text-ink/75",
                  )}
                >
                  <span
                    className={cn(
                      "flex size-6 items-center justify-center rounded-full text-[0.8125rem] tabular-nums",
                      state === "current" && "bg-lagoon text-ivory",
                      state === "done" && "bg-sage text-ink",
                      state === "next" && "bg-ink/15 text-ink",
                    )}
                  >
                    {index + 1}
                  </span>
                  {item.short}
                </li>
              );
            })}
          </ol>
        </div>

        <div className="flex flex-col gap-2">
          <h1
            id="pick-title"
            ref={titleRef}
            tabIndex={-1}
            className="text-ink max-w-[32ch] font-serif text-[clamp(1.5rem,4.5vw,2rem)] leading-tight text-balance outline-none"
          >
            {step.title}
          </h1>
          <p className="text-ink/75 max-w-[60ch]">{step.help}</p>
        </div>

        <Tray
          step={step.key}
          picks={picks}
          byId={byId}
          onRemove={(id) => update({ ...picks, [step.key]: current.filter((x) => x !== id) })}
          onMove={(index, offset) => update(moveTopPick(picks, index, offset))}
        />

        <div role="group" aria-label="Filter by type" className="flex flex-wrap items-center gap-2">
          <FilterChip pressed={filter === "all"} onClick={() => setFilter("all")}>
            All
          </FilterChip>
          {Object.entries(DESTINATION_CATEGORIES).map(([key, category]) => (
            <FilterChip
              key={key}
              pressed={filter === key}
              onClick={() => setFilter(key as DestinationCategory)}
            >
              <Dot color={category.color} />
              {category.label}
            </FilterChip>
          ))}
          <span className="text-ink/75 w-full text-[0.9375rem] sm:ml-auto sm:w-auto">
            {shown.length} {shown.length === 1 ? "destination" : "destinations"}
          </span>
        </div>

        {shown.length === 0 ? (
          <p className="text-ink/75 py-6">No destinations of this type.</p>
        ) : (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-3">
            {shown.map((item) => (
              <PickCard
                key={item.id}
                destination={item}
                step={step.key}
                rank={current.indexOf(item.id) + 1}
                lockedRank={picks.top.indexOf(item.id) + 1}
                lock={lockedBy(picks, step.key, item.id)}
                onToggle={() => toggle(item.id)}
              />
            ))}
          </div>
        )}

        <div className="border-ink/15 bg-ivory sticky bottom-0 z-10 mt-2 flex flex-col gap-3 border-t pt-3 pb-[calc(12px+env(safe-area-inset-bottom,0px))]">
          {saveState.status === "failed" && (
            <StatusMessage tone="error" label="Not saved">
              {saveState.message} Your picks are still here. Press “Try again” to save them.
            </StatusMessage>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 flex-col gap-1.5">
              <p className="text-ink font-bold tabular-nums">
                {current.length} of {PICKS_PER_STEP} picked
              </p>
              <div aria-hidden="true" className="flex gap-1.5">
                {Array.from({ length: PICKS_PER_STEP }, (_, index) => (
                  <i
                    key={index}
                    className={cn(
                      "h-1.5 w-6.5 rounded-full",
                      index < current.length ? "bg-lagoon" : "bg-ink/15",
                    )}
                  />
                ))}
              </div>
              <p
                role="status"
                className={cn(
                  "min-h-[1.2em] text-[0.8125rem]",
                  refused ? "font-semibold text-[#a13d2d]" : "text-ink/75",
                )}
              >
                {hint}
              </p>
            </div>
            <div className="flex w-full flex-wrap gap-2.5 sm:ml-auto sm:w-auto">
              {(stepIndex > 0 || onExit) && (
                <Button
                  variant="secondary"
                  size="lg"
                  className="flex-1 px-3 sm:flex-none sm:px-6"
                  onClick={back}
                  disabled={saving}
                >
                  Back
                </Button>
              )}
              {onSkip && (
                <Button
                  variant="secondary"
                  size="lg"
                  className="flex-1 px-3 sm:flex-none sm:px-6"
                  onClick={onSkip}
                  disabled={saving}
                >
                  {skipLabel}
                </Button>
              )}
              <Button
                size="lg"
                className="flex-1 px-3 sm:flex-none sm:px-6"
                disabled={current.length !== PICKS_PER_STEP || saving}
                onClick={next}
              >
                {!isLast
                  ? "Continue"
                  : saving
                    ? "Saving…"
                    : saveState.status === "failed"
                      ? "Try again"
                      : "Finish"}
              </Button>
            </div>
          </div>
        </div>
      </section>
    </Container>
  );
}

type TrayProps = {
  step: PickStepKey;
  picks: Picks;
  byId: Map<string, Destination>;
  onRemove: (id: string) => void;
  onMove: (index: number, offset: -1 | 1) => void;
};

function Tray({ step, picks, byId, onRemove, onMove }: TrayProps) {
  const ids = picks[step];
  const heading = step === "top" ? "Your top 5" : "Picked in this step";
  return (
    <div
      aria-live="polite"
      className="rounded-card border-ink/15 bg-ivory flex flex-col gap-2.5 border px-4 py-3.5"
    >
      <h2 id="tray-heading" className="text-ink text-[0.9375rem] font-bold">
        {heading}
      </h2>
      {ids.length === 0 ? (
        <p className="text-ink/75 text-[0.9375rem]">Nothing picked yet. Tap a destination below.</p>
      ) : step === "top" ? (
        <ol aria-labelledby="tray-heading" className="flex flex-col gap-1.5">
          {ids.map((id, index) => {
            const item = byId.get(id);
            if (!item) return null;
            return (
              <li
                key={id}
                className="rounded-control bg-sky/30 flex min-h-11 items-center gap-2.5 py-1 pr-1 pl-2.5"
              >
                <Rank value={index + 1} />
                <span className="flex min-w-0 flex-1 items-baseline gap-2 overflow-hidden whitespace-nowrap">
                  <b className="truncate">{item.city}</b>
                  <span className="text-ink/75 truncate text-[0.8125rem]">{item.country}</span>
                </span>
                <IconButton
                  label={`Move ${item.city} up`}
                  path={ICON_UP}
                  inactive={index === 0}
                  onClick={() => onMove(index, -1)}
                />
                <IconButton
                  label={`Move ${item.city} down`}
                  path={ICON_DOWN}
                  inactive={index === ids.length - 1}
                  onClick={() => onMove(index, 1)}
                />
                <IconButton
                  label={`Remove ${item.city}`}
                  path={ICON_REMOVE}
                  onClick={() => onRemove(id)}
                />
              </li>
            );
          })}
        </ol>
      ) : (
        <div className="flex flex-wrap gap-2">
          {ids.map((id) => {
            const item = byId.get(id);
            if (!item) return null;
            return (
              <button
                key={id}
                type="button"
                aria-label={`Remove ${item.city}`}
                onClick={() => onRemove(id)}
                className={cn(
                  "text-ink inline-flex min-h-10 items-center gap-1.5 rounded-full pr-2 pl-3.5 font-semibold",
                  step === "liked" ? "bg-sage" : "bg-apricot",
                  focusStyles,
                )}
              >
                {item.city}
                <Icon path={ICON_REMOVE} className="size-4" />
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

type PickCardProps = {
  destination: Destination;
  step: PickStepKey;
  /** 1-based position in this step, 0 when not picked here. */
  rank: number;
  /** 1-based position in the top 5, used on cards locked by step 1. */
  lockedRank: number;
  lock: (typeof PICK_STEPS)[number] | null;
  onToggle: () => void;
};

function PickCard({ destination, step, rank, lockedRank, lock, onToggle }: PickCardProps) {
  const category = DESTINATION_CATEGORIES[destination.primary_category];
  const picked = rank > 0;
  const place = `${destination.city}, ${destination.country}`;

  let badge: string | null = null;
  let label = place;
  if (lock) {
    badge = lock.key === "top" ? `${lock.lockLabel} ${lockedRank}` : lock.lockLabel;
    label = `${place}, already in ${lock.short}`;
  } else if (picked) {
    badge = step === "top" ? String(rank) : "✓";
    if (step === "top") label = `${place}, number ${rank}`;
  }

  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={lock ? undefined : picked}
      aria-disabled={lock ? true : undefined}
      onClick={lock ? undefined : onToggle}
      className={cn(
        "rounded-card relative flex min-w-0 flex-col gap-1 border-[1.5px] px-3 pt-3 pb-3.5 text-left transition-[background-color,border-color] duration-150 ease-out motion-reduce:transition-none",
        focusStyles,
        lock
          ? "border-ink/20 cursor-default border-dashed bg-transparent opacity-55"
          : picked
            ? PICKED_CARD[step]
            : "border-ink/15 bg-ivory hover:border-ink/50",
      )}
    >
      {badge && (
        <span
          aria-hidden="true"
          className={cn(
            "absolute top-2 right-2 inline-flex h-6.5 min-w-6.5 items-center justify-center rounded-full px-1.5 font-bold tabular-nums",
            lock ? "bg-ink/15 text-[0.6875rem] tracking-[0.02em]" : "text-[0.8125rem]",
            !lock && PICKED_BADGE[step],
          )}
        >
          {badge}
        </span>
      )}
      <span className="text-ink pr-7 text-[0.9375rem] leading-snug font-bold">
        {destination.city}
      </span>
      <span className="text-ink/75 flex items-center gap-1.5 text-[0.8125rem] font-semibold">
        <Dot color={category.color} small />
        {destination.country}
      </span>
      <span className="text-ink/75 line-clamp-3 text-[0.8125rem] leading-[1.4]">
        {destination.description}
      </span>
    </button>
  );
}

function FilterChip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "rounded-control inline-flex min-h-10 items-center gap-2 border px-3.5 text-[0.9375rem] font-semibold",
        pressed ? "bg-sky border-sky" : "border-ink/15 bg-ivory hover:bg-sky/25",
        focusStyles,
      )}
    >
      {children}
    </button>
  );
}

function Dot({ color, small = false }: { color: string; small?: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "border-ink shrink-0 rounded-full border-[1.5px]",
        small ? "size-2.5" : "size-3",
        DOT_CLASSES[color],
      )}
    />
  );
}

type SummaryGroupProps = {
  title: string;
  swatch: string;
  ids: string[];
  byId: Map<string, Destination>;
  ordered?: boolean;
};

function SummaryGroup({ title, swatch, ids, byId, ordered = false }: SummaryGroupProps) {
  const List = ordered ? "ol" : "ul";
  return (
    <section className="rounded-card border-ink/15 bg-ivory flex min-w-0 flex-col gap-2.5 border p-4">
      <h2 className="text-ink flex items-center gap-2 text-[0.9375rem] font-bold">
        <span aria-hidden="true" className={cn("size-3 shrink-0 rounded-[3px]", swatch)} />
        {title}
      </h2>
      <List className="flex flex-col gap-1.5">
        {ids.map((id, index) => {
          const item = byId.get(id);
          if (!item) return null;
          return (
            <li key={id} className="flex items-baseline gap-2">
              {ordered && <span className="min-w-[1.2em] font-bold tabular-nums">{index + 1}</span>}
              <span>
                {item.city} <small className="text-ink/75">{item.country}</small>
              </span>
            </li>
          );
        })}
      </List>
    </section>
  );
}
