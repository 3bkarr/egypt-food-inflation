"""Step 3 of the pipeline: run the SQL and collect the results.

Every query in sql/02_analysis.sql is executed and its result saved as a CSV in
outputs/. The headline numbers quoted in the README are then read from those
same results and written to outputs/findings.json, so the text can never drift
away from the data.

Usage:
    python3 src/analyse.py
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3

import pandas as pd

import config

QUERY_PATTERN = re.compile(r"^-- name:\s*(\S+)\s*$", re.MULTILINE)


def split_queries(sql_text: str) -> list[tuple[str, str]]:
    """Cut the .sql file into (name, statement) pairs on the '-- name:' lines."""
    matches = list(QUERY_PATTERN.finditer(sql_text))
    if not matches:
        raise SystemExit("No '-- name:' markers found in the SQL file.")
    queries = []
    for position, match in enumerate(matches):
        start = match.end()
        end = matches[position + 1].start() if position + 1 < len(matches) else len(sql_text)
        statement = sql_text[start:end].strip().rstrip(";").strip()
        queries.append((match.group(1), statement))
    return queries


def run_all() -> dict[str, pd.DataFrame]:
    config.OUTPUTS.mkdir(parents=True, exist_ok=True)
    results: dict[str, pd.DataFrame] = {}
    queries = split_queries((config.SQL_DIR / "02_analysis.sql").read_text())

    with sqlite3.connect(config.DB_PATH) as conn:
        for name, statement in queries:
            frame = pd.read_sql_query(statement, conn)
            frame.to_csv(config.OUTPUTS / f"{name}.csv", index=False)
            results[name] = frame
            print(f"[ok  ] {name:<32} {len(frame):>4} rows -> outputs/{name}.csv")
    return results


def build_findings(results: dict[str, pd.DataFrame]) -> dict:
    """Pull the numbers the README quotes out of the query results."""
    summary = results["q07_egypt_summary"].iloc[0].to_dict()
    yearly = results["q04_egypt_yearly"]
    peers = results["q08_peer_comparison"]
    correlation = results["q10_fx_vs_food_correlation"].iloc[0].to_dict()
    validation = results["q02_source_validation"]
    usd = results["q09_egypt_usd_food"]
    coverage = results["q01_data_coverage"]

    def year_row(year: int) -> dict:
        row = yearly[yearly["year"] == year]
        return row.iloc[0].to_dict() if not row.empty else {}

    egypt_peak = year_row(2023)
    latest = year_row(int(summary["last_month"][:4]))
    usd_first, usd_last = usd.iloc[0], usd.iloc[-1]

    return {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": {
            "faostat": config.FAOSTAT_URL,
            "world_bank_indicators": config.WORLD_BANK_INDICATORS,
        },
        "coverage": {
            "countries": int(len(coverage)),
            "months_per_country": int(coverage["months"].min()),
            "first_month": str(coverage["first_month"].min()),
            "last_month": str(coverage["last_month"].max()),
            "egypt_months_official": int(coverage.loc[coverage["area_name"] == config.FOCUS,
                                                      "food_months_official"].iloc[0]),
            "egypt_months_estimated": int(coverage.loc[coverage["area_name"] == config.FOCUS,
                                                      "food_months_estimated"].iloc[0]),
        },
        "source_validation": {
            "years_compared": int(len(validation)),
            "max_abs_difference_pp": float(validation["difference_pp"].abs().max()),
        },
        "egypt": {
            "first_month": summary["first_month"],
            "first_food_index": float(summary["first_food_index"]),
            "last_month": summary["last_month"],
            "last_food_index": float(summary["last_food_index"]),
            "food_index_2015_01": float(summary["food_index_2015_01"]),
            "food_change_since_first_pct": float(summary["food_change_since_first_pct"]),
            "food_multiple_since_first": round(
                float(summary["last_food_index"]) / float(summary["first_food_index"]), 1),
            "peak_yoy_month": summary["peak_food_yoy_month"],
            "peak_yoy_pct": float(summary["peak_food_yoy_pct"]),
            "lowest_yoy_month": summary["lowest_food_yoy_month"],
            "lowest_yoy_pct": float(summary["lowest_food_yoy_pct"]),
            "latest_food_yoy_pct": float(summary["latest_food_yoy_pct"]),
            "latest_general_yoy_pct": float(summary["latest_general_yoy_pct"]),
            "avg_food_yoy_since_2022": float(summary["avg_food_yoy_since_2022"]),
            "worst_year": {
                "year": 2023,
                "food_yoy_pct": float(egypt_peak.get("food_yoy_pct", float("nan"))),
                "general_yoy_pct": float(egypt_peak.get("general_yoy_pct", float("nan"))),
                "food_minus_general_pp": float(egypt_peak.get("food_minus_general_pp", float("nan"))),
            },
            "latest_year": {
                "year": latest.get("year"),
                "status": latest.get("year_status"),
                "food_yoy_pct": latest.get("food_yoy_pct"),
                "general_yoy_pct": latest.get("general_yoy_pct"),
                "food_minus_general_pp": latest.get("food_minus_general_pp"),
            },
        },
        "currency": {
            "first_year": int(usd_first["year"]),
            "first_food_index_usd": float(usd_first["food_index_usd"]),
            "last_year": int(usd_last["year"]),
            "last_food_index_usd": float(usd_last["food_index_usd"]),
            "egp_per_usd_first": float(usd_first["egp_per_usd"]),
            "egp_per_usd_last": float(usd_last["egp_per_usd"]),
            "usd_multiple": round(float(usd_last["food_index_usd"]) / float(usd_first["food_index_usd"]), 1),
            "egp_multiple": round(float(usd_last["food_index_egp"]) / float(usd_first["food_index_egp"]), 1),
            "pearson_r_fx_vs_food": float(correlation["pearson_r"]),
            "pearson_years": int(correlation["years_paired"]),
        },
        "peers": {
            row["area_name"]: {
                "avg_food_inflation_2022_2025": float(row["avg_food_inflation_2022_2025"]),
                "rank": int(row["rank_among_peers"]),
            }
            for _, row in peers.iterrows()
        },
    }


def month_label(value: str) -> str:
    """'2023-09-01' -> 'September 2023', for readable prose."""
    return dt.datetime.strptime(value, "%Y-%m-%d").strftime("%B %Y")


def write_markdown(findings: dict) -> None:
    """A short auto-generated summary, so the numbers are always reproducible."""
    egypt = findings["egypt"]
    currency = findings["currency"]
    peers = findings["peers"]
    lines = [
        "# Key findings (generated)",
        "",
        f"Generated by `src/analyse.py` on {findings['generated_at_utc']}. "
        "Every number below is read from the query results in `outputs/`.",
        "",
        "## Egypt",
        "",
        f"- Food price index: **{egypt['first_food_index']:.1f}** in {month_label(egypt['first_month'])} "
        f"to **{egypt['last_food_index']:.1f}** in {month_label(egypt['last_month'])} "
        f"(2015 = 100), a multiple of **{egypt['food_multiple_since_first']}x**.",
        f"- Worst month for food inflation: **{month_label(egypt['peak_yoy_month'])}** at "
        f"**{egypt['peak_yoy_pct']:.1f}%** year on year.",
        f"- Calmest month: {month_label(egypt['lowest_yoy_month'])} at {egypt['lowest_yoy_pct']:.1f}%.",
        f"- 2023: food inflation **{egypt['worst_year']['food_yoy_pct']:.1f}%** against "
        f"all-items **{egypt['worst_year']['general_yoy_pct']:.1f}%** "
        f"(gap {egypt['worst_year']['food_minus_general_pp']:.1f} pp).",
        f"- Latest month ({month_label(egypt['last_month'])}): food **{egypt['latest_food_yoy_pct']:.1f}%**, "
        f"all items **{egypt['latest_general_yoy_pct']:.1f}%**.",
        f"- Average food inflation since January 2022: **{egypt['avg_food_yoy_since_2022']:.1f}%**.",
        "",
        "## Currency",
        "",
        f"- Food index in dollars: {currency['first_food_index_usd']:.2f} in {currency['first_year']} "
        f"to {currency['last_food_index_usd']:.2f} in {currency['last_year']} "
        f"(**{currency['usd_multiple']}x**), against **{currency['egp_multiple']}x** in pounds.",
        f"- EGP per USD: {currency['egp_per_usd_first']:.2f} to {currency['egp_per_usd_last']:.2f}.",
        f"- Pearson r between yearly pound depreciation and yearly food inflation: "
        f"**{currency['pearson_r_fx_vs_food']:.3f}** over {currency['pearson_years']} years.",
        "",
        "## Average food inflation, 2022-2025",
        "",
        "| Rank | Country | Average food inflation |",
        "| ---: | --- | ---: |",
    ]
    for name, values in sorted(peers.items(), key=lambda item: item[1]["rank"]):
        lines.append(f"| {values['rank']} | {name} | {values['avg_food_inflation_2022_2025']:.1f}% |")
    lines += [
        "",
        "## Data checks",
        "",
        f"- {findings['coverage']['countries']} countries, "
        f"{findings['coverage']['months_per_country']} months each, "
        f"{findings['coverage']['first_month']} to {findings['coverage']['last_month']}.",
        f"- Egypt months flagged official: {findings['coverage']['egypt_months_official']}, "
        f"estimated: {findings['coverage']['egypt_months_estimated']}.",
        f"- FAOSTAT all-items inflation against World Bank inflation: "
        f"max difference {findings['source_validation']['max_abs_difference_pp']:.2f} pp "
        f"over {findings['source_validation']['years_compared']} years.",
        "",
    ]
    (config.OUTPUTS / "key_findings.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    results = run_all()
    findings = build_findings(results)
    (config.OUTPUTS / "findings.json").write_text(
        json.dumps(findings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_markdown(findings)
    print("\n[ok  ] wrote outputs/findings.json and outputs/key_findings.md")
    egypt = findings["egypt"]
    print(f"       Egypt food index {egypt['first_food_index']:.1f} -> {egypt['last_food_index']:.1f} "
          f"({egypt['food_multiple_since_first']}x), peak {egypt['peak_yoy_pct']:.1f}% "
          f"in {egypt['peak_yoy_month']}, latest {egypt['latest_food_yoy_pct']:.1f}%")


if __name__ == "__main__":
    main()
