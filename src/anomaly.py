"""Anomaly detection: features, detectors, and evaluation with injected anomalies."""

import warnings

import numpy as np
import pandas as pd
from sklearn.covariance import EllipticEnvelope
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

# Log features that describe how consistent a trip is
FEATURES = ["log_distance", "log_duration", "log_fare", "log_speed", "log_fare_per_mile"]

# Ways of breaking a trip for the evaluation with injected anomalies
INJECTED_TYPES = ["fare_x5", "duration_x5", "distance_x5", "distance_div5"]


def scorable(df: pd.DataFrame) -> pd.Series:
    """Trips with a positive distance, duration and fare. Only these can get log features."""
    return (df["trip_distance"] > 0) & (df["duration_min"] > 0) & (df["fare_amount"] > 0)


def add_anomaly_features(df: pd.DataFrame) -> pd.DataFrame:
    """Adds the log features from FEATURES. The rows must be scorable."""
    out = df.copy()
    out["log_distance"] = np.log(out["trip_distance"])
    out["log_duration"] = np.log(out["duration_min"])
    out["log_fare"] = np.log(out["fare_amount"])
    out["log_speed"] = out["log_distance"] - out["log_duration"] + np.log(60)  # log of miles per hour
    out["log_fare_per_mile"] = out["log_fare"] - out["log_distance"]
    return out


def rule_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Simple rules for extreme values. They serve as weak labels. Needs avg_speed_mph."""
    return pd.DataFrame({
        "duration > 3 hours": df["duration_min"] > 180,
        "distance > 100 miles": df["trip_distance"] > 100,
        "speed > 80 mph": df["avg_speed_mph"] > 80,
        "fare per mile > $100": df["fare_amount"] / df["trip_distance"] > 100,
    })


def inject_anomalies(df: pd.DataFrame, n_per_type: int, random_state: int = 42) -> pd.DataFrame:
    """Copies random trips and breaks every copy in one way (see INJECTED_TYPES).

    fare_x5: the fare is 5 times larger. duration_x5: the duration is 5 times longer.
    distance_x5 / distance_div5: the distance is 5 times larger / smaller.
    Returns the broken copies with a column injected_type. Recompute the features afterwards.
    """
    rng = np.random.default_rng(random_state)
    parts = []
    for kind in INJECTED_TYPES:
        part = df.sample(n=min(n_per_type, len(df)), random_state=int(rng.integers(1 << 31))).copy()
        if kind == "fare_x5":
            part["fare_amount"] *= 5
        elif kind == "duration_x5":
            part["duration_min"] *= 5
        elif kind == "distance_x5":
            part["trip_distance"] *= 5
        else:
            part["trip_distance"] /= 5
        part["injected_type"] = kind
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def fit_score(
    X: np.ndarray,
    random_state: int = 42,
    svm_train_size: int = 20_000,
    lof_neighbors: int = 35,
    n_components: int = 6,
    n_jobs: int = -1,
) -> pd.DataFrame:
    """Anomaly scores of five detectors for every row of X (higher = more anomalous).

    All detectors are fitted on X itself (there are no labels): isolation forest, local outlier factor,
    a Gaussian mixture (negative log-likelihood), robust Mahalanobis distance and a one-class SVM.
    The SVM is fitted on a random subsample, because it does not scale to hundreds of thousands of rows.
    The mixture and the Mahalanobis distance use only the first three columns of X (see the comment below).
    """
    X = RobustScaler().fit_transform(X)
    # The Gaussian detectors use only the first three logs (distance, duration, fare): speed and fare per mile are
    # exact linear combinations of them, so with all five features the covariance matrix would be singular
    X_gaussian = X[:, :3]
    scores = {}

    forest = IsolationForest(n_estimators=200, random_state=random_state, n_jobs=n_jobs).fit(X)
    scores["isolation_forest"] = -forest.score_samples(X)

    lof = LocalOutlierFactor(n_neighbors=lof_neighbors, n_jobs=n_jobs).fit(X)
    scores["lof"] = -lof.negative_outlier_factor_

    gmm = GaussianMixture(
        n_components=n_components, covariance_type="full", n_init=2, random_state=random_state
    ).fit(X_gaussian)
    scores["gmm"] = -gmm.score_samples(X_gaussian)

    with warnings.catch_warnings():
        # The robust covariance estimator often warns that its determinant did not shrink, this does not affect the scores
        warnings.simplefilter("ignore", RuntimeWarning)
        mahalanobis = EllipticEnvelope(random_state=random_state).fit(X_gaussian)
    scores["robust_mahalanobis"] = -mahalanobis.score_samples(X_gaussian)

    rng = np.random.default_rng(random_state)
    train = rng.choice(len(X), size=min(svm_train_size, len(X)), replace=False)
    svm = OneClassSVM(kernel="rbf", gamma="scale", nu=0.01).fit(X[train])
    scores["one_class_svm"] = -svm.score_samples(X)

    return pd.DataFrame(scores)


def evaluate_injected(scores: pd.DataFrame, injected_type: pd.Series) -> pd.DataFrame:
    """Quality of every detector on data with injected anomalies.

    AUC per type: injected trips of that type against the untouched trips (0.5 = random, 1 = perfect).
    AUC all injected, average precision: all injected trips against the untouched ones.
    R-precision: the share of injected trips among the N highest scores, where N is the number of injected trips.
    """
    injected_type = pd.Series(injected_type).reset_index(drop=True)
    is_injected = (injected_type != "none").to_numpy()
    n_injected = int(is_injected.sum())

    rows = {}
    for method in scores.columns:
        s = scores[method].to_numpy()
        row = {}
        for kind in INJECTED_TYPES:
            mask = ((injected_type == kind) | (injected_type == "none")).to_numpy()
            row[f"AUC {kind}"] = roc_auc_score(injected_type.to_numpy()[mask] == kind, s[mask])
        row["AUC all injected"] = roc_auc_score(is_injected, s)
        row["average precision"] = average_precision_score(is_injected, s)
        row["R-precision"] = is_injected[np.argsort(s)[::-1][:n_injected]].mean()
        rows[method] = row
    return pd.DataFrame(rows).T
