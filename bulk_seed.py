#!/usr/bin/env python3
import argparse
from pathlib import Path

import pandas as pd

from scraper_core import BASE_URL, P24Client, START_PATH, configure_logging


def parse_args():
    parser = argparse.ArgumentParser(description="Initial bulk seed crawl for Property24 Cape Town listings")
    parser.add_argument("--max-pages", type=int, default=None, help="Optional page limit for first crawl")
    parser.add_argument("--out", default="seed_output.csv", help="Output CSV path")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    configure_logging(args.verbose)

    client = P24Client()
    start_url = f"{BASE_URL}{START_PATH}"
    rows = [client.parse_listing(url) for url in client.iter_listing_urls(start_url, max_pages=args.max_pages)]

    if not rows:
        print("No rows found.")
        return

    df = pd.DataFrame(rows)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(df)} listings to {out_path}")


if __name__ == "__main__":
    main()
