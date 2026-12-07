"use client";

import "leaflet/dist/leaflet.css";
import "./map.css";

import { latLngBounds, type Marker as LeafletMarker } from "leaflet";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";

import { StatusMessage } from "@/components/ui/StatusMessage";
import { cn } from "@/lib/cn";

import { TILE_ATTRIBUTION, TILE_URL } from "./map-config";
import { markerIcon } from "./marker-icon";
import type { MapBounds, MapMarker, MapViewProps, MarkerCategory } from "./types";

const WORLD_CENTER: [number, number] = [30, 10];
const WORLD_BOUNDS: MapBounds = [
  [-85, -180],
  [85, 180],
];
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

  return (
    <TileLayer
      url={TILE_URL}
      attribution={TILE_ATTRIBUTION}
      noWrap
      bounds={WORLD_BOUNDS}
      eventHandlers={handlers}
    />
  );
}

/** Keeps the world tall enough to fill the viewport vertically so polar sky-blue gaps cannot appear. */
function ClampWorldZoom() {
  const map = useMap();

  useEffect(() => {
    function syncMinZoom() {
      const height = map.getSize().y;
      const minVerticalZoom = height > 512 ? 2 : 1;
      map.setMinZoom(minVerticalZoom);
      if (map.getZoom() < minVerticalZoom) {
        map.setZoom(minVerticalZoom, { animate: false });
      }
    }

    syncMinZoom();
    map.on("resize", syncMinZoom);
    return () => {
      map.off("resize", syncMinZoom);
    };
  }, [map]);

  return null;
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
  const key = focus ? focus.join() : markers.map((marker) => marker.id).join("|");

  useEffect(() => {
    if (focus) {
      map.fitBounds(focus, { animate: false });
    } else if (markers.length > 0) {
      const bounds = latLngBounds(markers.map((m) => [m.latitude, m.longitude]));
      map.fitBounds(bounds, { padding: [24, 24], maxZoom, animate: false });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` stands for what is shown
  }, [map, key, maxZoom]);

  return null;
}

type PinProps = {
  marker: MapMarker;
  category: MarkerCategory | undefined;
  selected: boolean;
  selectedZoom: number;
  /** The current selection, already up to date while popups open and close. */
  selectedRef: RefObject<string | null>;
  onSelect?: (id: string | null) => void;
};

function Pin({ marker, category, selected, selectedZoom, selectedRef, onSelect }: PinProps) {
  const map = useMap();
  const ref = useRef<LeafletMarker>(null);
  const color = category?.color ?? "lagoon";
  const icon = useMemo(() => markerIcon(color, selected), [color, selected]);
  const name = category ? `${marker.title}, ${category.label}` : marker.title;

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
        maxBounds={WORLD_BOUNDS}
        maxBoundsViscosity={1.0}
        className="voyage-map rounded-card h-full w-full"
      >
        <ClampWorldZoom />
        <BaseMap onFailureChange={setTilesFailed} />
        <FitView markers={markers} focus={focus} maxZoom={selectedZoom} />
        {markers.map((marker) => (
          <Pin
            key={marker.id}
            marker={marker}
            category={categories[marker.category]}
            selected={marker.id === selectedId}
            selectedZoom={selectedZoom}
            selectedRef={selectedRef}
            onSelect={onSelect}
          />
        ))}
      </MapContainer>
      {tilesFailed && (
        <StatusMessage
          tone="warning"
          className="pointer-events-none absolute inset-x-3 top-3 z-1000 ml-12"
        >
          The map background could not be loaded. The markers still work.
        </StatusMessage>
      )}
    </div>
  );
}
