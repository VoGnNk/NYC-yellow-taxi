"""Loading and basic cleaning of TLC data."""

from pathlib import Path

import pandas as pd

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

# Columns dropped on load: 'request_source' exists only in the latest month and is not in the data dictionary
DROP_COLUMNS = ["request_source"]


def load_yellow_trips(
    months: list[str],
    raw_dir: Path = RAW_DIR,
    columns: list[str] | None = None,
    sample_per_month: int | None = None,
    random_state: int = 42,
) -> pd.DataFrame:
    """Reads parquet files for the given months, e.g. ['2026-01', '2026-02'].

    columns: read only these columns (saves memory).
    sample_per_month: keep a random sample of this many rows from each month,
    so the months stay balanced and the result fits in memory.
    """
    frames = []
    for m in months:
        df = pd.read_parquet(raw_dir / f"yellow_tripdata_{m}.parquet", columns=columns)
        df = df.drop(columns=[c for c in DROP_COLUMNS if c in df.columns])
        if sample_per_month is not None and len(df) > sample_per_month:
            df = df.sample(n=sample_per_month, random_state=random_state)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def load_zone_lookup(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    """TLC zone lookup table (taxi_zone_lookup.csv)."""
    return pd.read_csv(raw_dir / "taxi_zone_lookup.csv")


def add_zone_names(trips: pd.DataFrame, zones: pd.DataFrame) -> pd.DataFrame:
    """Joins borough and zone name for pickup and dropoff locations.
    Uses left joins, so trips with unknown zone IDs are kept with NaN names."""
    zone_cols = zones[["LocationID", "Borough", "Zone"]]
    pu = zone_cols.rename(columns={"LocationID": "PULocationID", "Borough": "PU_Borough", "Zone": "PU_Zone"})
    do = zone_cols.rename(columns={"LocationID": "DOLocationID", "Borough": "DO_Borough", "Zone": "DO_Zone"})
    return trips.merge(pu, on="PULocationID", how="left").merge(do, on="DOLocationID", how="left")


def clean_trips(
    df: pd.DataFrame,
    start: str = "2026-01-01",
    end: str = "2026-07-01",
    duration_range: tuple[float, float] = (1.0, 180.0),
    distance_range: tuple[float, float] = (0.1, 100.0),
    max_speed_mph: float = 80.0,
) -> pd.DataFrame:
    """Basic cleaning for clustering. Expects duration_min and avg_speed_mph
    (see add_time_features and add_speed in src/features.py).

    Keeps trips that start inside [start, end), have a plausible duration (minutes) and
    distance (miles), a positive fare, and an average speed of at most max_speed_mph.
    Rows with missing values in the checked columns are dropped.
    """
    mask = (
        df["tpep_pickup_datetime"].between(start, end, inclusive="left")
        & df["duration_min"].between(*duration_range)
        & df["trip_distance"].between(*distance_range)
        & (df["fare_amount"] > 0)
        & (df["avg_speed_mph"] <= max_speed_mph)
    )
    return df[mask].copy()
