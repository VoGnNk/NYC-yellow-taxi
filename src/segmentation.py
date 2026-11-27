"""Final trip segmentation model: preprocessing + K-Means with named segments."""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.clustering import run_kmeans
from src.features import build_variant_preprocessor

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"

# Columns the model needs for the `base` variant
REQUIRED_COLUMNS = ["duration_min", "avg_speed_mph"]

# Segments are numbered by the median duration of their trips (0 = shortest), see fit_segmentation
BASE_K3_NAMES = [
    "Short trips in Manhattan",
    "Slow trips through the centre",
    "Long trips, airports and tolls common",
]


def fit_segmentation(
    df: pd.DataFrame,
    variant: str = "base",
    k: int = 3,
    clip_quantiles: tuple[float, float] | None = (0.005, 0.995),
    log_speed: bool = True,
    random_state: int = 42,
) -> dict:
    """Fits the preprocessing and K-Means on the rows of df and returns the model as a dict.

    Segments are numbered by the median trip duration of the cluster (0 = shortest), so the numbering
    does not depend on the random start of K-Means. Names are given for the `base` variant with k = 3,
    other settings get generic names.
    """
    preprocessor = build_variant_preprocessor(variant, clip_quantiles=clip_quantiles, log_speed=log_speed).fit(df)
    X = preprocessor.transform(df).to_numpy(dtype=float)
    kmeans = run_kmeans(X, k, random_state=random_state)

    median_duration = df["duration_min"].groupby(kmeans.labels_).median().sort_values()
    cluster_to_segment = {int(cluster): segment for segment, cluster in enumerate(median_duration.index)}
    names = BASE_K3_NAMES if (variant == "base" and k == 3) else [f"Segment {i}" for i in range(k)]

    return {
        "variant": variant,
        "k": k,
        "preprocessor": preprocessor,
        "kmeans": kmeans,
        "cluster_to_segment": cluster_to_segment,
        "segment_names": list(names),
    }


def predict_segments(model: dict, df: pd.DataFrame) -> np.ndarray:
    """Segment number of every row (0 = shortest trips).

    Rows with missing or negative values in the required columns cannot be scaled and get -1.
    """
    values = df[REQUIRED_COLUMNS]
    usable = (values.notna().all(axis=1) & (values >= 0).all(axis=1)).to_numpy()

    segments = np.full(len(df), -1, dtype=int)
    if usable.any():
        X = model["preprocessor"].transform(df.loc[usable]).to_numpy(dtype=float)
        clusters = model["kmeans"].predict(X)
        segments[usable] = [model["cluster_to_segment"][int(c)] for c in clusters]
    return segments


def save_model(model: dict, path: Path | None = None) -> Path:
    """Saves the model with joblib and returns the path."""
    path = Path(path) if path is not None else MODELS_DIR / f"segmentation_{model['variant']}_k{model['k']}.joblib"
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)
    return path


def load_model(path: Path) -> dict:
    """Loads a model saved with save_model."""
    return joblib.load(path)
