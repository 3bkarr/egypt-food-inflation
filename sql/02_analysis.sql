-- ---------------------------------------------------------------------------
-- The analysis, as named queries.
--
-- Each block starts with a "-- name:" line. src/analyse.py splits the file on
-- those lines, runs every query and writes one CSV per query into outputs/.
-- Read the queries top to bottom: they go from "is the data any good?" to
-- "what actually happened?" to "why?".
-- ---------------------------------------------------------------------------

-- name: q01_data_coverage
-- what: How much data do we have per country, and how many values are official
--       figures (flag A) rather than FAO estimates (flag X)? Always check this
--       before trusting any number further down.
SELECT
    a.area_name,
    a.role,
    COUNT(f.month_date)                                     AS months,
    MIN(f.month_date)                                       AS first_month,
    MAX(f.month_date)                                       AS last_month,
    SUM(CASE WHEN f.food_flag = 'A' THEN 1 ELSE 0 END)      AS food_months_official,
    SUM(CASE WHEN f.food_flag = 'X' THEN 1 ELSE 0 END)      AS food_months_estimated
FROM dim_area a
LEFT JOIN fact_cpi_monthly f ON f.area_name = a.area_name
GROUP BY a.area_name, a.role
ORDER BY CASE a.role WHEN 'focus' THEN 0 WHEN 'benchmark' THEN 1 ELSE 2 END,
         a.area_name;

-- name: q02_source_validation
-- what: Two independent sources, one number. FAOSTAT's all-items index and the
--       World Bank's annual inflation rate should agree. If they did not, the
--       pipeline or the data would be wrong, so this query is the safety net.
WITH yearly AS (
    SELECT f.area_name, d.year, AVG(f.general_index) AS general_index
    FROM fact_cpi_monthly f
    JOIN dim_date d ON d.month_date = f.month_date
    WHERE f.area_name = 'Egypt'
    GROUP BY f.area_name, d.year
),
faostat_yoy AS (
    SELECT year,
           100.0 * (general_index / LAG(general_index) OVER (ORDER BY year) - 1) AS faostat_inflation
    FROM yearly
)
SELECT
    m.year,
    ROUND(y.faostat_inflation, 2)            AS faostat_general_yoy,
    ROUND(m.inflation_pct, 2)                AS worldbank_inflation,
    ROUND(y.faostat_inflation - m.inflation_pct, 2) AS difference_pp
FROM fact_macro_annual m
JOIN faostat_yoy y ON y.year = m.year
WHERE m.area_name = 'Egypt' AND m.year >= 2015
ORDER BY m.year;

-- name: q03_egypt_monthly
-- what: The core series: food and all-items prices in Egypt, month by month,
--       with the two changes people actually quote.
--         MoM = change against the previous month
--         YoY = change against the same month a year earlier (removes seasonality)
--       LAG() looks backwards in the ordered result, that is all a window
--       function is.
WITH monthly AS (
    SELECT
        f.month_date,
        d.year,
        d.month_no,
        d.month_name,
        f.food_index,
        f.general_index,
        LAG(f.food_index, 1)  OVER (ORDER BY f.month_date) AS food_prev_month,
        LAG(f.food_index, 12) OVER (ORDER BY f.month_date) AS food_prev_year,
        LAG(f.general_index, 12) OVER (ORDER BY f.month_date) AS general_prev_year
    FROM fact_cpi_monthly f
    JOIN dim_date d ON d.month_date = f.month_date
    WHERE f.area_name = 'Egypt'
)
SELECT
    month_date,
    year,
    month_no,
    month_name,
    ROUND(food_index, 1)                                     AS food_index,
    ROUND(general_index, 1)                                  AS general_index,
    ROUND(100.0 * (food_index / food_prev_month - 1), 2)     AS food_mom_pct,
    ROUND(100.0 * (food_index / food_prev_year - 1), 2)      AS food_yoy_pct,
    ROUND(100.0 * (general_index / general_prev_year - 1), 2) AS general_yoy_pct
FROM monthly
ORDER BY month_date;

