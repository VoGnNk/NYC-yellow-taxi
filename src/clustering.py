"""Clustering algorithms and quality metrics."""

from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.cluster import KMeans, DBSCAN, AgglomerativeClustering
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import KFold


def run_kmeans(X, n_clusters: int, random_state: int = 42, n_init: int = 10) -> KMeans:
    """K-Means. Returns the fitted model (labels in .labels_, centers in .cluster_centers_)."""
    return KMeans(n_clusters=n_clusters, n_init=n_init, random_state=random_state).fit(X)


def run_agglomerative(X, n_clusters: int):
    """Agglomerative (hierarchical) clustering. Returns cluster labels."""
    raise NotImplementedError


def run_dbscan(X, eps: float, min_samples: int):
    """DBSCAN. Label -1 denotes noise."""
    raise NotImplementedError


def run_gmm(X, n_components: int, random_state: int = 42):
    """Gaussian Mixture. Returns labels and membership probabilities."""
    raise NotImplementedError


def evaluate(X, labels, sample_size: int | None = 10_000, random_state: int = 42) -> dict:
    """Silhouette score and Davies-Bouldin index. Noise points (-1) are excluded for DBSCAN.

    Both metrics need at least 2 clusters, otherwise NaN is returned.
    Silhouette is computed on a random sample because it is quadratic in the number of rows.
    """
    X = np.asarray(X)
    labels = np.asarray(labels)
    keep = labels != -1
    X, labels = X[keep], labels[keep]
    if len(np.unique(labels)) < 2:
        return {"silhouette": np.nan, "davies_bouldin": np.nan}
    return {
        "silhouette": silhouette_score(X, labels, sample_size=sample_size, random_state=random_state),
        "davies_bouldin": davies_bouldin_score(X, labels),
    }


def cross_validate_kmeans(
    df: pd.DataFrame,
    preprocessor,
    k_values,
    n_splits: int = 5,
    n_init: int = 3,
    stability_sample: int = 20_000,
    silhouette_sample: int = 10_000,
    random_state: int = 42,
    verbose: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """K-fold cross-validation for K-Means over a range of k.

    In every fold the preprocessor is fitted on the training part only (no leakage), K-Means is
    fitted on the training part, and the held-out part is scored:
      - train_inertia, test_inertia: mean squared distance to the nearest center, per row
      - test_silhouette, test_davies_bouldin: quality of the held-out clustering (need k >= 2)

    Stability is measured separately. Every fold model labels the same reference rows, and the
    adjusted Rand index (ARI) between the labelings of different folds is averaged. ARI = 1 means
    the same partition whichever fold was used, a value near 0 means the partition is mostly random.

    Returns (scores, stability): scores has one row per (k, fold), stability has one row per k.
    """
    folds = list(KFold(n_splits=n_splits, shuffle=True, random_state=random_state).split(df))
    reference = df.sample(n=min(stability_sample, len(df)), random_state=random_state)

    # The preprocessor depends only on the fold, so it is fitted once and reused for every k
    prepared = []
    for train_idx, test_idx in folds:
        prep = clone(preprocessor).fit(df.iloc[train_idx])
        prepared.append((
            prep.transform(df.iloc[train_idx]).to_numpy(dtype=float),
            prep.transform(df.iloc[test_idx]).to_numpy(dtype=float),
            prep.transform(reference).to_numpy(dtype=float),
        ))

    score_rows, stability_rows = [], []
    for k in k_values:
        fold_labels = []
        for fold, (X_train, X_test, X_ref) in enumerate(prepared):
            model = run_kmeans(X_train, k, random_state=random_state, n_init=n_init)
            metrics = evaluate(X_test, model.predict(X_test), silhouette_sample, random_state)
            score_rows.append({
                "k": k,
                "fold": fold,
                "train_inertia": model.inertia_ / len(X_train),
                "test_inertia": -model.score(X_test) / len(X_test),
                "test_silhouette": metrics["silhouette"],
                "test_davies_bouldin": metrics["davies_bouldin"],
            })
            fold_labels.append(model.predict(X_ref))

        if k >= 2:
            aris = [adjusted_rand_score(a, b) for a, b in combinations(fold_labels, 2)]
            stability_rows.append({"k": k, "ari_mean": np.mean(aris), "ari_std": np.std(aris)})
        else:
            stability_rows.append({"k": k, "ari_mean": np.nan, "ari_std": np.nan})

        if verbose:
            print(f"k={k} done")

    return pd.DataFrame(score_rows), pd.DataFrame(stability_rows)


def cross_validate_gmm(
    df: pd.DataFrame,
    preprocessor,
    k_values,
    covariance_types=("full",),
    n_splits: int = 5,
    n_init: int = 2,
    stability_sample: int = 20_000,
    silhouette_sample: int = 10_000,
    random_state: int = 42,
    verbose: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """K-fold cross-validation for Gaussian mixtures over the number of components and covariance types.

    As in cross_validate_kmeans, the preprocessor is fitted on the training folds only.
    Per (covariance type, k, fold):
      - train_bic: BIC of the training part divided by its number of rows (lower is better)
      - test_loglik: mean log-likelihood of the held-out rows (higher is better)
      - test_silhouette, test_davies_bouldin: quality of the hard labels (most probable component)
        on the held-out part, need k >= 2
    Stability: ARI between the hard labelings of the same reference rows made by models from different folds.

    Returns (scores, stability): scores has one row per (covariance type, k, fold),
    stability has one row per (covariance type, k).
    """
    folds = list(KFold(n_splits=n_splits, shuffle=True, random_state=random_state).split(df))
    reference = df.sample(n=min(stability_sample, len(df)), random_state=random_state)

    prepared = []
    for train_idx, test_idx in folds:
        prep = clone(preprocessor).fit(df.iloc[train_idx])
        prepared.append((
            prep.transform(df.iloc[train_idx]).to_numpy(dtype=float),
            prep.transform(df.iloc[test_idx]).to_numpy(dtype=float),
            prep.transform(reference).to_numpy(dtype=float),
        ))

    score_rows, stability_rows = [], []
    for covariance_type in covariance_types:
        for k in k_values:
            fold_labels = []
            for fold, (X_train, X_test, X_ref) in enumerate(prepared):
                gmm = GaussianMixture(
                    n_components=k, covariance_type=covariance_type, n_init=n_init, random_state=random_state
                ).fit(X_train)
                metrics = evaluate(X_test, gmm.predict(X_test), silhouette_sample, random_state)
                score_rows.append({
                    "covariance_type": covariance_type,
                    "k": k,
                    "fold": fold,
                    "train_bic": gmm.bic(X_train) / len(X_train),
                    "test_loglik": gmm.score(X_test),
                    "test_silhouette": metrics["silhouette"],
                    "test_davies_bouldin": metrics["davies_bouldin"],
                })
                fold_labels.append(gmm.predict(X_ref))

            if k >= 2:
                aris = [adjusted_rand_score(a, b) for a, b in combinations(fold_labels, 2)]
                stability_rows.append({
                    "covariance_type": covariance_type, "k": k,
                    "ari_mean": np.mean(aris), "ari_std": np.std(aris),
                })
            else:
                stability_rows.append({
                    "covariance_type": covariance_type, "k": k, "ari_mean": np.nan, "ari_std": np.nan,
                })

            if verbose:
                print(f"{covariance_type}, k={k} done")

    return pd.DataFrame(score_rows), pd.DataFrame(stability_rows)
