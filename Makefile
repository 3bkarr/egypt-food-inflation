# The whole pipeline. `make all` from a clean clone: download, load, analyse, draw.
PYTHON ?= python3

.PHONY: all data db analyse charts test clean

all: data db analyse charts

data:
	$(PYTHON) src/fetch_data.py

db: data
	$(PYTHON) src/load_db.py

analyse: db
	$(PYTHON) src/analyse.py

charts: analyse
	$(PYTHON) src/charts.py

test:
	$(PYTHON) -m unittest discover -s tests -v

clean:
	rm -f data/egypt_food.db
	rm -f outputs/*.csv outputs/findings.json outputs/key_findings.md
	rm -f charts/*.png
	rm -rf src/__pycache__ tests/__pycache__
