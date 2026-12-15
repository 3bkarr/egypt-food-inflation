"""Step 1 of the pipeline: download the two public data sources.

Nothing here needs a login, an API key or a payment. Both files are cached in
data/raw/, so the pipeline can be re-run offline after the first download.

Usage:
    python3 src/fetch_data.py           # download only what is missing
    python3 src/fetch_data.py --force   # download everything again
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import zipfile

import config


def download(url: str, dest, force: bool = False) -> None:
    """Download `url` to `dest` unless the file is already there."""
    if dest.exists() and not force:
        print(f"[skip] {dest.name} already downloaded ({dest.stat().st_size:,} bytes)")
        return
    print(f"[get ] {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=180) as response, open(dest, "wb") as out:
        out.write(response.read())
    print(f"[ok  ] saved {dest.name} ({dest.stat().st_size:,} bytes)")


def unpack_faostat(force: bool = False) -> None:
    """The FAOSTAT download is a zip; we only need the one big CSV inside it."""
    if config.FAOSTAT_CSV.exists() and not force:
        print(f"[skip] {config.FAOSTAT_CSV.name} already extracted")
        return
    with zipfile.ZipFile(config.FAOSTAT_ZIP) as archive:
        archive.extract(config.FAOSTAT_CSV_NAME, config.DATA_RAW)
    print(f"[ok  ] extracted {config.FAOSTAT_CSV.name} "
          f"({config.FAOSTAT_CSV.stat().st_size:,} bytes)")


def fetch_world_bank(force: bool = False) -> None:
    """One small JSON request per indicator, covering every country in AREAS."""
    iso3_codes = ";".join(sorted({meta["iso3"] for meta in config.AREAS.values()}))
    for name, indicator in config.WORLD_BANK_INDICATORS.items():
        dest = config.WORLD_BANK_JSON.with_name(f"worldbank_{indicator}.json")
        url = config.WORLD_BANK_URL.format(iso3=iso3_codes, indicator=indicator)
        download(url, dest, force=force)
        # Fail loudly here rather than in the loading step.
        payload = json.loads(dest.read_text())
        if not isinstance(payload, list) or len(payload) < 2 or payload[1] is None:
            sys.exit(f"World Bank returned no data for {indicator}: {payload}")
        rows = payload[1]
        print(f"[ok  ] {indicator}: {len(rows)} country-year rows "
              f"({rows[-1]['date']} to {rows[0]['date']})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="download again even if cached")
    args = parser.parse_args()

    download(config.FAOSTAT_URL, config.FAOSTAT_ZIP, force=args.force)
    unpack_faostat(force=args.force)
    fetch_world_bank(force=args.force)
    print("\nAll sources ready in data/raw/.")


if __name__ == "__main__":
    main()
