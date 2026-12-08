"use client";

import { useState } from "react";

import { buttonStyles } from "@/components/ui/Button";
import { StatusMessage } from "@/components/ui/StatusMessage";
import { saveBlob } from "@/lib/download";
import { getAccessToken, ProfileApiError } from "@/lib/profile/api";
import { downloadTripPdf, tripPdfFilename } from "@/lib/trips/api";
import type { TripListItem } from "@/types/trip";

type DownloadState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "done"; filename: string }
  | { status: "error"; message: string };

function downloadErrorMessage(error: unknown): string {
  if (error instanceof ProfileApiError) {
    if (error.status === 401) return "Your session has expired. Log in again to download the PDF.";
    if (error.status === 404)
      return "This trip could not be found. Refresh the page and try again.";
    if (error.status === 409) return error.message;
    if (error.status === 429) return "Too many downloads in a row. Wait a minute and try again.";
    return "Voyage could not prepare the PDF right now. Please try again.";
  }
  return "Could not reach Voyage. Check your connection and try again.";
}

function DownloadIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" className="size-4">
      <path
        d="M10 3v9m0 0 3.5-3.5M10 12 6.5 8.5M4 14.5V16h12v-1.5"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Spinner() {
  return (
    <span
      aria-hidden="true"
      className="border-ink/25 border-t-ink size-4 animate-spin rounded-full border-2 motion-reduce:animate-none"
    />
  );
}

/** Downloads the latest saved version of a trip as a PDF, with loading and failure states. */
export function TripPdfButton({
  trip,
  tripLabel,
}: {
  trip: Pick<TripListItem, "id" | "destination_slug" | "start_date">;
  tripLabel: string;
}) {
  const [state, setState] = useState<DownloadState>({ status: "idle" });
  const loading = state.status === "loading";

  async function handleDownload() {
    if (loading) return;
    setState({ status: "loading" });
    try {
      const token = await getAccessToken();
      if (!token) throw new ProfileApiError("Unauthorized", 401);
      const blob = await downloadTripPdf(token, trip.id);
      const filename = tripPdfFilename(trip);
      saveBlob(blob, filename);
      setState({ status: "done", filename });
    } catch (error) {
      setState({ status: "error", message: downloadErrorMessage(error) });
    }
  }

  return (
    <div className="relative z-10 flex flex-col items-stretch gap-2 sm:items-end">
      <button
        type="button"
        onClick={handleDownload}
        disabled={loading}
        aria-busy={loading}
        aria-label={loading ? `Preparing PDF for ${tripLabel}` : `Download PDF for ${tripLabel}`}
        className={buttonStyles({ variant: "secondary", size: "md", className: "min-w-[10.5rem]" })}
      >
        {loading ? <Spinner /> : <DownloadIcon />}
        {loading ? "Preparing PDF…" : "Download PDF"}
      </button>
      <p role="status" className="sr-only">
        {state.status === "done" ? `PDF downloaded: ${state.filename}` : ""}
      </p>
      {state.status === "error" && (
        <StatusMessage tone="error" className="text-sm sm:max-w-xs">
          {state.message}
        </StatusMessage>
      )}
    </div>
  );
}