-- name: q04_egypt_yearly
-- what: The monthly noise rolled up to one row per year: average index,
--       annual inflation, and the gap between food and all items.
--       2026 only has January to June, so it is flagged as partial.
WITH yearly AS (
    SELECT
        d.year,
        COUNT(*)                    AS months_in_year,
        AVG(f.food_index)           AS food_index,
        AVG(f.general_index)        AS general_index
    FROM fact_cpi_monthly f
    JOIN dim_date d ON d.month_date = f.month_date
    WHERE f.area_name = 'Egypt'
    GROUP BY d.year
),
with_change AS (
    SELECT
        year,
        months_in_year,
        food_index,
        general_index,
        100.0 * (food_index / LAG(food_index) OVER (ORDER BY year) - 1)       AS food_yoy_pct,
        100.0 * (general_index / LAG(general_index) OVER (ORDER BY year) - 1) AS general_yoy_pct
    FROM yearly
)
SELECT
    year,
    months_in_year,
    CASE WHEN months_in_year = 12 THEN 'complete' ELSE 'partial' END AS year_status,
    ROUND(food_index, 1)                        AS avg_food_index,
    ROUND(general_index, 1)                     AS avg_general_index,
    ROUND(food_yoy_pct, 1)                      AS food_yoy_pct,
    ROUND(general_yoy_pct, 1)                   AS general_yoy_pct,
    ROUND(food_yoy_pct - general_yoy_pct, 1)    AS food_minus_general_pp
FROM with_change
ORDER BY year;

-- name: q05_top_inflation_months
-- what: The ten worst months for food inflation since 2001, and the ten
--       calmest. Same window function, opposite sort.
WITH monthly AS (
    SELECT
        f.month_date,
        f.food_index,
        LAG(f.food_index, 12) OVER (ORDER BY f.month_date) AS food_prev_year
    FROM fact_cpi_monthly f
    WHERE f.area_name = 'Egypt'
),
with_yoy AS (
    SELECT month_date,
           food_index,
           100.0 * (food_index / food_prev_year - 1) AS food_yoy_pct
    FROM monthly
    WHERE food_prev_year IS NOT NULL
),
ranked AS (
    SELECT month_date, food_index, food_yoy_pct,
           ROW_NUMBER() OVER (ORDER BY food_yoy_pct DESC) AS rank_highest,
           ROW_NUMBER() OVER (ORDER BY food_yoy_pct ASC)  AS rank_lowest
    FROM with_yoy
)
SELECT
    CASE WHEN rank_highest <= 10 THEN 'highest' ELSE 'lowest' END AS group_label,
    month_date,
    ROUND(food_index, 1)    AS food_index,
    ROUND(food_yoy_pct, 1)  AS food_yoy_pct
FROM ranked
WHERE rank_highest <= 10 OR rank_lowest <= 10
ORDER BY group_label, food_yoy_pct DESC;

-- name: q06_rolling_12m
-- what: A 12-month rolling average of food inflation: the average of this
--       month and the eleven before it. This is the line that shows the trend
--       instead of the monthly spikes. Note the frame clause: without it,
--       the window would cover the whole table.
WITH monthly AS (
    SELECT
        f.month_date,
        LAG(f.food_index, 12) OVER (ORDER BY f.month_date) AS food_prev_year,
        f.food_index
    FROM fact_cpi_monthly f
    WHERE f.area_name = 'Egypt'
),
with_yoy AS (
    SELECT month_date,
           100.0 * (food_index / food_prev_year - 1) AS food_yoy_pct
    FROM monthly
    WHERE food_prev_year IS NOT NULL
)
SELECT
    month_date,
    ROUND(food_yoy_pct, 2) AS food_yoy_pct,
    ROUND(AVG(food_yoy_pct) OVER (
        ORDER BY month_date
        ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
    ), 2) AS food_yoy_pct_rolling_12m,
    COUNT(*) OVER (
        ORDER BY month_date
        ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
    ) AS months_in_window
FROM with_yoy
ORDER BY month_date;

