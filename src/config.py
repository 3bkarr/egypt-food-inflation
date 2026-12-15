"""Central settings for the Egypt food-inflation project.

Every path and every source URL lives here so the rest of the code never
hard-codes a location. If a source changes its URL, this is the only file
you have to edit.
"""
from pathlib import Path

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parent.parent
DATA_RAW = ROOT / "data" / "raw"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "egypt_food.db"
SQL_DIR = ROOT / "sql"
OUTPUTS = ROOT / "outputs"
CHARTS = ROOT / "charts"

# ---------------------------------------------------------------- sources
# 1. FAOSTAT "Consumer Price Indices" - free bulk download, no login, no key.
#    One zip file that contains one big normalised CSV (all countries, all items).
FAOSTAT_URL = (
    "https://bulks-faostat.fao.org/production/"
    "ConsumerPriceIndices_E_All_Data_(Normalized).zip"
)
FAOSTAT_ZIP = DATA_RAW / "faostat_cpi.zip"
FAOSTAT_CSV_NAME = "ConsumerPriceIndices_E_All_Data_(Normalized).csv"
FAOSTAT_CSV = DATA_RAW / FAOSTAT_CSV_NAME

# 2. World Bank World Development Indicators - free JSON API, no key.
#    PA.NUS.FCRF   = official exchange rate, local currency per US dollar (annual average)
#    FP.CPI.TOTL.ZG = inflation, consumer prices (annual %)
WORLD_BANK_INDICATORS = {
    "fx_lcu_per_usd": "PA.NUS.FCRF",
    "inflation_pct": "FP.CPI.TOTL.ZG",
}
WORLD_BANK_URL = (
    "https://api.worldbank.org/v2/country/{iso3}/indicator/{indicator}"
    "?format=json&per_page=20000&date=2000:2026"
)
WORLD_BANK_JSON = DATA_RAW / "worldbank_{indicator}.json"

# ---------------------------------------------------------------- scope
# Egypt is the subject of the analysis. The other countries are context:
#   peers  -> same region / similar income, useful comparison
#   benchmark -> Croatia, the country the job application targets
AREAS = {
    "Egypt":         {"iso3": "EGY", "role": "focus"},
    "Morocco":       {"iso3": "MAR", "role": "peer"},
    "Tunisia":       {"iso3": "TUN", "role": "peer"},
    "Jordan":        {"iso3": "JOR", "role": "peer"},
    "Türkiye":       {"iso3": "TUR", "role": "peer"},   # FAOSTAT spelling, with the umlaut
    "Romania":       {"iso3": "ROU", "role": "peer"},
    "Germany":       {"iso3": "DEU", "role": "peer"},
    "Croatia":       {"iso3": "HRV", "role": "benchmark"},
}
FOCUS = "Egypt"
BENCHMARK = "Croatia"

# FAOSTAT item names we care about
ITEM_FOOD = "Consumer Prices, Food Indices (2015 = 100)"
ITEM_GENERAL = "Consumer Prices, General Indices (2015 = 100)"

# Analysis windows used in the SQL and in the findings
PEAK_WINDOW = (2022, 2026)      # the high-inflation years
BASE_WINDOW = (2015, 2019)      # five calm years before the shocks
