import React, { useEffect, useState } from 'react';
import { MapContainer, TileLayer, Marker, GeoJSON } from 'react-leaflet';
import { pinIcon, homeIcon, useMapTiles } from './mapSetup';
import { listBoundaryMapFeatures } from '../../services/jurisdictionService';

/**
 * MapPreview
 * A small, still map of a chosen spot, shown in forms instead of the full
 * picker. It cannot be dragged or zoomed: clicking it calls onClick (which
 * opens the map pop-up).
 *
 * Props: latitude, longitude, onClick, label (for screen readers), home (house pin), showBoundaries
 */
export default function MapPreview({
  latitude,
  longitude,
  onClick,
  label = 'Change the spot on the map',
  home = false,
  showBoundaries = false,
}) {
  const tiles = useMapTiles();
  const position = [Number(latitude), Number(longitude)];
  const [boundaries, setBoundaries] = useState([]);

  useEffect(() => {
    if (!showBoundaries) return undefined;
    let cancelled = false;
    listBoundaryMapFeatures().then((res) => {
      if (!cancelled && res.ok && Array.isArray(res.data)) {
        setBoundaries(res.data);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [showBoundaries]);

  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      className="relative isolate block w-full h-32 sm:h-36 rounded-2xl overflow-hidden border border-border shadow-xs cursor-pointer group focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none"
    >
      <MapContainer
        // A new map for a new spot: the preview never pans by itself.
        key={position.join(',')}
        center={position}
        zoom={16}
        className={`h-full w-full pointer-events-none ${tiles.styled ? 'cf-styled' : ''}`}
        dragging={false}
        zoomControl={false}
        scrollWheelZoom={false}
        doubleClickZoom={false}
        touchZoom={false}
        keyboard={false}
      >
        {/* The map credit stays: the tile providers require it on every map. */}
        <TileLayer key={tiles.url} url={tiles.url} attribution={tiles.attribution} />
        {boundaries.map((b) => (
          <GeoJSON
            key={`${b.jurisdiction_id}-v${b.boundary_version}`}
            data={b.geojson}
            interactive={false}
            pathOptions={{
              color: b.color_hex || '#059669',
              weight: 2,
              opacity: 0.85,
              fillColor: b.color_hex || '#059669',
              fillOpacity: 0.14,
            }}
          />
        ))}
        <Marker position={position} icon={home ? homeIcon : pinIcon()} interactive={false} keyboard={false} />
      </MapContainer>
      <span className="absolute inset-0 z-[500] bg-transparent group-hover:bg-stone-900/10 transition-colors" aria-hidden="true" />
    </button>
  );
}
