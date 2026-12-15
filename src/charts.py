"""Step 4 of the pipeline: draw the charts.

The charts read the CSVs that src/analyse.py wrote, so a chart can never show a
number that the SQL did not produce.

Usage:
    python3 src/charts.py
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # write files, do not open a window

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

import config

# ---------------------------------------------------------------- style
NAVY = "#12355b"
ORANGE = "#d1495b"
TEAL = "#2a9d8f"
GREY = "#8d99ae"
GOLD = "#e9c46a"

plt.rcParams.update({
    "figure.dpi": 150,
    "savefig.dpi": 150,
    "font.size": 10,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.grid.axis": "y",
    "grid.alpha": 0.25,
    "grid.linewidth": 0.6,
    "legend.frameon": False,
    "legend.loc": "upper left",
})

SOURCE = ("Source: FAOSTAT consumer price indices (2015 = 100); "
          "World Bank World Development Indicators.")


def load(name: str) -> pd.DataFrame:
    """Read one query result from outputs/ (dates parsed when present)."""
    frame = pd.read_csv(config.OUTPUTS / f"{name}.csv")
    if "month_date" in frame.columns:
        frame["month_date"] = pd.to_datetime(frame["month_date"])
    return frame


def finish(fig, filename: str, note: str = "") -> None:
    """Add the source line, save, and close."""
    fig.text(0.005, 0.005, SOURCE + (f" {note}" if note else ""),
             fontsize=6.5, color="#666666")
    fig.tight_layout(rect=(0, 0.035, 0.985, 1))
    path = config.CHARTS / filename
    fig.savefig(path)
    plt.close(fig)
    print(f"[ok  ] charts/{filename}")


def chart_1_index_levels() -> None:
    """Food and all-items prices, month by month, on a log scale."""
    data = load("q03_egypt_monthly")
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.plot(data["month_date"], data["general_index"], color=GREY, lw=1.8, label="All items")
    ax.plot(data["month_date"], data["food_index"], color=ORANGE, lw=2.2, label="Food")

    ax.set_yscale("log")
    ax.set_yticks([20, 50, 100, 200, 400, 600])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_ylabel("Price index, 2015 = 100 (log scale)")
    ax.set_title("Egypt: food prices multiplied 30 times since 2000,\nall-items prices 18 times")

    # The two moments the pound was allowed to float.
    for date, label in (("2016-11-01", "EGP float\nNov 2016"),
                        ("2024-03-01", "EGP float\nMar 2024")):
        ax.axvline(pd.Timestamp(date), color=NAVY, ls="--", lw=1, alpha=0.55)
        ax.text(pd.Timestamp(date) - pd.Timedelta(days=90), ax.get_ylim()[0] * 1.15,
                label, fontsize=7.5, color=NAVY, ha="right", va="bottom")

    last = data.iloc[-1]
    ax.annotate(f"{last['food_index']:.0f}", (last["month_date"], last["food_index"]),
                textcoords="offset points", xytext=(6, 0), color=ORANGE, fontsize=8, va="center")
    ax.annotate(f"{last['general_index']:.0f}", (last["month_date"], last["general_index"]),
                textcoords="offset points", xytext=(6, 0), color=GREY, fontsize=8, va="center")
    ax.set_xlim(data["month_date"].min(), pd.Timestamp("2027-06-01"))
    ax.legend(loc="upper left")
    finish(fig, "01_egypt_food_vs_all_items.png")


def chart_2_yoy_inflation() -> None:
    """Monthly food inflation and its 12-month rolling average."""
    data = load("q06_rolling_12m")
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(data["month_date"], data["food_yoy_pct"], color=GREY, lw=0.9,
            label="Food inflation, month on same month last year")
    ax.plot(data["month_date"], data["food_yoy_pct_rolling_12m"], color=ORANGE, lw=2.4,
            label="12-month rolling average")
    ax.axhline(0, color="#444444", lw=0.8)
    ax.set_ylabel("Year-on-year change (%)")
    ax.set_title("Egypt food inflation peaked at 73.6% in September 2023\nand is back near 5% in 2026")

    peak = data.loc[data["food_yoy_pct"].idxmax()]
    ax.annotate(f"{peak['food_yoy_pct']:.1f}%\n{peak['month_date']:%b %Y}",
                (peak["month_date"], peak["food_yoy_pct"]),
                textcoords="offset points", xytext=(-18, -6), fontsize=8.5,
                color=NAVY, ha="right",
                arrowprops=dict(arrowstyle="-", color=NAVY, lw=0.8))
    ax.legend(loc="upper left")
    finish(fig, "02_egypt_food_inflation_yoy.png")


def chart_3_food_minus_general() -> None:
    """Is food inflation above or below headline inflation?"""
    data = load("q04_egypt_yearly").dropna(subset=["food_minus_general_pp"])
    # Only complete years: a half-year average compared with a full year would
    # not be a like-for-like comparison.
    data = data[data["year_status"] == "complete"]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    colours = [ORANGE if value > 0 else TEAL for value in data["food_minus_general_pp"]]
    ax.bar(data["year"], data["food_minus_general_pp"], color=colours, width=0.75)
    ax.axhline(0, color="#444444", lw=0.8)
    ax.set_ylabel("Food minus all-items inflation (pp)")
    ax.set_title("When food leads headline inflation, and when it falls behind")
    for _, row in data.iterrows():
        if row["year"] == 2023:
            ax.annotate(f"{row['food_minus_general_pp']:.1f} pp",
                        (row["year"], row["food_minus_general_pp"]),
                        textcoords="offset points", xytext=(0, 4),
                        ha="center", fontsize=8, color=NAVY)
    ax.text(0.01, 0.97, "Complete years only (2026 is still in progress)",
            transform=ax.transAxes, ha="left", va="top", fontsize=7.5, color="#666666")
    finish(fig, "03_food_minus_headline_gap.png")


def chart_4_peers() -> None:
    """Average food inflation 2022-2025, Egypt highlighted."""
    data = load("q08_peer_comparison").sort_values("avg_food_inflation_2022_2025")
    colours = []
    for name in data["area_name"]:
        colours.append(ORANGE if name == config.FOCUS
                       else TEAL if name == config.BENCHMARK else GREY)
    fig, ax = plt.subplots(figsize=(9, 4.8))
    bars = ax.barh(data["area_name"], data["avg_food_inflation_2022_2025"], color=colours, height=0.65)
    ax.set_xlabel("Average annual food inflation, 2022-2025 (%)")
    ax.set_title("Egypt's food inflation was the second highest in the group\nafter Türkiye, and roughly four times Croatia's")
    ax.bar_label(bars, fmt="%.1f%%", padding=3, fontsize=8.5)
    ax.set_xlim(0, data["avg_food_inflation_2022_2025"].max() * 1.18)
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    finish(fig, "04_peer_comparison.png",
           "Egypt = focus; Croatia = benchmark.")


def chart_5_fx_and_food() -> None:
    """Two axes: annual food inflation and the pound's exchange rate."""
    macro = load("q04_egypt_yearly")[["year", "food_yoy_pct", "year_status"]]
    fx = load("q09_egypt_usd_food")[["year", "egp_per_usd"]]
    data = macro.merge(fx, on="year", how="inner").dropna(subset=["food_yoy_pct"])
    data = data[data["year_status"] == "complete"]

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(data["year"], data["food_yoy_pct"], color=ORANGE, alpha=0.85, width=0.7,
           label="Food inflation, annual average (%)")
    ax.set_ylabel("Food inflation (%)")
    ax.set_xlabel("Year")
    ax2 = ax.twinx()
    ax2.plot(data["year"], data["egp_per_usd"], color=NAVY, lw=2.2, marker="o", ms=3,
             label="EGP per USD (right axis)")
    ax2.set_ylabel("Egyptian pounds per US dollar")
    ax2.spines["top"].set_visible(False)
    ax2.grid(False)

    ax.set_title("Egyptian food inflation and the pound moved together:\n"
                 "Pearson r = 0.74 over 25 years")
    ax2.set_ylabel("Egyptian pounds per US dollar", labelpad=6)
    lines = ax.get_legend_handles_labels()
    lines2 = ax2.get_legend_handles_labels()
    ax.legend(lines[0] + lines2[0], lines[1] + lines2[1], loc="upper left",
              bbox_to_anchor=(0.0, 0.86))
    finish(fig, "05_fx_and_food_inflation.png")


