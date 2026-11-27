"""Downloads yellow taxi TLC files for the given months into data/raw/.

Check the links on the TLC page before running:
https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
"""

from pathlib import Path

import requests

BASE_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data"  # verify before running
MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"


def download(month: str) -> None:
    url = f"{BASE_URL}/yellow_tripdata_{month}.parquet"
    target = RAW_DIR / f"yellow_tripdata_{month}.parquet"
    if target.exists():
        print(f"Already exists: {target.name}")
        return
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {url}")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(target, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)


if __name__ == "__main__":
    for m in MONTHS:
        download(m)
