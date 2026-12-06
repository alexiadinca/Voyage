import { cn } from "@/lib/cn";

export const ICON_UP = "M5 12.5 10 7.5 15 12.5";
export const ICON_DOWN = "M5 7.5 10 12.5 15 7.5";
export const ICON_REMOVE = "m5.5 5.5 9 9m0-9-9 9";

export function Rank({ value, className }: { value: number; className?: string }) {
  return (
    <span
      className={cn(
        "bg-lagoon text-ivory flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-bold tabular-nums",
        className,
      )}
    >
      {value}
    </span>
  );
}

type IconButtonProps = {
  label: string;
  path: string;
  /** Stays focusable, so keyboard focus is not lost when an item reaches either end. */
  inactive?: boolean;
  onClick: () => void;
};

export function IconButton({ label, path, inactive = false, onClick }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-disabled={inactive || undefined}
      onClick={inactive ? undefined : onClick}
      className={cn(
        "rounded-control text-ink focus-visible:outline-ink flex size-10 items-center justify-center focus-visible:outline-2 focus-visible:outline-offset-2",
        inactive ? "cursor-default opacity-35" : "hover:bg-ink/8",
      )}
    >
      <Icon path={path} />
    </button>
  );
}

export function Icon({ path, className }: { path: string; className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" className={cn("size-5", className)}>
      <path
        d={path}
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
