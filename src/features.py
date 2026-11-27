"""Feature engineering for trip clustering."""

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, RobustScaler


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """Hour of day (plus sin/cos encoding), day of week, weekend flag, trip duration in minutes."""
    out = df.copy()
    pickup = out["tpep_pickup_datetime"]
    out["pickup_month"] = pickup.dt.month
    out["pickup_hour"] = pickup.dt.hour
    out["pickup_dow"] = pickup.dt.dayofweek  # 0 = Monday
    out["is_weekend"] = out["pickup_dow"] >= 5
    # Cyclic encoding: hour 23 is next to hour 0 (one feature expressed as two columns)
    angle = 2 * np.pi * out["pickup_hour"] / 24
    out["hour_sin"] = np.sin(angle)
    out["hour_cos"] = np.cos(angle)
    out["duration_min"] = (out["tpep_dropoff_datetime"] - pickup).dt.total_seconds() / 60
    return out


def add_speed(df: pd.DataFrame) -> pd.DataFrame:
    """Average speed in mph (distance / duration). Needs duration_min from add_time_features.
    Speed is NaN where the duration is not positive."""
    out = df.copy()
    out["avg_speed_mph"] = np.where(
        out["duration_min"] > 0, out["trip_distance"] / out["duration_min"] * 60, np.nan
    )
    return out


def add_money_features(df: pd.DataFrame) -> pd.DataFrame:
    """Money features that are not just a restatement of distance and duration.

    fare_per_mile: metered fare divided by distance (distance must be positive, see clean_trips).
    has_toll: 1 if any toll was paid on the trip, otherwise 0.
    The raw fare is not used for clustering: it is mostly determined by distance and duration.
    """
    out = df.copy()
    out["fare_per_mile"] = out["fare_amount"] / out["trip_distance"]
    out["has_toll"] = (out["tolls_amount"] > 0).astype(int)
    return out


def add_geo_features(df: pd.DataFrame) -> pd.DataFrame:
    """Coarse geography flags (0/1) from zone names and boroughs.

    Needs PU_Zone, DO_Zone, PU_Borough, DO_Borough from add_zone_names in src/data.py.
    airport_trip: pickup or dropoff in an airport zone (JFK, LaGuardia, Newark).
    pu_manhattan, do_manhattan: pickup / dropoff borough is Manhattan.
    Trips with an unknown zone get 0 in all flags.
    """
    out = df.copy()
    out["airport_trip"] = (
        out["PU_Zone"].fillna("").str.contains("Airport") | out["DO_Zone"].fillna("").str.contains("Airport")
    ).astype(int)
    out["pu_manhattan"] = (out["PU_Borough"] == "Manhattan").astype(int)
    out["do_manhattan"] = (out["DO_Borough"] == "Manhattan").astype(int)
    return out


def haversine_miles(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Great-circle distance between points in miles. Zone centroids can be used for coordinates."""
    raise NotImplementedError


class QuantileClipper(BaseEstimator, TransformerMixin):
    """Clips every column to the [lower, upper] quantiles learned in fit.

    The limits come only from the data passed to fit, so inside cross-validation they are
    learned on the training folds and then applied to the held-out fold (no leakage).
    """

    def __init__(self, lower: float = 0.005, upper: float = 0.995):
        self.lower = lower
        self.upper = upper

    def fit(self, X, y=None):
        values = np.asarray(X, dtype=float)
        self.feature_names_in_ = (
            np.asarray(X.columns, dtype=object) if hasattr(X, "columns")
            else np.asarray([f"x{i}" for i in range(values.shape[1])], dtype=object)
        )
        self.lower_ = np.nanquantile(values, self.lower, axis=0)
        self.upper_ = np.nanquantile(values, self.upper, axis=0)
        return self

    def transform(self, X):
        return np.clip(np.asarray(X, dtype=float), self.lower_, self.upper_)

    def get_feature_names_out(self, input_features=None):
        if input_features is None:
            return self.feature_names_in_
        return np.asarray(input_features, dtype=object)


def build_preprocessor(
    log_features: list[str],
    scale_features: list[str] | None = None,
    passthrough_features: list[str] | None = None,
    clip_quantiles: tuple[float, float] | None = (0.005, 0.995),
) -> ColumnTransformer:
    """Builds the preprocessing step for distance-based clustering.

    log_features: skewed non-negative columns: clip tails, then log1p, then RobustScaler.
    scale_features: columns that only need clipping and RobustScaler (median / IQR scaling).
    passthrough_features: columns left as they are (e.g. hour_sin, hour_cos, is_weekend).
    clip_quantiles: (lower, upper) quantiles used to clip the tails of the numeric columns first.
        The limits are learned in fit, so inside cross-validation they come from the training part only.
        None disables clipping.

    Log columns must be non-negative, so filter negative values before fitting.
    The transformer returns a DataFrame with the original column names.
    """

    def numeric_pipeline(*steps) -> Pipeline:
        clip = [("clip", QuantileClipper(*clip_quantiles))] if clip_quantiles else []
        return Pipeline(clip + list(steps))

    transformers = []
    if log_features:
        log_then_robust = numeric_pipeline(
            ("log1p", FunctionTransformer(np.log1p, inverse_func=np.expm1, feature_names_out="one-to-one")),
            ("robust", RobustScaler()),
        )
        transformers.append(("log_robust", log_then_robust, list(log_features)))
    if scale_features:
        transformers.append(("robust", numeric_pipeline(("robust", RobustScaler())), list(scale_features)))
    if passthrough_features:
        transformers.append(("passthrough", "passthrough", list(passthrough_features)))

    preprocessor = ColumnTransformer(transformers, verbose_feature_names_out=False)
    return preprocessor.set_output(transform="pandas")


FEATURE_GROUPS = {
    "time": {"passthrough": ["hour_sin", "hour_cos", "is_weekend"]},
    "money": {"log": ["fare_per_mile"], "passthrough": ["has_toll"]},
    "geo": {"passthrough": ["airport_trip", "pu_manhattan", "do_manhattan"]},
}


def build_variant_preprocessor(
    variant: str,
    clip_quantiles: tuple[float, float] | None = (0.005, 0.995),
    log_speed: bool = True,
) -> ColumnTransformer:
    """Preprocessor for a named feature-set variant, e.g. 'base', 'base+geo' or 'base+time+money+geo'.

    'base' (duration and speed) is always included, the other names add the groups from FEATURE_GROUPS.
    clip_quantiles and log_speed have the same meaning as in the notebook settings.
    """
    groups = [g for g in variant.split("+") if g != "base"]
    unknown = [g for g in groups if g not in FEATURE_GROUPS]
    if unknown:
        raise ValueError(f"Unknown feature groups {unknown} in variant {variant!r}")

    log_cols = ["duration_min"] + (["avg_speed_mph"] if log_speed else [])
    log_cols += [c for g in groups for c in FEATURE_GROUPS[g].get("log", [])]
    scale_cols = [] if log_speed else ["avg_speed_mph"]
    passthrough_cols = [c for g in groups for c in FEATURE_GROUPS[g].get("passthrough", [])]
    return build_preprocessor(
        log_features=log_cols,
        scale_features=scale_cols,
        passthrough_features=passthrough_cols,
        clip_quantiles=clip_quantiles,
    )


def select_features(df: pd.DataFrame) -> pd.DataFrame:
    """Selects and scales features for the clustering algorithm."""
    raise NotImplementedError
