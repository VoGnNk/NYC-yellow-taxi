# NYC yellow taxi: segmenting trips without labels

An unsupervised learning project on the NYC TLC yellow taxi trip records (January-June 2026, several million trips per month).
It asks whether taxi trips fall into natural groups and, since they turn out not to, builds a stable and interpretable
**segmentation into three trip types** that can label any new trip.

![Final segments](reports/figures/41_final_segments.png)

## Live demo

**[nyc-yellow-taxi-web.vercel.app](https://nyc-yellow-taxi-web.vercel.app/)** is a static website built on the final model (source in [web/](web/)):

- a map of the taxi zones with a switcher: trip type, trips starting and ending in a zone (with an hour slider and a play button), shares of the three types, airport trips, average fare and duration;
- a click on a zone shows its trip types and trips by hour of the day;
- a ride checker: type a distance and a duration and see which type the ride is;
- upload of your own CSV file (TLC column names). It is processed in the browser, nothing is sent anywhere.

## Result

K-Means with k = 3 on two features: trip duration and average speed.

| Segment | Share | Typical trip | Where and when |
|---|---|---|---|
| **Short trips in Manhattan** | 39% | 7.6 min, 1.2 miles, 9.5 mph, $9 | 97% start in Manhattan, evenings and nights (peak at 21:00) |
| **Slow trips through the centre** | 35% | 17.4 min, 1.9 miles, 6.4 mph, $17 | Midtown and Penn Station, afternoons (peak at 15:00), the lowest weekend share (23%) |
| **Long trips, airports and tolls common** | 26% | 24.5 min, 6.9 miles, 16 mph, $34 | tolls in 24.5% of trips, an airport at one end in 29.5%, JFK and LaGuardia among the top zones |

The model sees only duration and speed, yet the segments also differ in what it never saw: time of day, borough, payment method and tips.
The full profile table is in [reports/segment_profiles.csv](reports/segment_profiles.csv).

## What was found

- **There are no natural clusters in duration and speed.** The trips form one broad hill (figure below). K-Means, a Gaussian mixture (GMM) and DBSCAN agree:
  the GMM log-likelihood on held-out data improves by 0.059 from one to two components and by 0.006 for the third, and DBSCAN puts 96% of the trips into one cluster.
  The three segments are therefore slices of a continuous distribution with conventional boundaries, but the slices are stable and meaningful.
- **Distance has a second peak near 17-18 miles and fare has a spike near $70**, which looks like airport trips. Trips with an airport at one end are 7.9% of all trips
  (median 11.6 miles and $55.50 against 1.8 miles and $14.90), and about 97% of them fall into the long segment.
- **Features with distance and fare give better metrics** (silhouette at k = 3 is 0.41-0.49 against 0.36 for duration and speed), but their clusters carry no information about the time of day, so `base` was kept.
- **The segmentation is stable.** Across cross-validation folds the partition is almost identical (ARI 0.99 at k = 3).
  A model fitted on January-March and applied to April-June passes all checks: shares and medians stay within the range of the training months and agree with a refit (ARI 0.85-0.96).
- **A data quirk:** payments of type *Flex Fare* (25.6% of trips) have no `passenger_count`, and four other columns are missing in the same share of trips.
  Their tips are almost never recorded (mean tip $0.43 against $4.23 for card payments), so tips are used only to describe segments, never as a feature.
- **Anomalies are recording errors.** GMM, isolation forest and robust Mahalanobis find injected anomalies well (AUC 0.94-0.98), and the highest-ranked real trips are impossible combinations,
  for example a distance of 0.01 miles with a fare of $100, or a fare of $0.01 for several miles. LOF and a one-class SVM did not work with the settings used.

| Density of trips in the clustering space | Distance has a second peak |
|---|---|
| ![Density](reports/figures/30_base_density.png) | ![Candidate histograms](reports/figures/02b_candidate_histograms.png) |

| K-Means quality for 8 feature sets, k = 1..15 | Segments in time |
|---|---|
| ![K-Means overview](reports/figures/13_kmeans_cv_overview_clip_logspeed.png) | ![Segments in time](reports/figures/40_segments_in_time.png) |

## Method

1. **Cleaning.** Pickups in Jan-Jun 2026, duration 1-180 min, distance 0.1-100 miles, positive fare, average speed at most 80 mph (94.2% of the sampled trips remain).
2. **Features.** Clip the tails at the 0.5% and 99.5% percentiles, `log1p`, `RobustScaler`. In the variants with time features the hour is encoded as sine and cosine so that 23:00 is next to 00:00.
3. **Model selection without labels.** K-fold cross-validation with preprocessing fitted on the training folds only. Metrics on held-out folds: inertia, silhouette, Davies-Bouldin,
   and **stability** (adjusted Rand index between partitions made by models from different folds).
4. **Comparison of methods.** K-Means on 8 combinations of feature groups (time, money, geography) and on distance-based variants, then GMM and DBSCAN.
5. **Final model.** K-Means, k = 3, fitted on all six months, segments numbered by median trip duration and named from their profiles.

## Notebooks

| Notebook | What it does |
|---|---|
| [01_eda_taxi](notebooks/01_eda_taxi.ipynb) | Data quality, distributions, time and space patterns, check for several peaks, conclusions |
| [02_kmeans_clustering](notebooks/02_kmeans_clustering.ipynb) | K-Means with cross-validation on 14 feature sets, k = 1..15 |
| [03_cluster_profiles](notebooks/03_cluster_profiles.ipynb) | What the clusters mean: profiles, zones, hours, agreement between variants |
| [04_gmm_dbscan_base](notebooks/04_gmm_dbscan_base.ipynb) | GMM and DBSCAN on duration and speed, comparison with K-Means |
| [05_final_segmentation_model](notebooks/05_final_segmentation_model.ipynb) | Check in time, final model, names and profiles, saving the model |
| [06_anomaly_detection](notebooks/06_anomaly_detection.ipynb) | Five anomaly detectors compared on injected anomalies, agreement between them, the most suspicious trips |

Every notebook ends with its conclusions.

## Quick start

Python 3.10 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

1. Download the monthly yellow taxi files `yellow_tripdata_2026-01.parquet` ... `2026-06.parquet` and `taxi_zone_lookup.csv`
   from the [TLC trip record page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) into `data/raw/` (see [data/README.md](data/README.md)).
2. Run the notebooks in order from `notebooks/`. Notebook 05 saves the model to `models/segmentation_base_k3.joblib`.

## Using the model

```python
import pandas as pd
from src.segmentation import MODELS_DIR, load_model, predict_segments

model = load_model(MODELS_DIR / "segmentation_base_k3.joblib")

trips = pd.DataFrame({"trip_distance": [0.8, 1.9, 17.5], "duration_min": [7, 18, 45]})
trips["avg_speed_mph"] = trips["trip_distance"] / trips["duration_min"] * 60

trips["segment"] = [model["segment_names"][s] for s in predict_segments(model, trips)]
print(trips)
```

Rows with a missing or negative duration or speed cannot be scaled: `predict_segments` returns -1 for them.

## Project structure

```
.
├── data/                 # raw TLC files are not committed
│   ├── raw/
│   └── processed/        # cross-validation results, samples
├── models/               # the saved segmentation model
├── notebooks/            # 01-06, see above
├── reports/
│   ├── figures/          # plots saved by the notebooks
│   └── segment_profiles.csv
├── scripts/
│   ├── download_tlc.py   # helper that downloads the TLC files
│   ├── prepare_zones.py  # simplifies the taxi zone borders (GeoJSON) for the website
│   ├── build_site_data.py # makes the data files of the website from the TLC files and the model
│   └── run_clustering.py # placeholder, not used
├── web/                  # the static website (HTML, CSS, JavaScript modules, data/), see web/README.md
├── src/
│   ├── data.py           # loading, cleaning, zone names
│   ├── features.py       # features and preprocessing
│   ├── clustering.py     # K-Means, GMM, cross-validation, metrics
│   ├── segmentation.py   # the final model: fit, predict, save, load
│   ├── anomaly.py        # features, detectors and evaluation for anomaly detection
│   └── plotting.py
├── requirements.txt
└── README.md
```

## Limitations

- Only yellow taxi trips from January to June 2026 were used. The check in time covers three months after a three-month fit,
  the second half of the year and other years were not checked, and the model should not be applied to green taxis or app-based services without a new check.
- The segments are slices of a continuous distribution: the boundary between the short and the slow segment moves from month to month
  (the share of the slow segment is between 32.9% and 39.2%).
- Airport trips are not a separate segment: 29.5% of the long segment touches an airport.
- Segment names describe the typical trip and are an interpretation of the profiles.

## The website

It is plain HTML, CSS and JavaScript with no build step. The model is ported to JavaScript (clip, `log1p`, robust scaling, nearest center) and gives the same segments as the Python model on a test sample of 5,004 trips.
The map uses the free OpenFreeMap basemap and taxi zone borders from NYC Open Data, so no keys or subscriptions are needed.

Run it locally:

```bash
cd web
python -m http.server 8000
```

Then open http://localhost:8000. To deploy on Vercel, import the repository, set **Root Directory** to `web` and keep the preset on **Other**.
The data files in `web/data/` are rebuilt with `scripts/prepare_zones.py` and `scripts/build_site_data.py` (details in [web/README.md](web/README.md)).

Limits of the demo: only yellow taxi trips, trips are counted in the zone where they start (and end), the three types are slices of a continuous distribution, and the type names are an interpretation.
