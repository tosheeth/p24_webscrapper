# P24 Scraper Architecture

Goal: crawl Property24 Cape Town listings and maintain a delta-updated local dataset.

Components:
- prop24scrapper.py (legacy)
- scraper_core.py (shared fetch/parse logic)
- bulk_seed.py (initial snapshot)
- delta_update.py (incremental updates + SQLite state)