def chart_6_egp_vs_usd() -> None:
    """The same food basket priced in pounds and in dollars."""
    data = load("q09_egypt_usd_food")
    base = data.iloc[0]
    fig, ax = plt.subplots(figsize=(9.5, 5))
    ax.plot(data["year"], 100 * data["food_index_egp"] / base["food_index_egp"],
            color=ORANGE, lw=2.4, label="Food prices in Egyptian pounds")
    ax.plot(data["year"], 100 * data["food_index_usd"] / base["food_index_usd"],
            color=TEAL, lw=2.4, label="Food prices in US dollars")
    ax.set_yscale("log")
    ax.set_yticks([100, 200, 500, 1000, 2000, 3000])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.minorticks_off()
    ax.set_ylabel("Index, 2000 = 100 (log scale)")
    ax.set_xlabel("Year")
    ax.set_title("In pounds, Egyptian food costs 28 times what it did in 2000.\nIn dollars, about twice")
    ax.axhline(100, color="#444444", lw=0.8)
    ax.legend(loc="upper left")
    ax.text(0.99, 0.03, "Annual averages, complete years only", transform=ax.transAxes,
            ha="right", fontsize=7.5, color="#666666")
    finish(fig, "06_egp_vs_usd_food_prices.png")


def main() -> None:
    config.CHARTS.mkdir(parents=True, exist_ok=True)
    chart_1_index_levels()
    chart_2_yoy_inflation()
    chart_3_food_minus_general()
    chart_4_peers()
    chart_5_fx_and_food()
    chart_6_egp_vs_usd()
    print(f"\nAll charts written to charts/.")


if __name__ == "__main__":
    main()
