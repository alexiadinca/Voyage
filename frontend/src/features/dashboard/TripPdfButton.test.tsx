import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { TripPdfButton } from "./TripPdfButton";

const mocks = vi.hoisted(() => ({
  getAccessToken: vi.fn<() => Promise<string | null>>(),
  downloadTripPdf: vi.fn<(token: string, tripId: string) => Promise<Blob>>(),
  saveBlob: vi.fn<(blob: Blob, filename: string) => void>(),
}));

vi.mock("@/lib/profile/api", () => ({
  ProfileApiError: class ProfileApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
  getAccessToken: () => mocks.getAccessToken(),
}));
vi.mock("@/lib/trips/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/trips/api")>();
  return {
    tripPdfFilename: actual.tripPdfFilename,
    downloadTripPdf: (token: string, tripId: string) => mocks.downloadTripPdf(token, tripId),
  };
});
vi.mock("@/lib/download", () => ({
  saveBlob: (blob: Blob, filename: string) => mocks.saveBlob(blob, filename),
}));

const TRIP = { id: "trip-1", destination_slug: "paris", start_date: "2027-04-10" };

function renderButton() {
  render(<TripPdfButton trip={TRIP} tripLabel="Paris, France" />);
  return screen.getByRole("button", { name: "Download PDF for Paris, France" });
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.getAccessToken.mockResolvedValue("token-1");
});

describe("TripPdfButton", () => {
  it("downloads the latest saved itinerary with a readable file name", async () => {
    const pdf = new Blob(["%PDF-1.4"], { type: "application/pdf" });
    mocks.downloadTripPdf.mockResolvedValue(pdf);

    await userEvent.click(renderButton());

    expect(mocks.downloadTripPdf).toHaveBeenCalledWith("token-1", "trip-1");
    expect(mocks.saveBlob).toHaveBeenCalledWith(pdf, "voyage-paris-2027-04-10.pdf");
    expect(
      await screen.findByText("PDF downloaded: voyage-paris-2027-04-10.pdf"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a busy state while the PDF is prepared", async () => {
    let resolve: (blob: Blob) => void = () => {};
    mocks.downloadTripPdf.mockReturnValue(new Promise((r) => (resolve = r)));

    await userEvent.click(renderButton());

    const busy = await screen.findByRole("button", { name: "Preparing PDF for Paris, France" });
    expect(busy).toBeDisabled();
    expect(busy).toHaveTextContent("Preparing PDF…");

    resolve(new Blob(["%PDF"]));
    expect(
      await screen.findByRole("button", { name: "Download PDF for Paris, France" }),
    ).toBeEnabled();
  });

  it("explains a trip without a saved itinerary and lets the user retry", async () => {
    const { ProfileApiError } = await import("@/lib/profile/api");
    mocks.downloadTripPdf
      .mockRejectedValueOnce(
        new ProfileApiError("Save an itinerary for this trip before exporting it as a PDF.", 409),
      )
      .mockResolvedValueOnce(new Blob(["%PDF"]));

    const button = renderButton();
    await userEvent.click(button);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Save an itinerary for this trip before exporting it as a PDF.",
    );
    expect(mocks.saveBlob).not.toHaveBeenCalled();

    await userEvent.click(button);
    expect(mocks.saveBlob).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("asks the user to log in again when the session is gone", async () => {
    mocks.getAccessToken.mockResolvedValue(null);

    await userEvent.click(renderButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Your session has expired. Log in again to download the PDF.",
    );
    expect(mocks.downloadTripPdf).not.toHaveBeenCalled();
  });

  it("reports server and network failures without crashing", async () => {
    const { ProfileApiError } = await import("@/lib/profile/api");
    mocks.downloadTripPdf
      .mockRejectedValueOnce(new ProfileApiError("Boom", 500))
      .mockRejectedValueOnce(new TypeError("Failed to fetch"));

    const button = renderButton();
    await userEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Voyage could not prepare the PDF right now. Please try again.",
    );

    await userEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not reach Voyage. Check your connection and try again.",
    );
  });
});