-- name: q07_egypt_summary
-- what: One row with the numbers quoted in the README. Writing the summary as
--       a query means the prose can never drift away from the data.
WITH monthly AS (
    SELECT
        f.month_date,
        f.food_index,
        f.general_index,
        LAG(f.food_index, 12) OVER (ORDER BY f.month_date) AS food_prev_year,
        LAG(f.general_index, 12) OVER (ORDER BY f.month_date) AS general_prev_year
    FROM fact_cpi_monthly f
    WHERE f.area_name = 'Egypt'
),
with_yoy AS (
    SELECT month_date,
           100.0 * (food_index / food_prev_year - 1)      AS food_yoy_pct,
           100.0 * (general_index / general_prev_year - 1) AS general_yoy_pct
    FROM monthly
    WHERE food_prev_year IS NOT NULL
)
SELECT
    (SELECT month_date FROM monthly ORDER BY month_date ASC LIMIT 1)  AS first_month,
    (SELECT ROUND(food_index, 1) FROM monthly ORDER BY month_date ASC LIMIT 1) AS first_food_index,
    (SELECT month_date FROM monthly ORDER BY month_date DESC LIMIT 1) AS last_month,
    (SELECT ROUND(food_index, 1) FROM monthly ORDER BY month_date DESC LIMIT 1) AS last_food_index,
    (SELECT ROUND(100.0 * ((SELECT food_index FROM monthly ORDER BY month_date DESC LIMIT 1)
                           / (SELECT food_index FROM monthly ORDER BY month_date ASC LIMIT 1) - 1), 0))
                                                                      AS food_change_since_first_pct,
    (SELECT ROUND(food_index, 1) FROM monthly
      WHERE month_date = '2015-01-01')                                AS food_index_2015_01,
    (SELECT month_date FROM with_yoy ORDER BY food_yoy_pct DESC LIMIT 1) AS peak_food_yoy_month,
    (SELECT ROUND(food_yoy_pct, 1) FROM with_yoy ORDER BY food_yoy_pct DESC LIMIT 1) AS peak_food_yoy_pct,
    (SELECT month_date FROM with_yoy ORDER BY food_yoy_pct ASC LIMIT 1) AS lowest_food_yoy_month,
    (SELECT ROUND(food_yoy_pct, 1) FROM with_yoy ORDER BY food_yoy_pct ASC LIMIT 1) AS lowest_food_yoy_pct,
    (SELECT ROUND(food_yoy_pct, 1) FROM with_yoy ORDER BY month_date DESC LIMIT 1) AS latest_food_yoy_pct,
    (SELECT ROUND(general_yoy_pct, 1) FROM with_yoy ORDER BY month_date DESC LIMIT 1) AS latest_general_yoy_pct,
    (SELECT ROUND(AVG(food_yoy_pct), 1) FROM with_yoy
      WHERE month_date >= '2022-01-01')                               AS avg_food_yoy_since_2022;

-- name: q08_peer_comparison
-- what: Egypt against its neighbours, Croatia (the country of the job
--       application) and Germany. Complete years only, so a partial 2026
--       cannot distort the ranking. RANK() is computed over the aggregated
--       result, which is why it lives in the outer query.
WITH yearly AS (
    SELECT
        f.area_name,
        d.year,
        COUNT(*)             AS months_in_year,
        AVG(f.food_index)    AS food_index
    FROM fact_cpi_monthly f
    JOIN dim_date d ON d.month_date = f.month_date
    GROUP BY f.area_name, d.year
),
with_change AS (
    SELECT
        area_name,
        year,
        months_in_year,
        100.0 * (food_index / LAG(food_index) OVER (
            PARTITION BY area_name ORDER BY year) - 1) AS food_yoy_pct
    FROM yearly
),
period AS (
    SELECT
        area_name,
        AVG(food_yoy_pct) AS avg_food_yoy_pct,
        COUNT(*)          AS years_counted
    FROM with_change
    WHERE year BETWEEN 2022 AND 2025 AND months_in_year = 12
    GROUP BY area_name
)
SELECT
    area_name,
    ROUND(avg_food_yoy_pct, 1) AS avg_food_inflation_2022_2025,
    years_counted,
    RANK() OVER (ORDER BY avg_food_yoy_pct DESC) AS rank_among_peers
FROM period
ORDER BY rank_among_peers;

