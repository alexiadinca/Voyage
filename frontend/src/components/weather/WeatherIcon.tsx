import type { ReactNode } from "react";

import type { WeatherCondition } from "@/types/weather";

type WeatherIconProps = {
  condition: WeatherCondition;
  className?: string;
};

function Svg({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      className={className ?? "size-5"}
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

/** Inline SVG icon covering every backend `WeatherCondition`. */
export function WeatherIcon({ condition, className }: WeatherIconProps) {
  switch (condition) {
    case "clear":
      return (
        <Svg className={className}>
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2.5v2M12 19.5v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2.5 12h2M19.5 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </Svg>
      );
    case "partly_cloudy":
      return (
        <Svg className={className}>
          <path d="M12 3.5v1.5M6.3 5.8l1.1 1.1M17.7 5.8l-1.1 1.1M4 11h1.5" />
          <path d="M8.5 11.2a3.5 3.5 0 0 1 6.3-1.4" />
          <path d="M7.5 19h9a3.5 3.5 0 0 0 .4-7A4.5 4.5 0 0 0 8.3 13a3 3 0 0 0-.8 6Z" />
        </Svg>
      );
    case "cloudy":
      return (
        <Svg className={className}>
          <path d="M6.5 18.5h10.5a4 4 0 0 0 .5-8A5.2 5.2 0 0 0 7.4 11.4 3.5 3.5 0 0 0 6.5 18.5Z" />
        </Svg>
      );
    case "fog":
      return (
        <Svg className={className}>
          <path d="M6.5 13h10.5a3.5 3.5 0 0 0 .5-7A4.8 4.8 0 0 0 8.2 7a3 3 0 0 0-1.7 6Z" />
          <path d="M4 16.5h16M6 20h12" />
        </Svg>
      );
    case "drizzle":
      return (
        <Svg className={className}>
          <path d="M6.5 15h10.5a3.5 3.5 0 0 0 .5-7A4.8 4.8 0 0 0 8.2 9a3 3 0 0 0-1.7 6Z" />
          <path d="M8.5 18l-.6 1.5M12.5 18l-.6 1.5M16.5 18l-.6 1.5" />
        </Svg>
      );
    case "rain":
      return (
        <Svg className={className}>
          <path d="M6.5 14.5h10.5a3.5 3.5 0 0 0 .5-7A4.8 4.8 0 0 0 8.2 8.5a3 3 0 0 0-1.7 6Z" />
          <path d="M8.5 17.5l-1 3M12.5 17.5l-1 3M16.5 17.5l-1 3" />
        </Svg>
      );
    case "heavy_rain":
      return (
        <Svg className={className}>
          <path d="M6.5 14h10.5a3.5 3.5 0 0 0 .5-7A4.8 4.8 0 0 0 8.2 8a3 3 0 0 0-1.7 6Z" />
          <path d="M7.5 16.5l-1.3 4M11 16.5l-1.3 4M14.5 16.5l-1.3 4M18 16.5l-1.3 4" />
        </Svg>
      );
    case "snow":
      return (
        <Svg className={className}>
          <path d="M6.5 14.5h10.5a3.5 3.5 0 0 0 .5-7A4.8 4.8 0 0 0 8.2 8.5a3 3 0 0 0-1.7 6Z" />
          <path d="M8.5 18.5h.01M12 19.5h.01M15.5 18.5h.01" />
          <path d="M8.5 17.5v2M7.6 18l1.8 1M9.4 18l-1.8 1M15.5 17.5v2M14.6 18l1.8 1M16.4 18l-1.8 1" />
        </Svg>
      );
    case "thunderstorm":
      return (
        <Svg className={className}>
          <path d="M6.5 14h10.5a3.5 3.5 0 0 0 .5-7A4.8 4.8 0 0 0 8.2 8a3 3 0 0 0-1.7 6Z" />
          <path d="M13 14.5 10.2 18h3.1l-1.5 3.5" />
        </Svg>
      );
    case "historical_average":
      return (
        <Svg className={className}>
          <rect x="4" y="5" width="16" height="15" rx="2.5" />
          <path d="M8 3v3M16 3v3M4 9.5h16" />
          <circle cx="12" cy="14.5" r="2.2" />
        </Svg>
      );
    case "unavailable":
      return (
        <Svg className={className}>
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 8v4.5M12 15.8h.01" />
        </Svg>
      );
  }
}
