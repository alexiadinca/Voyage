import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export type StatusTone = "error" | "success" | "info" | "warning";

const tones: Record<StatusTone, { label: string; className: string }> = {
  error: { label: "Error", className: "bg-blush/60 border-blush" },
  success: { label: "Success", className: "bg-sage/60 border-sage" },
  info: { label: "Note", className: "bg-sky/40 border-sky" },
  warning: { label: "Warning", className: "bg-apricot/50 border-apricot" },
};

type StatusMessageProps = {
  tone: StatusTone;
  children: ReactNode;
  /** Overrides the visible label (defaults to Error, Success, Note or Warning). */
  label?: string;
  className?: string;
};

/**
 * Feedback banner. The text label states the meaning, so it does not rely on color.
 * Errors are announced right away (role="alert"); other tones politely (role="status").
 */
export function StatusMessage({ tone, children, label, className }: StatusMessageProps) {
  const { label: defaultLabel, className: toneClass } = tones[tone];

  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn(
        "rounded-control text-ink border px-4 py-3 text-[0.9375rem]",
        toneClass,
        className,
      )}
    >
      <span className="font-semibold">{label ?? defaultLabel}: </span>
      {children}
    </div>
  );
}
