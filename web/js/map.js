// The map: a free OpenFreeMap basemap (streets, parks, water, buildings) with the taxi zones on top.
// MapLibre GL JS is loaded in index.html and available as `maplibregl`.

import { NO_DATA_COLOR, mixColors } from "./modes.js";

const ANIMATION_MS = 450;

const BASEMAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";
const NYC_BOUNDS = [[-74.12, 40.56], [-73.72, 40.91]];

export class ZoneMap {
  /** handlers: onHover(zoneId | null, point) and onSelect(zoneId). */
  constructor(container, geojson, handlers) {
    this.geojson = geojson;
    this.handlers = handlers;
    this.ready = false;
    this.hoverId = null;

    this.map = new maplibregl.Map({
      container,
      style: BASEMAP_STYLE,
      bounds: NYC_BOUNDS,
      fitBoundsOptions: { padding: 8 },
      // The view stays on New York: no zooming out to other countries, no panning far away
      minZoom: 9.6,
      maxZoom: 16,
      maxBounds: [[-74.45, 40.42], [-73.45, 41.05]],
      attributionControl: { compact: true },
    });
    this.map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    this.map.on("load", () => this.#addZones());
  }

  #addZones() {
    const { map } = this;
    // Fit the city into the box once the real size of the box is known
    map.resize();
    map.fitBounds(NYC_BOUNDS, { padding: 12, animate: false });
    // promoteId lets the colors be changed one zone at a time (feature-state), which is cheap enough to animate
    map.addSource("zones", { type: "geojson", data: this.geojson, promoteId: "id" });

    // Zones go under the labels of the basemap, so street and place names stay readable
    const firstLabel = map.getStyle().layers.find((layer) => layer.type === "symbol")?.id;
    map.addLayer({ id: "zones-fill", type: "fill", source: "zones", paint: { "fill-color": ["coalesce", ["feature-state", "color"], ["get", "color"]], "fill-opacity": 0.58 } }, firstLabel);
    map.addLayer({
      id: "zones-line", type: "line", source: "zones",
      paint: { "line-color": "#ffffff", "line-opacity": 0.9, "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.4, 13, 1.4] },
    }, firstLabel);
    for (const [id, width] of [["zones-hover", 2], ["zones-selected", 3.2]]) {
      map.addLayer({
        id, type: "line", source: "zones", filter: ["==", ["get", "id"], -1],
        paint: { "line-color": "#201B0E", "line-width": width },
      }, firstLabel);
    }

    map.on("mousemove", "zones-fill", (event) => {
      const id = event.features[0].properties.id;
      if (id !== this.hoverId) {
        this.hoverId = id;
        map.setFilter("zones-hover", ["==", ["get", "id"], id]);
      }
      map.getCanvas().style.cursor = "pointer";
      this.handlers.onHover(id, event.point);
    });
    map.on("mouseleave", "zones-fill", () => {
      this.hoverId = null;
      map.setFilter("zones-hover", ["==", ["get", "id"], -1]);
      map.getCanvas().style.cursor = "";
      this.handlers.onHover(null, null);
    });
    map.on("click", "zones-fill", (event) => this.handlers.onSelect(event.features[0].properties.id));

    this.ready = true;
    if (this.shown) for (const [id, color] of this.shown) map.setFeatureState({ source: "zones", id }, { color });
  }

  /** Colors the zones (coloring comes from buildColoring in modes.js). With `animate` the colors fade to the new ones. */
  setColors(colors, animate = false) {
    const from = new Map();
    for (const feature of this.geojson.features) {
      const id = feature.properties.id;
      from.set(id, this.shown?.get(id) ?? feature.properties.color ?? NO_DATA_COLOR);
      feature.properties.color = colors.get(id) ?? NO_DATA_COLOR;
    }
    const target = new Map(this.geojson.features.map((f) => [f.properties.id, f.properties.color]));
    cancelAnimationFrame(this.frame);

    const paint = (current) => {
      this.shown = current;
      if (!this.ready) return;
      for (const [id, color] of current) this.map.setFeatureState({ source: "zones", id }, { color });
    };
    if (!animate || !this.ready) {
      paint(target);
      return;
    }
    const started = performance.now();
    const step = (now) => {
      const t = Math.min((now - started) / ANIMATION_MS, 1);
      paint(new Map([...target].map(([id, color]) => [id, mixColors(from.get(id), color, t)])));
      if (t < 1) this.frame = requestAnimationFrame(step);
    };
    this.frame = requestAnimationFrame(step);
  }

  select(id) {
    if (this.ready) this.map.setFilter("zones-selected", ["==", ["get", "id"], id ?? -1]);
  }
}
