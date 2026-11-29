"""Prepares the taxi zone polygons for the web map: merges duplicate ids, simplifies, rounds coordinates.

Input: the GeoJSON export of "NYC Taxi Zones" from NYC Open Data (dataset 8meu-9t5y), in longitude / latitude.
Output: web/data/zones.geojson with the properties id, zone and borough.

Usage: python scripts/prepare_zones.py path/to/taxi_zones.geojson
"""

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "web" / "data" / "zones.geojson"
TOLERANCE = 0.00015  # degrees (about 15 meters), larger values give smaller files
DECIMALS = 5


def point_line_distance(p, a, b) -> float:
    """Distance from point p to the segment a-b, in degrees."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return ((px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2) ** 0.5


def simplify(points: list, tolerance: float) -> list:
    """Douglas-Peucker simplification of a list of points (iterative)."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        far_index, far_distance = None, 0.0
        for i in range(start + 1, end):
            d = point_line_distance(points[i], points[start], points[end])
            if d > far_distance:
                far_index, far_distance = i, d
        if far_index is not None and far_distance > tolerance:
            keep[far_index] = True
            stack.append((start, far_index))
            stack.append((far_index, end))
    return [p for p, k in zip(points, keep) if k]


def simplify_ring(ring: list) -> list:
    """Simplifies a closed ring and keeps it valid (at least 4 points)."""
    points = [(float(x), float(y)) for x, y in ring]
    result = simplify(points, TOLERANCE)
    if len(result) < 4:
        result = points
    return [[round(x, DECIMALS), round(y, DECIMALS)] for x, y in result]


def main(source: Path) -> None:
    data = json.loads(source.read_text(encoding="utf-8"))
    merged: dict[int, dict] = {}
    for feature in data["features"]:
        props = feature["properties"]
        zone_id = int(props["locationid"])
        polygons = [[simplify_ring(ring) for ring in polygon] for polygon in feature["geometry"]["coordinates"]]
        if zone_id in merged:
            merged[zone_id]["polygons"].extend(polygons)
        else:
            merged[zone_id] = {"zone": props["zone"], "borough": props["borough"], "polygons": polygons}

    features = [
        {
            "type": "Feature",
            "properties": {"id": zone_id, "zone": item["zone"], "borough": item["borough"]},
            "geometry": {"type": "MultiPolygon", "coordinates": item["polygons"]},
        }
        for zone_id, item in sorted(merged.items())
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")), encoding="utf-8")

    points = sum(len(ring) for f in features for polygon in f["geometry"]["coordinates"] for ring in polygon)
    print(f"{len(features)} zones, {points:,} points, {OUT.stat().st_size / 1e6:.2f} MB -> {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
