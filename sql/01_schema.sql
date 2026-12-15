-- ---------------------------------------------------------------------------
-- Schema: a small star schema around monthly consumer price indices.
--
--   dim_area          one row per country
--   dim_date          one row per calendar month
--   fact_cpi_monthly  the index values (food and all-items) per country-month
--   fact_macro_annual one row per country-year: exchange rate and annual inflation
--
-- The DDL and every query in this project are plain ANSI SQL: the only
-- SQLite-specific thing is how we connect. Window functions, CTEs and
-- COALESCE all exist in PostgreSQL and Oracle too.
-- ---------------------------------------------------------------------------

DROP TABLE IF EXISTS fact_cpi_monthly;
DROP TABLE IF EXISTS fact_macro_annual;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_area;

CREATE TABLE dim_area (
    area_name  VARCHAR(64)  NOT NULL PRIMARY KEY,
    iso3       VARCHAR(3)   NOT NULL,
    role       VARCHAR(16)  NOT NULL   -- 'focus', 'peer' or 'benchmark'
);

CREATE TABLE dim_date (
    month_date  VARCHAR(10) NOT NULL PRIMARY KEY,  -- ISO 'YYYY-MM-01'
    year        INTEGER     NOT NULL,
    month_no    INTEGER     NOT NULL,              -- 1..12
    month_name  VARCHAR(12) NOT NULL,
    quarter     INTEGER     NOT NULL
);

CREATE TABLE fact_cpi_monthly (
    area_name      VARCHAR(64) NOT NULL REFERENCES dim_area (area_name),
    month_date     VARCHAR(10) NOT NULL REFERENCES dim_date (month_date),
    food_index     REAL,        -- consumer prices, food, index 2015 = 100
    general_index  REAL,        -- consumer prices, all items, index 2015 = 100
    food_flag      VARCHAR(2),  -- FAOSTAT flag: A = official, X = FAO estimate
    general_flag   VARCHAR(2),
    PRIMARY KEY (area_name, month_date)
);

CREATE TABLE fact_macro_annual (
    area_name        VARCHAR(64) NOT NULL REFERENCES dim_area (area_name),
    year             INTEGER     NOT NULL,
    fx_lcu_per_usd   REAL,      -- official exchange rate, local currency per USD
    inflation_pct    REAL,      -- annual CPI inflation, all items (%)
    PRIMARY KEY (area_name, year)
);
