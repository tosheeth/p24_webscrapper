# p24_webscrapper

This project scrapes Property24 listings and extracts listing-level fields.

## What the original script was trying to do

- Crawl Cape Town sale listings
- Collect all listing URLs from pagination
- Visit each listing and extract:
  - suburb, type, price, beds, baths, garages, m2, price-per-m2, listing date, url
- Save outputs grouped by suburb

## Mistakes identified and fixed

1. Pagination fetch bug: loop built `urlCurr` but fetched `url` repeatedly.
2. Off-by-one page loop: `range(1,lastpage)` skipped last page.
3. No persistence strategy for incremental updates.
4. Brittle parsing and no retry/backoff behavior.
5. CSV output mislabeled as `.txt` in legacy exporter.

## New scripts

- `bulk_seed.py`: one-time bulk load to CSV
- `delta_update.py`: incremental sync with SQLite state and change tracking
- `scraper_core.py`: shared crawler + parser utilities

## Fields captured

- `listing_id`, `url`, `suburb`, `type`, `price`, `beds`, `baths`, `garages`, `m2`, `ppm2`, `listing_date`
- plus delta metadata: `row_hash`, `first_seen_at`, `last_seen_at`, `status`

## Usage

```bash
python3 bulk_seed.py --max-pages 20 --out data/seed_output.csv
python3 delta_update.py --db data/p24.sqlite --max-pages 5 --export data/delta_latest.csv
```

> Ensure site terms/robots policies are respected before running automated collection.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Field Mapping](docs/FIELDS.md)
- [Setup & Usage](docs/SETUP_AND_USAGE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Roadmap](docs/ROADMAP.md)
