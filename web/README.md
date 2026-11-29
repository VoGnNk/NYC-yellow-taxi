# Cab Types: the website

A static website: plain HTML, CSS and JavaScript modules, no build step, no backend.
It shows the three types of yellow taxi rides on a map of taxi zones, lets you check a single ride, and can read a CSV file of rides in the browser.

## Run it on your computer

```bash
cd web
python -m http.server 8000
```

Open http://localhost:8000. The page must be opened through a server (not by double-clicking the file), because it loads JSON files.
The map and the basemap need an internet connection (MapLibre is loaded from unpkg, the basemap tiles from OpenFreeMap).

## Put it on Vercel

Import the repository on Vercel, set **Root Directory** to `web`, and keep the framework preset on **Other**. There is nothing to build.

## What is in the folder

| Path | What it is |
|---|---|
| `index.html`, `css/style.css` | the page and its design |
| `js/main.js` | starts the page and connects everything |
| `js/map.js` | the map: OpenFreeMap basemap (free, no key) with the taxi zones on top |
| `js/modes.js` | what can be shown on the map and how it is colored |
| `js/model.js` | the segmentation model in JavaScript |
| `js/stats.js`, `js/upload.js` | counting rides per zone, reading a CSV file |
| `js/ui.js` | cards, legend, tooltip, zone panel |
| `data/model.json` | the model: scaling parameters and cluster centers |
| `data/segments.json` | typical ride of every type |
| `data/zone_stats.json` | statistics of every pickup zone (all rides, January-June 2026) |
| `data/zones.geojson` | zone borders (NYC Open Data, simplified) |
| `data/sample_trips.csv` | an example file with 5,000 rides |

## Rebuild the data

The files in `data/` are made by two scripts from the project root:

```bash
python scripts/prepare_zones.py path/to/taxi_zones.geojson
python scripts/build_site_data.py
```

The first one simplifies the zone borders (the GeoJSON export of *NYC Taxi Zones* from NYC Open Data).
The second one needs the TLC files in `data/raw/` and the saved model from notebook 05.
