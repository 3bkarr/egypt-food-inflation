"""Step 2 of the pipeline: turn the raw downloads into a small SQLite database.

Why a database at all? Because the questions we want to ask ("what did food
prices do compared with the year before?", "how does Egypt rank against its
neighbours?") are relational questions, and SQL is the cleanest way to ask
them. SQLite means you can run this with no server, no password and no setup.

Usage:
    python3 src/load_db.py
"""
from __future__ import annotations

import json
import sqlite3

import pandas as pd

import config

MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]


def read_faostat() -> pd.DataFrame:
    """Read the FAOSTAT CSV and keep only the countries and items we need."""
    columns = ["Area", "Item", "Months Code", "Months", "Year", "Value", "Flag"]
    raw = pd.read_csv(
        config.FAOSTAT_CSV,
        usecols=columns,
        encoding="utf-8",
        low_memory=False,
    )
    raw = raw[raw["Area"].isin(config.AREAS)]
    raw = raw[raw["Item"].isin([config.ITEM_FOOD, config.ITEM_GENERAL])]
    if raw.empty:
        raise SystemExit("No FAOSTAT rows matched the configured countries/items.")

    # Fail loudly if a country name in config.py does not match FAOSTAT's spelling.
    missing = sorted(set(config.AREAS) - set(raw["Area"].unique()))
    if missing:
        raise SystemExit(f"These countries are not in the FAOSTAT file: {missing}")

    # 'Months Code' is 7001..7012; the month number is the last two digits.
    raw["month_no"] = raw["Months Code"] - 7000
    raw["month_date"] = (
        raw["Year"].astype(int).astype(str) + "-"
        + raw["month_no"].astype(int).map(lambda m: f"{m:02d}") + "-01"
    )

    food = raw[raw["Item"] == config.ITEM_FOOD][
        ["Area", "month_date", "Value", "Flag"]
    ].rename(columns={"Value": "food_index", "Flag": "food_flag"})
    general = raw[raw["Item"] == config.ITEM_GENERAL][
        ["Area", "month_date", "Value", "Flag"]
    ].rename(columns={"Value": "general_index", "Flag": "general_flag"})

    wide = food.merge(general, on=["Area", "month_date"], how="outer")
    wide = wide.rename(columns={"Area": "area_name"})
    wide = wide.dropna(subset=["food_index", "general_index"], how="all")
    wide = wide.sort_values(["area_name", "month_date"]).reset_index(drop=True)
    return wide


def build_dim_date(month_dates) -> pd.DataFrame:
    """One row per calendar month, so every fact row points at a real month."""
    periods = pd.PeriodIndex(pd.to_datetime(sorted(set(month_dates))), freq="M")
    full_range = pd.period_range(periods.min(), periods.max(), freq="M")
    return pd.DataFrame({
        "month_date": [p.strftime("%Y-%m-01") for p in full_range],
        "year": [p.year for p in full_range],
        "month_no": [p.month for p in full_range],
        "month_name": [MONTH_NAMES[p.month - 1] for p in full_range],
        "quarter": [p.quarter for p in full_range],
    })


def read_world_bank() -> pd.DataFrame:
    """Reshape the two World Bank JSON responses into one country-year table."""
    frames = []
    for column, indicator in config.WORLD_BANK_INDICATORS.items():
        path = config.WORLD_BANK_JSON.with_name(f"worldbank_{indicator}.json")
        payload = json.loads(path.read_text())
        rows = [
            {"iso3": row["countryiso3code"], "year": int(row["date"]), column: row["value"]}
            for row in payload[1]
            if row["value"] is not None
        ]
        frames.append(pd.DataFrame(rows))

    merged = frames[0]
    for frame in frames[1:]:
        merged = merged.merge(frame, on=["iso3", "year"], how="outer")

    iso_to_area = {meta["iso3"]: name for name, meta in config.AREAS.items()}
    merged["area_name"] = merged["iso3"].map(iso_to_area)
    merged = merged.dropna(subset=["area_name"])
    return merged[["area_name", "year", "fx_lcu_per_usd", "inflation_pct"]].sort_values(
        ["area_name", "year"]
    ).reset_index(drop=True)


def main() -> None:
    cpi = read_faostat()
    dim_date = build_dim_date(cpi["month_date"])
    dim_area = pd.DataFrame([
        {"area_name": name, "iso3": meta["iso3"], "role": meta["role"]}
        for name, meta in config.AREAS.items()
    ])
    macro = read_world_bank()

    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if config.DB_PATH.exists():
        config.DB_PATH.unlink()

    with sqlite3.connect(config.DB_PATH) as conn:
        conn.executescript((config.SQL_DIR / "01_schema.sql").read_text())
        dim_area.to_sql("dim_area", conn, if_exists="append", index=False)
        dim_date.to_sql("dim_date", conn, if_exists="append", index=False)
        cpi.to_sql("fact_cpi_monthly", conn, if_exists="append", index=False)
        macro.to_sql("fact_macro_annual", conn, if_exists="append", index=False)
        conn.commit()

        print(f"[ok  ] wrote {config.DB_PATH.relative_to(config.ROOT)}")
        for table in ("dim_area", "dim_date", "fact_cpi_monthly", "fact_macro_annual"):
            n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"       {table:<20} {n:>5} rows")

        # Data-quality check: are there holes in the monthly series?
        print("\nCoverage per country (monthly CPI):")
        coverage = pd.read_sql_query(
            """
            SELECT a.area_name,
                   a.role,
                   COUNT(f.month_date)              AS months,
                   MIN(f.month_date)                AS first_month,
                   MAX(f.month_date)                AS last_month
            FROM dim_area a
            LEFT JOIN fact_cpi_monthly f ON f.area_name = a.area_name
            GROUP BY a.area_name, a.role
            ORDER BY CASE a.role WHEN 'focus' THEN 0 WHEN 'benchmark' THEN 1 ELSE 2 END,
                     a.area_name
            """,
            conn,
        )
        total_months = len(dim_date)
        coverage["missing_months"] = total_months - coverage["months"]
        print(coverage.to_string(index=False))
        print(f"\nCalendar months in dim_date: {total_months} "
              f"({dim_date['month_date'].min()} to {dim_date['month_date'].max()})")


if __name__ == "__main__":
    main()
