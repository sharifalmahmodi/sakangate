#!/usr/bin/env python3
"""Fetch USGS ComCat M>=4.5 catalog by year (public domain, no key).

Usage: python3 scripts/fetch_data.py --workdir ../sakangate-work
Raw data is not bundled in the repo; this script reproduces it.
"""
import argparse
import os
import urllib.parse
import urllib.request

BASE = "https://earthquake.usgs.gov/fdsnws/event/1/query"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--start-year", type=int, default=2000)
    ap.add_argument("--end-year", type=int, default=2026)
    args = ap.parse_args()
    data_dir = os.path.join(args.workdir, "data")
    os.makedirs(data_dir, exist_ok=True)
    for year in range(args.start_year, args.end_year + 1):
        path = os.path.join(data_dir, f"usgs_{year}.csv")
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            print(year, "cached")
            continue
        qs = urllib.parse.urlencode({
            "format": "csv", "starttime": f"{year}-01-01",
            "endtime": f"{year + 1}-01-01", "minmagnitude": 4.5,
            "orderby": "time"})
        with urllib.request.urlopen(f"{BASE}?{qs}", timeout=180) as resp:
            blob = resp.read()
        with open(path, "wb") as fh:
            fh.write(blob)
        print(year, len(blob))


if __name__ == "__main__":
    main()
