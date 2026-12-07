"use client";

import { useRouter } from "next/navigation";
import { Fragment, useEffect, useMemo, useState } from "react";

import { Container } from "@/components/layout/Container";
import { Button, ButtonLink } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import {
  AdminDestinationApiError,
  fetchDestinationFeatureChanges,
  fetchReviewDestinationDetail,
  fetchReviewDestinations,
  updateDestinationFeatures,
} from "@/lib/admin/destinations-api";
import { withNext } from "@/lib/auth/redirect";
import { fetchUserProfile, getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { useSession } from "@/lib/session/SessionProvider";
import type {
  AdminDestinationSummary,
  DestinationFeatureChange,
  DestinationFeaturePatch,
  EditableDestinationField,
  MonthlyClimateRecord,
} from "@/types/admin-destinations";
import type { DestinationCategory } from "@/types/destination";

type RowDraft = Record<EditableDestinationField, string>;

type SortKey = "city" | "indicative_daily_cost_eur" | EditableDestinationField;

type ColumnDef = {
  field: EditableDestinationField;
  shortLabel: string;
  label: string;
  kind: "score" | "cost_positive" | "cost_non_negative";
  step: string;
};

const SCORE_COLUMNS: ColumnDef[] = [
  { field: "culture_score", shortLabel: "Cult", label: "Culture", kind: "score", step: "0.01" },
  { field: "nature_score", shortLabel: "Nat", label: "Nature", kind: "score", step: "0.01" },
  { field: "adventure_score", shortLabel: "Adv", label: "Adventure", kind: "score", step: "0.01" },
  {
    field: "relaxation_score",
    shortLabel: "Rel",
    label: "Relaxation",
    kind: "score",
    step: "0.01",
  },
  {
    field: "gastronomy_score",
    shortLabel: "Gas",
    label: "Gastronomy",
    kind: "score",
    step: "0.01",
  },
  {
    field: "nightlife_score",
    shortLabel: "Nig",
    label: "Nightlife",
    kind: "score",
    step: "0.01",
  },
  { field: "beach_score", shortLabel: "Bea", label: "Beach", kind: "score", step: "0.01" },
  {
    field: "winter_sports_score",
    shortLabel: "Win",
    label: "Winter sports",
    kind: "score",
    step: "0.01",
  },
  {
    field: "crowding_index",
    shortLabel: "Crowd",
    label: "Crowding index",
    kind: "score",
    step: "0.01",
  },
];

const COST_COLUMNS: ColumnDef[] = [
  {
    field: "accommodation_economy_eur",
    shortLabel: "Econ €",
    label: "Accommodation economy (EUR)",
    kind: "cost_positive",
    step: "1",
  },
  {
    field: "accommodation_standard_eur",
    shortLabel: "Std €",
    label: "Accommodation standard (EUR)",
    kind: "cost_positive",
    step: "1",
  },
  {
    field: "accommodation_premium_eur",
    shortLabel: "Prem €",
    label: "Accommodation premium (EUR)",
    kind: "cost_positive",
    step: "1",
  },
  {
    field: "daily_food_eur",
    shortLabel: "Food €",
    label: "Daily food (EUR)",
    kind: "cost_positive",
    step: "1",
  },
  {
    field: "daily_local_transport_eur",
    shortLabel: "Transp €",
    label: "Daily local transport (EUR)",
    kind: "cost_non_negative",
    step: "1",
  },
];

const ALL_COLUMNS: ColumnDef[] = [...SCORE_COLUMNS, ...COST_COLUMNS];

const CATEGORY_LABELS: Record<"all" | DestinationCategory, string> = {
  all: "All",
  city_break_cultural: "City Break & Cultural",
  beach_seaside: "Beach & Seaside",
  mountain_ski: "Mountain & Ski",
  nature_adventure: "Nature & Adventure",
};

const MONTH_NAMES = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

function summaryToDraft(dest: AdminDestinationSummary): RowDraft {
  return {
    culture_score: String(dest.interest_scores.culture),
    nature_score: String(dest.interest_scores.nature),
    adventure_score: String(dest.interest_scores.adventure),
    relaxation_score: String(dest.interest_scores.relaxation),
    gastronomy_score: String(dest.interest_scores.gastronomy),
    nightlife_score: String(dest.interest_scores.nightlife),
    beach_score: String(dest.interest_scores.beach),
    winter_sports_score: String(dest.interest_scores.winter_sports),
    crowding_index: String(dest.affordability.crowding_index),
    accommodation_economy_eur: String(dest.affordability.accommodation_economy_eur),
    accommodation_standard_eur: String(dest.affordability.accommodation_standard_eur),
    accommodation_premium_eur: String(dest.affordability.accommodation_premium_eur),
    daily_food_eur: String(dest.affordability.daily_food_eur),
    daily_local_transport_eur: String(dest.affordability.daily_local_transport_eur),
  };
}

function summaryFieldValue(dest: AdminDestinationSummary, field: EditableDestinationField): number {
  switch (field) {
    case "culture_score":
      return dest.interest_scores.culture;
    case "nature_score":
      return dest.interest_scores.nature;
    case "adventure_score":
      return dest.interest_scores.adventure;
    case "relaxation_score":
      return dest.interest_scores.relaxation;
    case "gastronomy_score":
      return dest.interest_scores.gastronomy;
    case "nightlife_score":
      return dest.interest_scores.nightlife;
    case "beach_score":
      return dest.interest_scores.beach;
    case "winter_sports_score":
      return dest.interest_scores.winter_sports;
    case "crowding_index":
      return dest.affordability.crowding_index;
    case "accommodation_economy_eur":
      return dest.affordability.accommodation_economy_eur;
    case "accommodation_standard_eur":
      return dest.affordability.accommodation_standard_eur;
    case "accommodation_premium_eur":
      return dest.affordability.accommodation_premium_eur;
    case "daily_food_eur":
      return dest.affordability.daily_food_eur;
    case "daily_local_transport_eur":
      return dest.affordability.daily_local_transport_eur;
  }
}

function roundField(field: EditableDestinationField, value: number): number {
  const factor = field.endsWith("_eur") ? 100 : 10000;
  return Math.round(value * factor) / factor;
}

function validateRowDraft(draft: RowDraft): {
  parsed: Record<EditableDestinationField, number> | null;
  error: string | null;
} {
  const parsed = {} as Record<EditableDestinationField, number>;
  for (const col of ALL_COLUMNS) {
    const raw = draft[col.field].trim();
    if (!raw) {
      return { parsed: null, error: `${col.label} is required.` };
    }
    const num = Number(raw);
    if (!Number.isFinite(num)) {
      return { parsed: null, error: `${col.label} must be a valid number.` };
    }
    if (col.kind === "score" && (num < 0 || num > 1)) {
      return { parsed: null, error: `${col.label} must be between 0 and 1.` };
    }
    if (col.kind === "cost_positive" && num <= 0) {
      return { parsed: null, error: `${col.label} must be greater than 0 EUR.` };
    }
    if (col.kind === "cost_non_negative" && num < 0) {
      return { parsed: null, error: `${col.label} cannot be negative.` };
    }
    parsed[col.field] = roundField(col.field, num);
  }

  if (parsed.accommodation_economy_eur > parsed.accommodation_standard_eur) {
    return {
      parsed: null,
      error: "Economy accommodation cannot exceed standard accommodation.",
    };
  }
  if (parsed.accommodation_standard_eur > parsed.accommodation_premium_eur) {
    return {
      parsed: null,
      error: "Standard accommodation cannot exceed premium accommodation.",
    };
  }
  return { parsed, error: null };
}

function computePatch(
  dest: AdminDestinationSummary,
  parsed: Record<EditableDestinationField, number>,
): DestinationFeaturePatch {
  const patch: DestinationFeaturePatch = {};
  for (const col of ALL_COLUMNS) {
    const current = roundField(col.field, summaryFieldValue(dest, col.field));
    if (parsed[col.field] !== current) {
      patch[col.field] = parsed[col.field];
    }
  }
  return patch;
}

function computeDailyCostPreview(draft: RowDraft): number | null {
  const std = Number(draft.accommodation_standard_eur);
  const food = Number(draft.daily_food_eur);
  const transport = Number(draft.daily_local_transport_eur);
  if (!Number.isFinite(std) || !Number.isFinite(food) || !Number.isFinite(transport)) {
    return null;
  }
  return Math.round((std + food + transport) * 100) / 100;
}

export function DestinationScoresReviewView() {
  const router = useRouter();
  const session = useSession();

  const [destinations, setDestinations] = useState<AdminDestinationSummary[]>([]);
  const [drafts, setDrafts] = useState<Record<string, RowDraft>>({});
  const [changes, setChanges] = useState<DestinationFeatureChange[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [categoryFilter, setCategoryFilter] = useState<"all" | DestinationCategory>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("city");

  const [savingSlug, setSavingSlug] = useState<string | null>(null);
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const [rowSavedMessage, setRowSavedMessage] = useState<Record<string, string>>({});

  const [expandedClimateSlug, setExpandedClimateSlug] = useState<string | null>(null);
  const [climateBySlug, setClimateBySlug] = useState<Record<string, MonthlyClimateRecord[]>>({});
  const [climateLoadingSlug, setClimateLoadingSlug] = useState<string | null>(null);
  const [climateError, setClimateError] = useState<string | null>(null);

  useEffect(() => {
    if (session.status === "signed-out") {
      router.replace(withNext("/login", "/admin/destinations"));
    }
  }, [session.status, router]);

  useEffect(() => {
    if (session.status !== "signed-in") return;
    const controller = new AbortController();

    async function load() {
      try {
        const token = await getAccessToken();
        if (!token) {
          router.replace(withNext("/login", "/admin/destinations"));
          return;
        }
        const profile = await fetchUserProfile(token);
        if (controller.signal.aborted) return;
        if (profile.is_admin !== true) {
          router.replace("/dashboard");
          return;
        }
        const [catalog, log] = await Promise.all([
          fetchReviewDestinations(controller.signal),
          fetchDestinationFeatureChanges(token, 200, controller.signal),
        ]);
        if (controller.signal.aborted) return;

        setDestinations(catalog);
        const initialDrafts: Record<string, RowDraft> = {};
        for (const item of catalog) {
          initialDrafts[item.slug] = summaryToDraft(item);
        }
        setDrafts(initialDrafts);
        setChanges(log.items);
      } catch (err) {
        if (controller.signal.aborted) return;
        if (
          (err instanceof ProfileApiError || err instanceof AdminDestinationApiError) &&
          err.status === 401
        ) {
          router.replace(withNext("/login", "/admin/destinations"));
          return;
        }
        if (err instanceof AdminDestinationApiError && err.status === 403) {
          router.replace("/dashboard");
          return;
        }
        setLoadError(
          err instanceof Error ? err.message : "Could not load destination review data.",
        );
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void load();
    return () => controller.abort();
  }, [session.status, router]);

  const visibleDestinations = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const filtered = destinations.filter((dest) => {
      if (categoryFilter !== "all" && dest.primary_category !== categoryFilter) return false;
      if (
        query &&
        !dest.city.toLowerCase().includes(query) &&
        !dest.country.toLowerCase().includes(query) &&
        !dest.slug.toLowerCase().includes(query)
      ) {
        return false;
      }
      return true;
    });

    return [...filtered].sort((a, b) => {
      if (sortKey === "city") {
        return a.city.localeCompare(b.city);
      }
      if (sortKey === "indicative_daily_cost_eur") {
        return (
          b.affordability.indicative_daily_cost_eur - a.affordability.indicative_daily_cost_eur
        );
      }
      return summaryFieldValue(b, sortKey) - summaryFieldValue(a, sortKey);
    });
  }, [destinations, categoryFilter, searchQuery, sortKey]);

  function handleFieldChange(slug: string, field: EditableDestinationField, value: string) {
    setDrafts((prev) => ({
      ...prev,
      [slug]: {
        ...(prev[slug] ?? ({} as RowDraft)),
        [field]: value,
      },
    }));
    setRowErrors((prev) => {
      const next = { ...prev };
      delete next[slug];
      return next;
    });
    setRowSavedMessage((prev) => {
      const next = { ...prev };
      delete next[slug];
      return next;
    });
  }

  function handleResetRow(dest: AdminDestinationSummary) {
    setDrafts((prev) => ({ ...prev, [dest.slug]: summaryToDraft(dest) }));
    setRowErrors((prev) => {
      const next = { ...prev };
      delete next[dest.slug];
      return next;
    });
    setRowSavedMessage((prev) => {
      const next = { ...prev };
      delete next[dest.slug];
      return next;
    });
  }

  async function handleSaveRow(dest: AdminDestinationSummary) {
    const draft = drafts[dest.slug] ?? summaryToDraft(dest);
    const { parsed, error } = validateRowDraft(draft);
    if (!parsed || error) {
      setRowErrors((prev) => ({ ...prev, [dest.slug]: error ?? "Invalid field values." }));
      return;
    }

    const patch = computePatch(dest, parsed);
    if (Object.keys(patch).length === 0) return;

    setSavingSlug(dest.slug);
    setRowErrors((prev) => {
      const next = { ...prev };
      delete next[dest.slug];
      return next;
    });

    try {
      const token = await getAccessToken();
      if (!token) {
        router.replace(withNext("/login", "/admin/destinations"));
        return;
      }
      const updated = await updateDestinationFeatures(token, dest.slug, patch);
      setDestinations((prev) =>
        prev.map((item) => (item.slug === dest.slug ? updated.destination : item)),
      );
      setDrafts((prev) => ({
        ...prev,
        [dest.slug]: summaryToDraft(updated.destination),
      }));
      if (updated.changes.length > 0) {
        setChanges((prev) => [...updated.changes, ...prev]);
      }
      setRowSavedMessage((prev) => ({
        ...prev,
        [dest.slug]: `Saved ${updated.changes.length} change(s).`,
      }));
    } catch (err) {
      if (err instanceof AdminDestinationApiError && err.status === 401) {
        router.replace(withNext("/login", "/admin/destinations"));
        return;
      }
      if (err instanceof AdminDestinationApiError && err.status === 403) {
        router.replace("/dashboard");
        return;
      }
      const message =
        err instanceof AdminDestinationApiError && err.details[0]?.message
          ? err.details[0].message
          : err instanceof Error
            ? err.message
            : "Could not save destination changes.";
      setRowErrors((prev) => ({ ...prev, [dest.slug]: message }));
    } finally {
      setSavingSlug(null);
    }
  }

  async function handleToggleClimate(slug: string) {
    if (expandedClimateSlug === slug) {
      setExpandedClimateSlug(null);
      return;
    }
    setExpandedClimateSlug(slug);
    setClimateError(null);
    if (climateBySlug[slug]) return;

    setClimateLoadingSlug(slug);
    try {
      const detail = await fetchReviewDestinationDetail(slug);
      setClimateBySlug((prev) => ({ ...prev, [slug]: detail.monthly_climate }));
    } catch (err) {
      setClimateError(
        err instanceof Error ? err.message : "Could not load monthly climate records.",
      );
    } finally {
      setClimateLoadingSlug(null);
    }
  }

  if (session.status === "loading" || session.status === "signed-out" || loading) {
    return (
      <Container className="py-10">
        <StatusMessage tone="info">Loading destination scores review table…</StatusMessage>
      </Container>
    );
  }

  if (loadError) {
    return (
      <Container className="py-10">
        <StatusMessage tone="error">{loadError}</StatusMessage>
      </Container>
    );
  }

  return (
    <div className="mx-auto w-full space-y-8 px-3 py-8 sm:px-5 lg:px-6">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div className="space-y-2">
          <p className="text-lagoon text-xs font-semibold tracking-wider uppercase">
            Admin panel · Catalog review (VOY-134)
          </p>
          <h1 className="text-ink font-serif text-3xl font-semibold">
            Destination Scores &amp; Cost Review
          </h1>
          <p className="text-ink/80 max-w-3xl text-sm">
            Inspect and adjust the 8 interest scores, crowding index, and EUR cost inputs for all{" "}
            {destinations.length} destinations. Indicative daily cost is read-only and recalculated
            automatically on save as{" "}
            <strong>standard accommodation + daily food + local transport</strong>. Monthly climate
            is read-only.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <ButtonLink href="/admin" variant="secondary" size="md">
            Back
          </ButtonLink>
        </div>
      </header>

      <section
        aria-label="Filter and sort destinations"
        className="border-ink/15 bg-ivory rounded-card shadow-soft flex flex-wrap items-center justify-between gap-3 border p-4"
      >
        <div className="flex flex-wrap gap-2">
          {(Object.keys(CATEGORY_LABELS) as Array<"all" | DestinationCategory>).map((cat) => {
            const active = categoryFilter === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setCategoryFilter(cat)}
                className={
                  active
                    ? "rounded-control bg-lagoon text-ivory px-3 py-1.5 text-xs font-semibold"
                    : "rounded-control border-ink/20 bg-ivory text-ink hover:bg-sky/30 border px-3 py-1.5 text-xs font-medium"
                }
              >
                {cat === "all" ? `All (${destinations.length})` : CATEGORY_LABELS[cat]}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="text-ink flex items-center gap-2 text-xs font-medium">
            <span>Search</span>
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="City or country..."
              className="rounded-control border-ink/25 bg-ivory text-ink w-44 border px-2.5 py-1.5 text-xs"
            />
          </label>

          <label className="text-ink flex items-center gap-2 text-xs font-medium">
            <span>Sort by</span>
            <select
              value={sortKey}
              onChange={(e) => setSortKey(e.target.value as SortKey)}
              className="rounded-control border-ink/25 bg-ivory text-ink border px-2.5 py-1.5 text-xs"
            >
              <option value="city">City (A–Z)</option>
              <option value="indicative_daily_cost_eur">Daily Cost (High → Low)</option>
              {ALL_COLUMNS.map((col) => (
                <option key={col.field} value={col.field}>
                  {col.label} (High → Low)
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>

      <section aria-label="Destinations table" className="space-y-3">
        <div className="border-ink/15 bg-ivory rounded-card shadow-soft overflow-hidden border">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="bg-lagoon/10 text-ink border-ink/15 border-b">
              <tr>
                <th className="px-2 py-2.5 font-semibold">Destination</th>
                {SCORE_COLUMNS.map((col) => (
                  <th key={col.field} className="px-1 py-2.5 font-semibold" title={col.label}>
                    {col.shortLabel}
                  </th>
                ))}
                {COST_COLUMNS.map((col) => (
                  <th key={col.field} className="px-1 py-2.5 font-semibold" title={col.label}>
                    {col.shortLabel}
                  </th>
                ))}
                <th className="px-2 py-2.5 font-semibold" title="Standard + Food + Transport">
                  Daily €
                </th>
                <th className="px-2 py-2.5 font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-ink/10 divide-y">
              {visibleDestinations.map((dest) => {
                const draft = drafts[dest.slug] ?? summaryToDraft(dest);
                const validation = validateRowDraft(draft);
                const patch = validation.parsed ? computePatch(dest, validation.parsed) : {};
                const isDirty = ALL_COLUMNS.some(
                  (col) => draft[col.field] !== summaryToDraft(dest)[col.field],
                );
                const dailyPreview = computeDailyCostPreview(draft);
                const isSaving = savingSlug === dest.slug;
                const rowError = rowErrors[dest.slug];
                const savedMsg = rowSavedMessage[dest.slug];
                const isClimateOpen = expandedClimateSlug === dest.slug;

                return (
                  <Fragment key={dest.slug}>
                    <tr className="hover:bg-sky/10 align-top">
                      <td className="px-2 py-2">
                        <div className="text-ink font-semibold">{dest.city}</div>
                        <div className="text-ink/70 text-[11px]">
                          {dest.country} · {dest.primary_category.replaceAll("_", " ")}
                        </div>
                        {rowError ? (
                          <p
                            role="alert"
                            className="text-ink bg-blush/70 mt-1 rounded px-1.5 py-0.5 text-[11px]"
                          >
                            {rowError}
                          </p>
                        ) : null}
                        {savedMsg ? (
                          <p
                            role="status"
                            className="text-ink bg-sage/70 mt-1 rounded px-1.5 py-0.5 text-[11px]"
                          >
                            {savedMsg}
                          </p>
                        ) : null}
                      </td>

                      {SCORE_COLUMNS.map((col) => (
                        <td key={col.field} className="px-1 py-2">
                          <input
                            type="number"
                            step={col.step}
                            min="0"
                            max="1"
                            aria-label={`${dest.city} ${col.label}`}
                            value={draft[col.field]}
                            onChange={(e) =>
                              handleFieldChange(dest.slug, col.field, e.target.value)
                            }
                            className="rounded-control border-ink/25 bg-ivory text-ink w-full min-w-[2.75rem] [appearance:textfield] border px-1 py-1 text-right text-xs [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                          />
                        </td>
                      ))}

                      {COST_COLUMNS.map((col) => (
                        <td key={col.field} className="px-1 py-2">
                          <input
                            type="number"
                            step={col.step}
                            min={col.kind === "cost_non_negative" ? "0" : "0.01"}
                            aria-label={`${dest.city} ${col.label}`}
                            value={draft[col.field]}
                            onChange={(e) =>
                              handleFieldChange(dest.slug, col.field, e.target.value)
                            }
                            className="rounded-control border-ink/25 bg-ivory text-ink w-full min-w-[2.75rem] [appearance:textfield] border px-1 py-1 text-right text-xs [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                          />
                        </td>
                      ))}

                      <td
                        className="text-ink px-2 py-2 text-right font-semibold whitespace-nowrap"
                        data-testid={`daily-cost-${dest.slug}`}
                      >
                        {dailyPreview !== null
                          ? `${dailyPreview.toFixed(0)} €`
                          : `${dest.affordability.indicative_daily_cost_eur.toFixed(0)} €`}
                      </td>

                      <td className="px-2 py-2 whitespace-nowrap">
                        <div className="flex items-center gap-1">
                          <Button
                            size="md"
                            variant="primary"
                            disabled={!isDirty || isSaving}
                            onClick={() => void handleSaveRow(dest)}
                            className="min-h-8 px-2 text-xs"
                          >
                            {isSaving ? "Saving…" : "Save"}
                          </Button>
                          <Button
                            size="md"
                            variant="secondary"
                            disabled={!isDirty || isSaving}
                            onClick={() => handleResetRow(dest)}
                            className="min-h-8 px-2 text-xs"
                          >
                            Reset
                          </Button>
                          <button
                            type="button"
                            onClick={() => void handleToggleClimate(dest.slug)}
                            aria-expanded={isClimateOpen}
                            className="rounded-control border-ink/25 text-ink hover:bg-sky/30 border px-2 py-1.5 text-xs font-medium"
                          >
                            {isClimateOpen ? "Hide climate" : "Climate"}
                          </button>
                        </div>
                        {isDirty && Object.keys(patch).length > 0 ? (
                          <div className="text-ink/70 mt-1 text-[10px]">
                            {Object.keys(patch).length} edited
                          </div>
                        ) : null}
                      </td>
                    </tr>

                    {isClimateOpen ? (
                      <tr className="bg-sky/15">
                        <td colSpan={17} className="px-4 py-3">
                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <h3 className="text-ink text-xs font-semibold">
                                {dest.city} — Monthly Climate (Read-Only)
                              </h3>
                              <span className="text-ink/70 text-[11px]">
                                Timezone: {dest.timezone}
                              </span>
                            </div>
                            {climateLoadingSlug === dest.slug ? (
                              <p className="text-ink/70 text-xs">Loading monthly climate…</p>
                            ) : climateError ? (
                              <p className="text-ink text-xs">{climateError}</p>
                            ) : (
                              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-12">
                                {(climateBySlug[dest.slug] ?? []).map((row) => (
                                  <div
                                    key={row.month}
                                    className="border-ink/15 bg-ivory rounded-control border p-2 text-[11px]"
                                  >
                                    <div className="text-ink font-semibold">
                                      {MONTH_NAMES[row.month - 1] ?? `M${row.month}`}
                                    </div>
                                    <div>Temp: {row.avg_temp_c.toFixed(1)}°C</div>
                                    <div>Rain: {row.avg_precipitation_mm.toFixed(0)} mm</div>
                                    <div>Days: {row.rainy_days.toFixed(1)}</div>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-label="Destination feature change log" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-ink font-serif text-xl font-semibold">
            Change Log ({changes.length})
          </h2>
          <span className="text-ink/70 text-xs">Newest changes first</span>
        </div>

        <div className="border-ink/15 bg-ivory rounded-card shadow-soft overflow-x-auto border">
          {changes.length === 0 ? (
            <p className="text-ink/70 p-4 text-sm">No changes logged yet.</p>
          ) : (
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-lagoon/10 text-ink border-ink/15 border-b">
                <tr>
                  <th className="px-3 py-2 font-semibold">When</th>
                  <th className="px-3 py-2 font-semibold">Who</th>
                  <th className="px-3 py-2 font-semibold">Destination</th>
                  <th className="px-3 py-2 font-semibold">Field</th>
                  <th className="px-3 py-2 text-right font-semibold">Old</th>
                  <th className="px-3 py-2 text-right font-semibold">New</th>
                </tr>
              </thead>
              <tbody className="divide-ink/10 divide-y">
                {changes.map((item) => (
                  <tr key={item.id}>
                    <td className="text-ink/80 px-3 py-2 whitespace-nowrap">
                      {new Date(item.changed_at).toLocaleString()}
                    </td>
                    <td className="text-ink px-3 py-2 whitespace-nowrap">
                      {item.changed_by_email ?? item.changed_by ?? "User"}
                    </td>
                    <td className="text-ink px-3 py-2 font-medium whitespace-nowrap">
                      {item.destination_city} ({item.destination_slug})
                    </td>
                    <td className="text-ink px-3 py-2 font-mono whitespace-nowrap">{item.field}</td>
                    <td className="text-ink/80 px-3 py-2 text-right">{item.old_value}</td>
                    <td className="text-ink px-3 py-2 text-right font-semibold">
                      {item.new_value}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  );
}
