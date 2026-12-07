"use client";

import "leaflet/dist/leaflet.css";
import "./map.css";

import { latLngBounds, type Marker as LeafletMarker } from "leaflet";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from "react-leaflet";

import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";

import { TILE_ATTRIBUTION, TILE_URL } from "./map-config";
import { markerIcon } from "./marker-icon";
import type { MapBounds, MapMarker, MapViewProps, MarkerCategory } from "./types";

const WORLD_CENTER: [number, number] = [30, 10];
const DEFAULT_SELECTED_ZOOM = 6;

/** Reports whether the background map is unavailable. Markers and popups work either way. */
function BaseMap({ onFailureChange }: { onFailureChange: (failed: boolean) => void }) {
  const counts = useRef({ loaded: 0, failed: 0 });
  const handlers = useMemo(
    () => ({
      loading: () => {
        counts.current = { loaded: 0, failed: 0 };
      },
      tileload: () => {
        counts.current.loaded += 1;
        onFailureChange(false);
      },
      tileerror: () => {
        counts.current.failed += 1;
      },
      // Fires once every requested tile has either loaded or failed.
      load: () => {
        const { loaded, failed } = counts.current;
        if (failed > 0 && loaded === 0) onFailureChange(true);
      },
    }),
    [onFailureChange],
  );

  return <TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} eventHandlers={handlers} />;
}

/** Shows `focus`, or else every marker, and refits when either of them changes. */
function FitView({
  markers,
  focus,
  maxZoom,
}: {
  markers: MapMarker[];
  focus?: MapBounds;
  maxZoom: number;
}) {
  const map = useMap();
  const key = focus
    ? focus.join()
    : markers.map((marker) => `${marker.id}:${marker.latitude},${marker.longitude}`).join("|");

  useEffect(() => {
    if (focus) {
      map.fitBounds(focus, { animate: false });
    } else if (markers.length > 0) {
      const bounds = latLngBounds(markers.map((m) => [m.latitude, m.longitude]));
      if (bounds.getSouthWest().equals(bounds.getNorthEast())) {
        map.setView(bounds.getCenter(), maxZoom, { animate: false });
      } else {
        map.fitBounds(bounds, { padding: [24, 24], maxZoom, animate: false });
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` stands for what is shown
  }, [map, key, maxZoom]);

  return null;
}

type PinProps = {
  marker: MapMarker;
  category: MarkerCategory | undefined;
  mode: "explore" | "itinerary";
  selected: boolean;
  selectedZoom: number;
  /** The current selection, already up to date while popups open and close. */
  selectedRef: RefObject<string | null>;
  onSelect?: (id: string | null) => void;
};

function Pin({ marker, category, mode, selected, selectedZoom, selectedRef, onSelect }: PinProps) {
  const map = useMap();
  const ref = useRef<LeafletMarker>(null);
  const color = category?.color ?? "lagoon";
  const order = mode === "itinerary" ? marker.order : undefined;
  const icon = useMemo(() => markerIcon(color, selected, order), [color, selected, order]);
  const baseName = category ? `${marker.title}, ${category.label}` : marker.title;
  const name = order !== undefined ? `${order}. ${baseName}` : baseName;

  useEffect(() => {
    if (!selected) return;
    map.setView([marker.latitude, marker.longitude], Math.max(map.getZoom(), selectedZoom), {
      animate: false,
    });
    ref.current?.openPopup();
  }, [map, selected, selectedZoom, marker.latitude, marker.longitude]);

  return (
    <Marker
      ref={ref}
      position={[marker.latitude, marker.longitude]}
      icon={icon}
      title={name}
      zIndexOffset={selected ? 1000 : 0}
      eventHandlers={{
        popupopen: () => onSelect?.(marker.id),
        // Ignore popups that close because another marker has just been selected.
        popupclose: () => {
          if (selectedRef.current === marker.id) onSelect?.(null);
        },
      }}
    >
      <Popup>
        {order !== undefined && (
          <p className="text-lagoon text-xs font-semibold tracking-wide uppercase">Stop {order}</p>
        )}
        <p className="text-base font-semibold">{marker.title}</p>
        <p className="text-ink/75">
          {[category?.label, marker.subtitle].filter(Boolean).join(", ")}
        </p>
        {marker.description && <p className="pt-2">{marker.description}</p>}
        {marker.link && (
          <p className="pt-2">
            <a href={marker.link.href}>{marker.link.label}</a>
          </p>
        )}
      </Popup>
    </Marker>
  );
}

/** Browser-only Leaflet map. Import `MapView` instead, which loads this on the client. */
export default function LeafletMap({
  label,
  markers,
  categories,
  focus,
  mode = "explore",
  selectedId = null,
  selectedZoom = DEFAULT_SELECTED_ZOOM,
  onSelect,
  className,
}: MapViewProps) {
  const [tilesFailed, setTilesFailed] = useState(false);
  const selectedRef = useRef(selectedId);

  useLayoutEffect(() => {
    selectedRef.current = selectedId;
  }, [selectedId]);

  return (
    <div role="region" aria-label={label} className={cn("relative isolate", className)}>
      <MapContainer
        center={WORLD_CENTER}
        zoom={2}
        minZoom={1}
        worldCopyJump
        className="voyage-map rounded-card h-full w-full"
      >
        <BaseMap onFailureChange={setTilesFailed} />
        <FitView markers={markers} focus={focus} maxZoom={selectedZoom} />
        {mode === "itinerary" && markers.length >= 2 && (
          <Polyline
            positions={markers.map((marker) => [marker.latitude, marker.longitude])}
            interactive={false}
            pathOptions={{ color: "#0b6e87", weight: 3, opacity: 0.75, dashArray: "6 6" }}
          />
        )}
        {markers.map((marker) => (
          <Pin
            key={marker.id}
            marker={marker}
            category={categories[marker.category]}
            mode={mode}
            selected={marker.id === selectedId}
            selectedZoom={selectedZoom}
            selectedRef={selectedRef}
            onSelect={onSelect}
          />
        ))}
      </MapContainer>
      {tilesFailed && (
        <StatusMessage tone="warning" className="absolute inset-x-3 top-3 z-1000 ml-12">
          The map background could not be loaded. The markers still work.
        </StatusMessage>
      )}
    </div>
  );
}
