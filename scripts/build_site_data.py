"""Builds the data files for the website (web/data/).

- model.json: the segmentation model (scaling parameters, cluster centers, names) for use in the browser;
- segments.json: profiles of the three segments;
- zone_stats.json: statistics of every pickup zone, computed on all trips of the six months;
- sample_trips.csv: 5,000 random trips in the TLC column names, to try the upload.

Needs the monthly TLC files in data/raw/, the saved model (notebook 05) and reports/segment_profiles.csv.
Usage: python scripts/build_site_data.py [--expected path]   (--expected also saves the segments predicted by Python for a test)
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data import clean_trips  # noqa: E402
from src.segmentation import MODELS_DIR, load_model, predict_segments  # noqa: E402

RAW = ROOT / "data" / "raw"
WEB_DATA = ROOT / "web" / "data"
MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
COLUMNS = ["tpep_pickup_datetime", "tpep_dropoff_datetime", "trip_distance", "fare_amount", "PULocationID", "DOLocationID"]

# Zones that share their polygon with another zone on the map
ALIASES = {57: 56, 104: 103, 105: 103}
AIRPORT_IDS = [1, 132, 138]  # Newark, JFK, LaGuardia
SAMPLE_ROWS_PER_MONTH = 834
SEED = 42

TAGLINES = [
    "Quick hops inside Manhattan, mostly in the evening and at night.",
    "Slow rides through busy Midtown, mostly on weekday afternoons.",
    "Longer and faster rides with tolls. Airports are common.",
]


def write_json(name: str, payload: dict) -> None:
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    path = WEB_DATA / name
    path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"  {name}: {path.stat().st_size / 1e3:.1f} KB")


def export_model(model: dict) -> None:
    """Parameters of the model as plain numbers: clip, log1p, robust scaling, nearest center."""
    pipeline = model["preprocessor"].named_transformers_["log_robust"]
    clip, robust = pipeline.named_steps["clip"], pipeline.named_steps["robust"]
    k = model["k"]
    write_json("model.json", {
        "name": f"{model['variant']}, k = {k}",
        "trained_on": model.get("trained_on", ""),
        "features": list(model["preprocessor"].get_feature_names_out()),
        "clip": {"lower": clip.lower_.tolist(), "upper": clip.upper_.tolist()},
        "robust": {"center": robust.center_.tolist(), "scale": robust.scale_.tolist()},
        "centers": model["kmeans"].cluster_centers_.tolist(),
        "cluster_to_segment": [model["cluster_to_segment"][c] for c in range(k)],
        "segment_names": model["segment_names"],
        "cleaning": {"duration_min": [1, 180], "distance_mi": [0.1, 100], "max_speed_mph": 80},
    })


def export_segments() -> None:
    profiles = pd.read_csv(ROOT / "reports" / "segment_profiles.csv", index_col=0)
    segments = []
    for i, (name, row) in enumerate(profiles.iterrows()):
        segments.append({
            "id": i,
            "name": name,
            "tagline": TAGLINES[i],
            "share": float(row["share"]),
            "duration_min": float(row["median_duration_min"]),
            "distance_mi": float(row["median_distance_mi"]),
            "speed_mph": float(row["median_speed_mph"]),
            "fare": float(row["median_fare"]),
            "toll_share": float(row["toll_share"]),
            "airport_share": float(row["airport_share"]),
            "manhattan_pickup_share": float(row["pu_manhattan_share"]),
            "weekend_share": float(row["weekend_share"]),
            "night_share": float(row["night_share"]),
            "peak_hour": int(row["peak_hour"]),
        })
    write_json("segments.json", {"segments": segments})


def read_month(month: str, model: dict) -> pd.DataFrame:
    """One cleaned month with the segment of every trip."""
    df = pd.read_parquet(RAW / f"yellow_tripdata_{month}.parquet", columns=COLUMNS)
    duration = (df["tpep_dropoff_datetime"] - df["tpep_pickup_datetime"]).dt.total_seconds() / 60
    df["duration_min"] = duration
    df["avg_speed_mph"] = np.where(duration > 0, df["trip_distance"] / duration * 60, np.nan)
    total = len(df)
    df = clean_trips(df)
    df["segment"] = predict_segments(model, df)
    df = df[df["segment"] >= 0].copy()
    df.attrs["total_rows"] = total
    return df


def main(expected_path: Path | None) -> None:
    started = time.time()
    model = load_model(MODELS_DIR / "segmentation_base_k3.joblib")
    export_model(model)
    export_segments()

    k = model["k"]
    totals = {"rows": 0, "used": 0}
    parts = {"n": [], "seg": [], "hour": [], "air": [], "sums": [], "en": [], "ehour": []}
    samples = []

    for month in MONTHS:
        df = read_month(month, model)
        totals["rows"] += df.attrs["total_rows"]
        totals["used"] += len(df)

        pu = df["PULocationID"].replace(ALIASES)
        do = df["DOLocationID"].replace(ALIASES)
        df = df.assign(pu=pu, do=do, hour=df["tpep_pickup_datetime"].dt.hour, end_hour=df["tpep_dropoff_datetime"].dt.hour)
        df["is_airport"] = pu.isin(AIRPORT_IDS) | do.isin(AIRPORT_IDS)

        parts["n"].append(df.groupby("pu").size())
        parts["seg"].append(df.groupby(["pu", "segment"]).size().unstack(fill_value=0).reindex(columns=range(k), fill_value=0))
        parts["hour"].append(df.groupby(["pu", "hour"]).size().unstack(fill_value=0).reindex(columns=range(24), fill_value=0))
        parts["air"].append(df[df["is_airport"]].groupby("pu").size())
        parts["sums"].append(df.groupby("pu")[["fare_amount", "duration_min", "trip_distance"]].sum())
        parts["en"].append(df.groupby("do").size())
        parts["ehour"].append(df.groupby(["do", "end_hour"]).size().unstack(fill_value=0).reindex(columns=range(24), fill_value=0))

        sample = df.sample(n=min(SAMPLE_ROWS_PER_MONTH, len(df)), random_state=SEED)
        samples.append(sample)
        print(f"  {month}: {len(df):,} trips used, {totals['rows']:,} read so far, {time.time() - started:.0f} s")
        del df

    def total(items):
        out = items[0]
        for item in items[1:]:
            out = out.add(item, fill_value=0)
        return out

    n, seg, hour, air, sums, ends, end_hour = (total(parts[key]) for key in ("n", "seg", "hour", "air", "sums", "en", "ehour"))

    # A zone can have drop-offs without any pickups, so the zones are the union of both
    ids = n.index.union(ends.index)
    n, seg, hour, air, sums, ends, end_hour = (
        item.reindex(ids, fill_value=0) for item in (n, seg, hour, air, sums, ends, end_hour)
    )

    zones = {}
    for zone_id in ids:
        if not 1 <= zone_id <= 263:
            continue  # unknown zone (264) and outside of NYC (265) are not on the map
        count = int(n[zone_id])
        zones[str(int(zone_id))] = {
            "n": count,
            "seg": [int(v) for v in seg.loc[zone_id]],
            "hour": [int(v) for v in hour.loc[zone_id]],
            "air": int(air[zone_id]),
            "fare": round(float(sums.loc[zone_id, "fare_amount"]) / count, 2) if count else None,
            "dur": round(float(sums.loc[zone_id, "duration_min"]) / count, 2) if count else None,
            "dist": round(float(sums.loc[zone_id, "trip_distance"]) / count, 3) if count else None,
            "en": int(ends[zone_id]),
            "ehour": [int(v) for v in end_hour.loc[zone_id]],
        }

    on_map = sum(z["n"] for z in zones.values())
    write_json("zone_stats.json", {
        "meta": {
            "period": "January-June 2026",
            "trips_read": int(totals["rows"]),
            "trips_used": int(totals["used"]),
            "trips_on_map": int(on_map),
            "segment_totals": [int(v) for v in seg.sum()],
            "airport_ids": AIRPORT_IDS,
            "aliases": {str(k_): v for k_, v in ALIASES.items()},
        },
        "zones": zones,
    })

    sample = pd.concat(samples).sample(frac=1, random_state=SEED)[COLUMNS]
    for column in ("tpep_pickup_datetime", "tpep_dropoff_datetime"):
        sample[column] = sample[column].dt.strftime("%Y-%m-%d %H:%M:%S")
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    sample.to_csv(WEB_DATA / "sample_trips.csv", index=False)
    print(f"  sample_trips.csv: {(WEB_DATA / 'sample_trips.csv').stat().st_size / 1e3:.1f} KB, {len(sample):,} rows")

    if expected_path is not None:
        expected = pd.concat(samples).sample(frac=1, random_state=SEED)["segment"]
        expected.to_csv(expected_path, index=False, header=["segment"])
        print("  expected segments saved to", expected_path)

    print(f"done in {time.time() - started:.0f} s")


if __name__ == "__main__":
    expected = Path(sys.argv[sys.argv.index("--expected") + 1]) if "--expected" in sys.argv else None
    main(expected)
