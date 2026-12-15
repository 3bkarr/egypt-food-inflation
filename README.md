# Egypt: what happened to food prices, 2000 to 2026

A small, reproducible analysis of food inflation in Egypt, written in Python and SQL. It downloads two public datasets, loads them into a four-table SQLite database, answers eleven questions in SQL, and draws six charts.

**The short answer:** food prices in Egypt are **30 times** their January 2000 level. Between January 2022 and June 2026 they rose by an average of **28.7% a year**, peaking at **73.6%** in September 2023. Food inflation is now around **5%**, below headline inflation for the first time in years, and most of the long rise is the pound losing value rather than the food basket getting dearer.

![Food and all-items prices in Egypt](charts/01_egypt_food_vs_all_items.png)

## Findings

1. **The level, not just the rate.** The food price index went from 20.3 in January 2000 to 618.4 in June 2026, against a 2015 average of 100. That is a multiple of 30.5. The all-items index over the same period went from 28.4 to 520.2, a multiple of 18.3. Food prices have risen much faster than prices in general.

2. **One extraordinary year.** Food inflation peaked at 73.6% in September 2023. In 2023 the yearly average was 63.8% for food against 33.9% for all items, a gap of 29.9 percentage points. The calmest month in the series is October 2019, at -4.8%.

3. **The reversal.** In 2025 food inflation averaged 5.5% against 14.1% for all items, so the gap turned negative (-8.6 points). In June 2026 food is at 5.4% and headline at 14.3%. The food shock has mostly worked through the index; headline inflation is now coming from elsewhere.

4. **The pound matters more than the world market.** Measured in pounds, the food index multiplied 28.4 times between 2000 and 2025. Measured in dollars, using the World Bank's annual average exchange rate, it multiplied 2.0 times (5.91 to 11.82). The pound went from 3.47 to 49.23 per dollar over the same period, and the correlation between yearly depreciation and yearly food inflation is **r = 0.743** across 25 years.

   ![The same food basket in pounds and in dollars](charts/06_egp_vs_usd_food_prices.png)

5. **Egypt is not alone, but it is near the top.** Average annual food inflation, 2022 to 2025: Türkiye 60.4%, **Egypt 31.5%**, Tunisia 10.3%, Romania 10.2%, Croatia 8.6%, Germany 7.3%, Morocco 6.4%, Jordan 1.7%. Egypt's food inflation was about four times Croatia's.

   ![Average food inflation, 2022-2025](charts/04_peer_comparison.png)

6. **The two sources agree.** FAOSTAT's all-items index and the World Bank's annual inflation rate come from different files and different pipelines. For Egypt, 2015 to 2025, the largest difference between them is **0.00 percentage points**. That is the check that tells me the loading step is not quietly corrupting something.

The generated summary of all of this is in [`outputs/key_findings.md`](outputs/key_findings.md), and the machine-readable version is [`outputs/findings.json`](outputs/findings.json). Both are written by `src/analyse.py` from the query results, so they cannot drift away from the data.

## Data

