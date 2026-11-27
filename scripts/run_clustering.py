"""Main script: loads data, builds features, clusters, and saves plots."""

import sys
from pathlib import Path

# So that importing from src works when run from the command line
sys.path.append(str(Path(__file__).resolve().parents[1]))

from src.data import load_yellow_trips, load_zone_lookup, clean_trips  # noqa: E402
from src.features import add_time_features, select_features  # noqa: E402
from src.clustering import run_kmeans, evaluate  # noqa: E402

MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
SAMPLE_SIZE = 100_000
N_CLUSTERS = 5


def main() -> None:
    raise NotImplementedError("Implement after the analysis steps are agreed")


if __name__ == "__main__":
    main()
