import type { ReactNode } from "react";

type IconProps = { className?: string };

function Icon({ className, children }: IconProps & { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 32 32"
      aria-hidden="true"
      focusable="false"
      className={className ?? "size-8"}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  );
}

export function MountainIcon({ className }: IconProps) {
  return (
    <Icon className={className}>
      <path d="M3 26 12.5 9l5.2 9.3" />
      <path d="M14.5 26 21 14.5 29 26z" />
      <path d="M9.6 14.2 12.5 16l2.3-2.2" />
      <path d="M3 26h11.5" />
    </Icon>
  );
}

export function SeasideIcon({ className }: IconProps) {
  return (
    <Icon className={className}>
      <circle cx="22" cy="9.5" r="3.5" />
      <path d="M3 19c2.2 0 2.2-1.6 4.4-1.6s2.2 1.6 4.4 1.6 2.2-1.6 4.4-1.6 2.2 1.6 4.4 1.6 2.2-1.6 4.4-1.6 2.2 1.6 3 1.6" />
      <path d="M3 24.5c2.2 0 2.2-1.6 4.4-1.6s2.2 1.6 4.4 1.6 2.2-1.6 4.4-1.6 2.2 1.6 4.4 1.6 2.2-1.6 4.4-1.6 2.2 1.6 3 1.6" />
    </Icon>
  );
}

export function CityIcon({ className }: IconProps) {
  return (
    <Icon className={className}>
      <path d="M3 27h26" />
      <path d="M5.5 27V15.5l5-3 5 3V27" />
      <path d="M15.5 27V7.5h6.5V27" />
      <path d="M22 27V13.5h4.5V27" />
      <path d="M18.75 4.5v3" />
      <path d="M8.5 19.5h4M8.5 23h4M18 11.5h1.5M18 15h1.5M18 18.5h1.5" />
    </Icon>
  );
}

export function SearchIcon({ className }: IconProps) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      focusable="false"
      className={className ?? "size-5"}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
    >
      <circle cx="8.75" cy="8.75" r="5.25" />
      <path d="m12.75 12.75 4 4" />
    </svg>
  );
}

export function DiceIcon({ className }: IconProps) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      focusable="false"
      className={className ?? "size-5"}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    >
      <rect x="3" y="3" width="14" height="14" rx="3.5" />
      <circle cx="7" cy="7" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="13" cy="7" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="10" cy="10" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="7" cy="13" r="1.1" fill="currentColor" stroke="none" />
      <circle cx="13" cy="13" r="1.1" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function MapIcon({ className }: IconProps) {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      focusable="false"
      className={className ?? "size-5"}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    >
      <path d="M2.5 5.2 7.3 3l5.4 2.2 4.8-2.2v11.8l-4.8 2.2-5.4-2.2-4.8 2.2z" />
      <path d="M7.3 3v11.8M12.7 5.2V17" />
    </svg>
  );
}
