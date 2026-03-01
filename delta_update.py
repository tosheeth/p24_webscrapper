#!/usr/bin/env python3
import argparse
import sqlite3
from pathlib import Path

import pandas as pd

from scraper_core import BASE_URL, P24Client, START_PATH, configure_logging

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS listings (
    listing_id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    suburb TEXT,
    type TEXT,
    price INTEGER,
    beds INTEGER,
    baths INTEGER,
    garages INTEGER,
    m2 REAL,
    ppm2 REAL,
    listing_date TEXT,
    row_hash TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT active
);
"""


def parse_args():
    parser = argparse.ArgumentParser(description="Incremental delta updates for Property24 data")
    parser.add_argument("--db", default="data/p24.sqlite", help="SQLite path")
    parser.add_argument("--max-pages", type=int, default=5, help="How many first pages to scan for deltas")
    parser.add_argument("--export", default="data/delta_latest.csv", help="CSV export path")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def ensure_db(conn):
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def get_existing(conn, listing_id):
    return conn.execute(
        "SELECT listing_id, row_hash, first_seen_at FROM listings WHERE listing_id = ?",
        (listing_id,),
    ).fetchone()


def upsert_row(conn, row):
    existing = get_existing(conn, row["listing_id"])
    if existing is None:
        conn.execute(
            """
            INSERT INTO listings (
              listing_id, url, suburb, type, price, beds, baths, garages, m2, ppm2,
              listing_date, row_hash, first_seen_at, last_seen_at, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, active)
            """,
            (
                row["listing_id"], row["url"], row["suburb"], row["type"], row["price"], row["beds"],
                row["baths"], row["garages"], row["m2"], row["ppm2"], row["listing_date"], row["row_hash"],
                row["seen_at"], row["seen_at"],
            ),
        )
        return "new"

    if existing[1] != row["row_hash"]:
        conn.execute(
            """
            UPDATE listings
            SET url=?, suburb=?, type=?, price=?, beds=?, baths=?, garages=?, m2=?, ppm2=?,
                listing_date=?, row_hash=?, last_seen_at=?, status=active
            WHERE listing_id=?
            """,
            (
                row["url"], row["suburb"], row["type"], row["price"], row["beds"], row["baths"],
                row["garages"], row["m2"], row["ppm2"], row["listing_date"], row["row_hash"],
                row["seen_at"], row["listing_id"],
            ),
        )
        return "changed"

    conn.execute("UPDATE listings SET last_seen_at=?, status=active WHERE listing_id=?", (row["seen_at"], row["listing_id"]))
    return "unchanged"


def mark_missing_as_inactive(conn, seen_ids):
    if not seen_ids:
        return 0
    placeholders = ",".join(["?"] * len(seen_ids))
    sql = f"UPDATE listings SET status=inactive WHERE listing_id NOT IN ({placeholders}) AND status=active"
    cur = conn.execute(sql, tuple(seen_ids))
    return cur.rowcount


def export_latest(conn, out_path):
    df = pd.read_sql_query("SELECT * FROM listings", conn)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)


def main():
    args = parse_args()
    configure_logging(args.verbose)

    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    ensure_db(conn)

    client = P24Client()
    start_url = f"{BASE_URL}{START_PATH}"

    stats = {"new": 0, "changed": 0, "unchanged": 0}
    seen_ids = set()

    for listing_url in client.iter_listing_urls(start_url, max_pages=args.max_pages):
        row = client.parse_listing(listing_url)
        seen_ids.add(row["listing_id"])
        stats[upsert_row(conn, row)] += 1

    inactive = mark_missing_as_inactive(conn, seen_ids)
    conn.commit()

    export_path = Path(args.export)
    export_latest(conn, export_path)

    print(
        "Delta update complete:",
        f"new={stats['new']}",
        f"changed={stats['changed']}",
        f"unchanged={stats['unchanged']}",
        f"inactive_marked={inactive}",
        f"export={export_path}",
        sep=" ",
    )


if __name__ == "__main__":
    main()
