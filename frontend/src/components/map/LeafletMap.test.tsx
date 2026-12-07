import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import LeafletMap from "./LeafletMap";
import type { MapMarker, MarkerCategory } from "./types";

const categories: Record<string, MarkerCategory> = {
  city: { label: "City break", color: "lagoon" },
  beach: { label: "Beach", color: "sun" },
};

const markers: MapMarker[] = [
  {
    id: "paris",
    latitude: 48.85,
    longitude: 2.35,
    title: "Paris",
    category: "city",
    subtitle: "France",
    description: "Boulevards and museums.",
  },
  {
    id: "ibiza",
    latitude: 38.9,
    longitude: 1.43,
    title: "Ibiza",
    category: "beach",
    link: { href: "https://example.com", label: "Official site" },
  },
];

// jsdom has no layout, so give the map a size for Leaflet to request tiles.
beforeAll(() => {
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(800);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(500);
});
afterAll(() => vi.restoreAllMocks());

const renderMap = (props: Partial<Parameters<typeof LeafletMap>[0]> = {}) =>
  render(<LeafletMap label="Test map" markers={markers} categories={categories} {...props} />);

describe("LeafletMap", () => {
  it("shows a named marker in its category color for each place", () => {
    renderMap();

    expect(screen.getByRole("region", { name: "Test map" })).toBeInTheDocument();
    expect(screen.getByTitle("Paris, City break")).toHaveClass("text-lagoon");
    expect(screen.getByTitle("Ibiza, Beach")).toHaveClass("text-sun");
  });

  it("keeps the attribution visible", () => {
    renderMap();
    expect(screen.getByRole("link", { name: "OpenStreetMap" })).toBeInTheDocument();
  });

  it("opens a popup with the details and reports the selection", async () => {
    const onSelect = vi.fn();
    renderMap({ onSelect });
    await userEvent.click(screen.getByTitle("Paris, City break"));

    expect(onSelect).toHaveBeenCalledWith("paris");
    expect(await screen.findByText("City break, France")).toBeInTheDocument();
    expect(screen.getByText("Boulevards and museums.")).toBeInTheDocument();
  });

  it("opens the popup of the selected marker", async () => {
    renderMap({ selectedId: "ibiza" });

    expect(await screen.findByRole("link", { name: "Official site" })).toHaveAttribute(
      "href",
      "https://example.com",
    );
    expect(screen.getByTitle("Ibiza, Beach")).toHaveClass("map-pin--selected");
  });

  it("keeps the new selection when the previous popup closes", async () => {
    function Controlled() {
      const [selected, setSelected] = useState<string | null>(null);
      return (
        <>
          <button onClick={() => setSelected("paris")}>Pick Paris</button>
          <button onClick={() => setSelected("ibiza")}>Pick Ibiza</button>
          <output>{selected ?? "none"}</output>
          <LeafletMap
            label="Test map"
            markers={markers}
            categories={categories}
            selectedId={selected}
            onSelect={setSelected}
          />
        </>
      );
    }
    const { container } = render(<Controlled />);
    const current = () => container.querySelector("output");

    for (const name of ["Paris", "Ibiza", "Paris"]) {
      await userEvent.click(screen.getByRole("button", { name: `Pick ${name}` }));
      await waitFor(() => expect(current()).toHaveTextContent(name.toLowerCase()));
    }
  });

  it("renders with no markers", () => {
    renderMap({ markers: [] });
    expect(screen.getByRole("region", { name: "Test map" })).toBeInTheDocument();
  });

  it("says so when the background tiles cannot load, and keeps the markers", async () => {
    const { container } = renderMap();
    const tiles = () => container.querySelectorAll("img.leaflet-tile");
    await waitFor(() => expect(tiles().length).toBeGreaterThan(0));

    tiles().forEach((tile) => fireEvent.error(tile));

    expect(await screen.findByText(/map background could not be loaded/)).toBeInTheDocument();
    expect(screen.getByTitle("Paris, City break")).toBeInTheDocument();
  });

  it("numbers stops, draws a route line, and selects repeated visits independently in itinerary mode", async () => {
    const onSelect = vi.fn();
    const itineraryMarkers: MapMarker[] = [
      {
        id: "item-1",
        latitude: 48.85,
        longitude: 2.35,
        title: "Louvre Museum",
        category: "city",
        subtitle: "09:30–11:00",
        order: 1,
      },
      {
        id: "item-2",
        latitude: 48.85,
        longitude: 2.35,
        title: "Louvre Museum",
        category: "city",
        subtitle: "15:00–16:30",
        order: 2,
      },
    ];
    const { container, rerender } = render(
      <LeafletMap
        label="Test map"
        mode="itinerary"
        markers={itineraryMarkers}
        categories={categories}
        onSelect={onSelect}
      />,
    );

    const first = screen.getByTitle("1. Louvre Museum, City break");
    const second = screen.getByTitle("2. Louvre Museum, City break");
    expect(first).toHaveTextContent("1");
    expect(second).toHaveTextContent("2");
    expect(container.querySelector(".leaflet-overlay-pane svg path")).toBeInTheDocument();

    await userEvent.click(first);
    expect(onSelect).toHaveBeenCalledWith("item-1");

    rerender(
      <LeafletMap
        label="Test map"
        mode="itinerary"
        markers={itineraryMarkers}
        categories={categories}
        selectedId="item-2"
        onSelect={onSelect}
      />,
    );

    expect(first).not.toHaveClass("map-pin--selected");
    expect(second).toHaveClass("map-pin--selected");
    expect(await screen.findByText("Stop 2")).toBeInTheDocument();
  });
});