| Source | What it gives | Access |
| --- | --- | --- |
| [FAOSTAT, Consumer Price Indices (2015 = 100)](https://www.fao.org/faostat/en/#data/CP) | Monthly food and all-items consumer price indices for 247 countries, January 2000 to June 2026 | Free bulk download (one zip, one CSV). No login, no API key |
| [World Bank, World Development Indicators](https://data.worldbank.org/) | Annual official exchange rate (`PA.NUS.FCRF`) and annual consumer price inflation (`FP.CPI.TOTL.ZG`), 2000 to 2025 | Free JSON API. No login, no API key |

Both are free to reuse with attribution. Eight countries are loaded: Egypt (the subject), Croatia (the benchmark), and Morocco, Tunisia, Jordan, Türkiye, Romania and Germany as context.

The CPI is an index, not a price. FAOSTAT fixes the average of 2015 at 100, so an index of 618 means prices are 6.18 times their 2015 level. Inflation is the percentage change in that index. Year-on-year compares a month with the same month a year earlier, which removes the effect of Ramadan and the harvest calendar; month-on-month does not.

## How to run it

Needs Python 3.10 or newer. The first run downloads about 2 MB of data.

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

make all          # or run the four steps below
# python3 src/fetch_data.py    # download into data/raw/ (cached, use --force to refetch)
# python3 src/load_db.py       # build data/egypt_food.db from sql/01_schema.sql
# python3 src/analyse.py       # run sql/02_analysis.sql, write outputs/
# python3 src/charts.py        # draw charts/

make test         # python3 -m unittest discover -s tests -v
```

Every step is idempotent: run it twice and you get the same result.

## What is in the repo

```
src/config.py          every path, URL and country list in one place
src/fetch_data.py      step 1: download the two sources into data/raw/
src/load_db.py         step 2: parse, reshape, load into SQLite, print data checks
src/analyse.py         step 3: run each named query, save CSVs, write findings
src/charts.py          step 4: draw the six charts from the CSVs
sql/01_schema.sql      the four tables
sql/02_analysis.sql    eleven named queries, each with a comment on what it answers
outputs/               one CSV per query, plus findings.json and key_findings.md
charts/                the PNGs used above
tests/                 unittest checks on the data and on the numbers in this file
NOTES_AR.md            my own notes, in Arabic, explaining every part of the project
```

The database is a small star schema:

```
dim_area ──< fact_cpi_monthly >── dim_date        (who and when, monthly index values)
     └────< fact_macro_annual                     (who and when, yearly exchange rate and inflation)
```

## Method notes

- **Inflation is computed in SQL, not in pandas.** `LAG(index, 12) OVER (ORDER BY month_date)` is the whole trick behind year-on-year. Doing it in the query keeps the definition in one place and lets anyone check it.
- **Partial years are flagged, not hidden.** `q04` marks 2026 as `partial` because the data stops in June, and the peer ranking in `q08` uses complete years only so a half year cannot distort it.
- **The rolling average uses an explicit frame.** `ROWS BETWEEN 11 PRECEDING AND CURRENT ROW` is the twelve months ending in the current row. Without the frame clause the window would cover the whole table.
- **The correlation is computed twice.** Once in SQL (`q10`, from the formula for Pearson r) and once in Python in the test suite. If the two disagree, one of them is wrong.
- **Annual exchange rates smooth over the devaluations.** The pound was floated on [3 November 2016](https://www.reuters.com/article/markets/commodities/egypt-floats-pound-eyes-imf-deal-within-days-idUSL8N1D45AH/) and again on [6 March 2024](https://www.reuters.com/world/middle-east/egypt-raises-interest-rates-by-600-bps-pound-tumbles-2024-03-06/), so an annual average understates what happened inside those years. The monthly CPI does not have this problem; the exchange rate does.

## Limitations

- The index measures prices, not the amount people buy, so it says nothing about how households coped, or about subsidised bread, which is not priced at market rates.
- The correlation between depreciation and food inflation is an association. It is consistent with import costs being passed through to shelves, but this dataset cannot prove that channel.
- 196 of Egypt's 318 months carry FAOSTAT flag `X` (an FAO estimate) rather than `A` (an official figure). The all-items index built from those months matches the World Bank's annual inflation exactly, so I use the whole series, but the distinction is in `q01` for anyone who wants to filter.
- Food is one aggregate here. FAOSTAT's country file does not break it into bread, meat and vegetables, so this analysis cannot say which items drove the spike.

## What I would do next

1. Split the food index by product using a national source (CAPMAS publishes the monthly CPI by division), to see whether the 2023 spike was bread, meat or vegetables.
2. Add monthly exchange rates instead of annual averages, so the pass-through of a devaluation can be measured with a lag instead of described.
3. Wrap the pipeline in a scheduled job that re-downloads the sources and opens a diff when a new month of data changes a past figure.
