"""Checks on the pipeline output.

These are deliberately boring assertions: they catch the mistakes that actually
happen in this kind of work, which are duplicated rows, a broken lag, a window
that quietly covers the whole table, and prose that stops matching the data.

Run with:
    python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sqlite3
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import config  # noqa: E402


def read_output(name: str) -> pd.DataFrame:
    return pd.read_csv(config.OUTPUTS / f"{name}.csv")


class TestDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not config.DB_PATH.exists():
            raise unittest.SkipTest("database missing: run `make all` first")
        cls.conn = sqlite3.connect(config.DB_PATH)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.conn.close()

    def test_tables_have_rows(self) -> None:
        expected = {"dim_area": 8, "dim_date": 300, "fact_cpi_monthly": 2500,
                    "fact_macro_annual": 200}
        for table, minimum in expected.items():
            with self.subTest(table=table):
                count = self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                self.assertGreaterEqual(count, minimum)

    def test_no_duplicate_country_months(self) -> None:
        duplicates = self.conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT area_name, month_date FROM fact_cpi_monthly
                GROUP BY area_name, month_date HAVING COUNT(*) > 1)
            """
        ).fetchone()[0]
        self.assertEqual(duplicates, 0)

    def test_every_country_covers_the_same_months(self) -> None:
        rows = self.conn.execute(
            "SELECT area_name, COUNT(*) FROM fact_cpi_monthly GROUP BY area_name"
        ).fetchall()
        self.assertEqual(len({count for _, count in rows}), 1,
                         f"countries have different coverage: {rows}")

    def test_indices_are_positive(self) -> None:
        bad = self.conn.execute(
            "SELECT COUNT(*) FROM fact_cpi_monthly WHERE food_index <= 0 OR general_index <= 0"
        ).fetchone()[0]
        self.assertEqual(bad, 0)

    def test_every_month_has_a_calendar_row(self) -> None:
        orphans = self.conn.execute(
            """
            SELECT COUNT(*) FROM fact_cpi_monthly f
            LEFT JOIN dim_date d ON d.month_date = f.month_date
            WHERE d.month_date IS NULL
            """
        ).fetchone()[0]
        self.assertEqual(orphans, 0)


class TestAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.findings = json.loads((config.OUTPUTS / "findings.json").read_text())
        cls.monthly = read_output("q03_egypt_monthly")
        cls.yearly = read_output("q04_egypt_yearly")
        cls.rolling = read_output("q06_rolling_12m")
        cls.usd = read_output("q09_egypt_usd_food")
        cls.validation = read_output("q02_source_validation")
        cls.conn = sqlite3.connect(config.DB_PATH)

    def test_yoy_matches_a_manual_calculation(self) -> None:
        """Recompute year-on-year from the unrounded index in the database.

        The CSV rounds the index to one decimal, so recomputing from the CSV
        would drift by a few tenths on the small early values.
        """
        months = self.monthly["month_date"].tolist()
        for position in (12, 150, 300):
            current, year_earlier = months[position], months[position - 12]
            rows = dict(self.conn.execute(
                """
                SELECT month_date, food_index FROM fact_cpi_monthly
                WHERE area_name = 'Egypt' AND month_date IN (?, ?)
                """,
                (current, year_earlier),
            ).fetchall())
            expected = 100 * (rows[current] / rows[year_earlier] - 1)
            with self.subTest(position=position):
                self.assertAlmostEqual(self.monthly["food_yoy_pct"].iloc[position],
                                       expected, delta=0.02)

    def test_first_year_has_no_year_on_year_change(self) -> None:
        self.assertTrue(self.monthly.iloc[:12]["food_yoy_pct"].isna().all())

    def test_rolling_window_starts_at_one_and_ends_at_twelve(self) -> None:
        self.assertEqual(self.rolling["months_in_window"].iloc[0], 1)
        self.assertEqual(self.rolling["months_in_window"].iloc[-1], 12)

    def test_rolling_value_is_the_mean_of_its_window(self) -> None:
        last = self.rolling.iloc[-1]
        window = self.rolling["food_yoy_pct"].tail(12)
        self.assertAlmostEqual(last["food_yoy_pct_rolling_12m"], window.mean(), delta=0.01)

    def test_pearson_matches_numpy(self) -> None:
        complete = self.yearly[self.yearly["year_status"] == "complete"]
        merged = complete[["year", "food_yoy_pct"]].merge(
            self.usd[["year", "egp_per_usd"]], on="year", how="inner")
        merged["fx_yoy_pct"] = merged["egp_per_usd"].pct_change() * 100
        paired = merged.dropna(subset=["fx_yoy_pct", "food_yoy_pct"])
        expected = np.corrcoef(paired["fx_yoy_pct"], paired["food_yoy_pct"])[0, 1]
        self.assertAlmostEqual(self.findings["currency"]["pearson_r_fx_vs_food"],
                               expected, delta=0.005)

    def test_world_bank_and_faostat_agree(self) -> None:
        self.assertLess(self.validation["difference_pp"].abs().max(), 0.05)

    def test_findings_match_the_query_results(self) -> None:
        egypt = self.findings["egypt"]
        self.assertEqual(egypt["peak_yoy_pct"], round(self.monthly["food_yoy_pct"].max(), 1))
        self.assertEqual(egypt["last_food_index"], round(self.monthly["food_index"].iloc[-1], 1))
        self.assertEqual(egypt["first_month"], self.monthly["month_date"].iloc[0])
        self.assertEqual(self.findings["currency"]["pearson_years"],
                         len(self.usd) - 1)  # one year is lost to the first change

    def test_readme_still_quotes_the_current_numbers(self) -> None:
        """If the data is refreshed, this test reminds you to update the prose."""
        readme = (config.ROOT / "README.md").read_text(encoding="utf-8")
        egypt = self.findings["egypt"]
        currency = self.findings["currency"]
        for value in (f"{egypt['peak_yoy_pct']:.1f}%",
                      f"{egypt['food_multiple_since_first']:.1f}",
                      f"{currency['pearson_r_fx_vs_food']:.3f}",
                      f"{currency['usd_multiple']:.1f} times"):
            with self.subTest(value=value):
                self.assertIn(value, readme)


if __name__ == "__main__":
    unittest.main()
