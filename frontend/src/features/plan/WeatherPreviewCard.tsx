import { WeatherIcon } from "@/components/weather/WeatherIcon";
import { cn } from "@/lib/cn";
import type {
  MarineSummary,
  SnowSummary,
  WeatherCoverage,
  WeatherTripPreviewItem,
} from "@/types/weather";

export type WeatherCoverageMeta = {
  title: string;
  badge: string;
  compactBadge: string;
  badgeClass: string;
};

const COVERAGE_META: Record<WeatherCoverage, WeatherCoverageMeta> = {
  forecast: {
    title: "Expected weather",
    badge: "Live forecast",
    compactBadge: "Live forecast",
    badgeClass: "bg-sky/35 text-ink",
  },
  partial_forecast: {
    title: "Forecast & usual weather",
    badge: "Partial forecast",
    compactBadge: "Partial forecast",
    badgeClass: "bg-aqua/40 text-ink",
  },
  historical: {
    title: "Usual weather",
    badge: "Seasonal average",
    compactBadge: "Seasonal avg",
    badgeClass: "bg-sun/45 text-ink",
  },
  unavailable: {
    title: "Weather",
    badge: "Forecast unavailable",
    compactBadge: "Unavailable",
    badgeClass: "bg-apricot/50 text-ink",
  },
};

export function weatherCoverageMeta(coverage: WeatherCoverage): WeatherCoverageMeta {
  return COVERAGE_META[coverage];
}

export function formatMarineChips(marine: MarineSummary | null): string[] {
  if (!marine) return [];
  const chips: string[] = [];
  if (marine.sea_surface_temp_c !== null) {
    chips.push(`Sea ~${Math.round(marine.sea_surface_temp_c)}°C`);
  }
  if (marine.wave_height_max_m !== null) {
    chips.push(`Waves up to ${Number(marine.wave_height_max_m.toFixed(1))} m`);
  }
  return chips;
}

export function formatSnowChips(snow: SnowSummary | null): string[] {
  if (!snow) return [];
  const chips: string[] = [];
  if (snow.snow_depth_cm !== null) {
    chips.push(`~${Math.round(snow.snow_depth_cm)} cm base`);
  }
  if (snow.snowfall_sum_cm !== null && snow.snowfall_sum_cm > 0) {
    chips.push(`+${Math.round(snow.snowfall_sum_cm)} cm fresh snow`);
  }
  return chips;
}

function formatTemperatureReadout(preview: WeatherTripPreviewItem): string | null {
  if (
    (preview.coverage === "forecast" || preview.coverage === "partial_forecast") &&
    preview.temp_min_c !== null &&
    preview.temp_max_c !== null
  ) {
    return `${Math.round(preview.temp_min_c)}–${Math.round(preview.temp_max_c)}°C`;
  }
  if (preview.avg_temp_c !== null) {
    return `~${Math.round(preview.avg_temp_c)}°C avg`;
  }
  if (preview.temp_min_c !== null && preview.temp_max_c !== null) {
    return `${Math.round(preview.temp_min_c)}–${Math.round(preview.temp_max_c)}°C`;
  }
  return null;
}

const CACHED_TIME_FORMAT = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

function formatCachedTime(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) return isoTimestamp;
  return CACHED_TIME_FORMAT.format(parsed);
}

type WeatherPreviewCardProps = {
  preview: WeatherTripPreviewItem;
  variant: "card" | "review";
  className?: string;
};

/**
 * Displays trip-level expected or usual weather without overstating historical averages as live forecasts.
 */
export function WeatherPreviewCard({ preview, variant, className }: WeatherPreviewCardProps) {
  const meta = weatherCoverageMeta(preview.coverage);
  const tempReadout = formatTemperatureReadout(preview);
  const conditionChips = [...formatMarineChips(preview.marine), ...formatSnowChips(preview.snow)];
  const highlights = preview.highlights.slice(0, 3);
  const showAttribution =
    preview.coverage === "forecast" || preview.coverage === "partial_forecast";
  const showStaleNote = preview.is_stale && Boolean(preview.fetched_at);
  const summary =
    preview.summary_text ||
    (preview.coverage === "unavailable" ? "Live weather forecast is temporarily unavailable." : "");

  const body = (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <WeatherIcon
            condition={preview.dominant_condition}
            className="text-lagoon size-5 shrink-0"
          />
          <span className="text-ink text-base font-semibold">{preview.dominant_label}</span>
          {tempReadout && (
            <span className="text-ink text-base font-semibold tabular-nums">{tempReadout}</span>
          )}
        </div>
        <span
          className={cn(
            "border-ink/15 inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold",
            meta.badgeClass,
          )}
        >
          {meta.badge}
        </span>
      </div>

      {summary && <p className="text-ink/80 text-sm font-normal">{summary}</p>}

      {conditionChips.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {conditionChips.map((chip) => (
            <span
              key={chip}
              className="border-ink/15 bg-aqua/25 text-ink rounded-full border px-2.5 py-0.5 text-xs font-medium"
            >
              {chip}
            </span>
          ))}
        </div>
      )}

      {highlights.length > 0 && (
        <ul className="text-ink/75 list-disc space-y-0.5 pl-4 text-sm font-normal">
          {highlights.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}

      {(showStaleNote || showAttribution) && (
        <div className="text-ink/60 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-normal">
          {showStaleNote && preview.fetched_at && (
            <span>Using cached forecast from {formatCachedTime(preview.fetched_at)}</span>
          )}
          {showAttribution && <span>Forecast by Open-Meteo (CC BY 4.0)</span>}
        </div>
      )}
    </>
  );

  if (variant === "review") {
    return <div className={cn("flex flex-col gap-2", className)}>{body}</div>;
  }

  return (
    <section
      aria-label={meta.title}
      className={cn(
        "rounded-control border-ink/12 bg-ivory flex flex-col gap-2.5 border p-4",
        className,
      )}
    >
      <p className="text-lagoon text-xs font-semibold">{meta.title}</p>
      {body}
    </section>
  );
}