-- name: q09_egypt_usd_food
-- what: The same food index divided by the average exchange rate: what
--       Egyptian food cost in dollars. If the index climbs in dollars too, the
--       price rise is real; if it is flat, the rise is the pound losing value.
WITH yearly AS (
    SELECT
        d.year,
        COUNT(*)              AS months_in_year,
        AVG(f.food_index)     AS food_index
    FROM fact_cpi_monthly f
    JOIN dim_date d ON d.month_date = f.month_date
    WHERE f.area_name = 'Egypt'
    GROUP BY d.year
)
SELECT
    y.year,
    ROUND(y.food_index, 1)                            AS food_index_egp,
    ROUND(m.fx_lcu_per_usd, 2)                        AS egp_per_usd,
    ROUND(y.food_index / m.fx_lcu_per_usd, 2)         AS food_index_usd
FROM yearly y
JOIN fact_macro_annual m
  ON m.area_name = 'Egypt' AND m.year = y.year
WHERE y.months_in_year = 12
ORDER BY y.year;

-- name: q10_fx_vs_food_correlation
-- what: Pearson correlation between the yearly change of the pound and yearly
--       food inflation. Pearson r is just a formula, so SQL can do it:
--         r = (n*SUM(xy) - SUM(x)*SUM(y)) / SQRT((n*SUM(x^2)-SUM(x)^2) * (n*SUM(y^2)-SUM(y)^2))
--       It measures how tightly the two move together, from -1 to +1. It says
--       nothing about which one causes the other.
WITH yearly AS (
    SELECT
        d.year,
        COUNT(*)          AS months_in_year,
        AVG(f.food_index) AS food_index
    FROM fact_cpi_monthly f
    JOIN dim_date d ON d.month_date = f.month_date
    WHERE f.area_name = 'Egypt'
    GROUP BY d.year
),
food AS (
    SELECT year,
           100.0 * (food_index / LAG(food_index) OVER (ORDER BY year) - 1) AS food_yoy_pct
    FROM yearly
    WHERE months_in_year = 12
),
paired AS (
    SELECT
        100.0 * (m.fx_lcu_per_usd / LAG(m.fx_lcu_per_usd) OVER (ORDER BY m.year) - 1) AS fx_yoy_pct,
        f.food_yoy_pct
    FROM fact_macro_annual m
    JOIN food f ON f.year = m.year
    WHERE m.area_name = 'Egypt'
)
SELECT
    COUNT(*) AS years_paired,
    ROUND((COUNT(*) * SUM(fx_yoy_pct * food_yoy_pct) - SUM(fx_yoy_pct) * SUM(food_yoy_pct))
        / SQRT(
            (COUNT(*) * SUM(fx_yoy_pct * fx_yoy_pct) - SUM(fx_yoy_pct) * SUM(fx_yoy_pct))
          * (COUNT(*) * SUM(food_yoy_pct * food_yoy_pct) - SUM(food_yoy_pct) * SUM(food_yoy_pct))
          ), 3) AS pearson_r
FROM paired
WHERE fx_yoy_pct IS NOT NULL AND food_yoy_pct IS NOT NULL;

-- name: q11_egypt_vs_croatia
-- what: The last three years side by side: Egypt and Croatia, the country the
--       job application targets. Same window function, partitioned by country
--       this time, then pivoted into two columns with CASE.
WITH monthly AS (
    SELECT
        f.area_name,
        f.month_date,
        f.food_index,
        LAG(f.food_index, 12) OVER (
            PARTITION BY f.area_name ORDER BY f.month_date) AS food_prev_year
    FROM fact_cpi_monthly f
    WHERE f.area_name IN ('Egypt', 'Croatia')
),
with_yoy AS (
    SELECT
        area_name,
        month_date,
        100.0 * (food_index / food_prev_year - 1) AS food_yoy_pct
    FROM monthly
    WHERE food_prev_year IS NOT NULL
)
SELECT
    month_date,
    MAX(CASE WHEN area_name = 'Egypt'   THEN ROUND(food_yoy_pct, 2) END) AS egypt_food_yoy_pct,
    MAX(CASE WHEN area_name = 'Croatia' THEN ROUND(food_yoy_pct, 2) END) AS croatia_food_yoy_pct
FROM with_yoy
WHERE month_date >= '2023-07-01'
GROUP BY month_date
ORDER BY month_date;
