import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { MapViewProps } from "@/components/map/types";
import type { Destination } from "@/types/destination";

import { DestinationsExplorer } from "./DestinationsExplorer";

// Leaflet has its own tests; here the map is a plain list of buttons.
vi.mock("@/components/map/MapView", () => ({
  MapView: ({ markers, selectedId, onSelect }: MapViewProps) => (
    <div data-testid="map" data-selected={selectedId ?? ""}>
      {markers.map((marker) => (
        <button key={marker.id} onClick={() => onSelect?.(marker.id)}>
          Marker {marker.title}
        </button>
      ))}
    </div>
  ),
}));

const city = (slug: string, name: string, primary_category: Destination["primary_category"]) => ({
  id: slug,
  slug,
  city: name,
  country: "Somewhere",
  primary_category,
  latitude: 0,
  longitude: 0,
  description: "A place.",
});

const catalog = [
  city("paris", "Paris", "city_break_cultural"),
  city("ibiza", "Ibiza", "beach_seaside"),
  city("bled", "Bled", "nature_adventure"),
];

const fetchMock = vi.fn();
const respond = (items: unknown[]) => ({ ok: true, json: async () => ({ items }) });

beforeEach(() => {
  fetchMock.mockReset().mockResolvedValue(respond(catalog));
  vi.stubGlobal("fetch", fetchMock);
});

const list = () => screen.findByRole("list", { name: "Cities" });
const listed = async () =>
  within(await list())
    .getAllByRole("button")
    .map((button) => button.textContent);

describe("DestinationsExplorer", () => {
  it("loads the public catalog and lists the cities alphabetically", async () => {
    render(<DestinationsExplorer />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading cities");
    expect(await listed()).toEqual([
      expect.stringContaining("Bled"),
      expect.stringContaining("Ibiza"),
      expect.stringContaining("Paris"),
    ]);
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/destinations$/);
    expect(fetchMock.mock.calls[0][1].headers).not.toHaveProperty("Authorization");
  });

  it("filters the list and the markers together", async () => {
    render(<DestinationsExplorer />);
    await list();
    await userEvent.click(screen.getByRole("button", { name: "Beach and seaside" }));

    expect(await listed()).toEqual([expect.stringContaining("Ibiza")]);
    expect(screen.getByRole("status")).toHaveTextContent("1 city");
    expect(screen.queryByRole("button", { name: "Marker Paris" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "All cities" }));
    expect(await listed()).toHaveLength(3);
  });

  it("keeps the list and the map selection in step", async () => {
    render(<DestinationsExplorer />);
    const cities = await list();

    await userEvent.click(within(cities).getByRole("button", { name: /Paris/ }));
    expect(screen.getByTestId("map")).toHaveAttribute("data-selected", "paris");
    expect(screen.getByRole("link", { name: /Explore Paris places/ })).toHaveAttribute(
      "href",
      "/destinations/paris",
    );

    await userEvent.click(screen.getByRole("button", { name: "Marker Bled" }));
    expect(within(cities).getByRole("button", { name: /Bled/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(within(cities).getByRole("button", { name: /Paris/ })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("offers another try when the catalog cannot be loaded", async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, status: 503 });
    render(<DestinationsExplorer />);

    expect(await screen.findByRole("alert")).toHaveTextContent("We could not load the cities.");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await listed()).toHaveLength(3);
  });

  it("says when the catalog is empty", async () => {
    fetchMock.mockResolvedValue(respond([]));
    render(<DestinationsExplorer />);
    expect(await screen.findByText(/no cities to show/)).toBeInTheDocument();
  });
});
