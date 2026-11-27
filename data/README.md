# Data

Raw files are not committed to git because of their size (see `.gitignore`).

## Sources

- Yellow taxi trip records, TLC: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
- Zone lookup `taxi_zone_lookup.csv`: on the same TLC page.
- Data dictionary: `data_dictionary_trip_records_yellow.pdf` (March 2025).

## Layout

- `raw/` contains `yellow_tripdata_2026-01.parquet` … `yellow_tripdata_2026-06.parquet` and `taxi_zone_lookup.csv`.
- `processed/` contains prepared samples and features created by the code.
