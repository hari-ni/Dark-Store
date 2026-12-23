# Dark store site selector

PRD-driven tool for evaluating dark-store sites. Assumptions live in `config/assumptions.json` and are illustrative placeholders.

## Setup

```text
pip install -r requirements.txt
python prepare_osm.py
python -m pytest
python -m uvicorn darkstore.app:app --reload
```

Open http://127.0.0.1:8000

Map data © OpenStreetMap contributors.

## Notes

- Break-even is calculated per site from basket mix, margin, lease rent, and maintenance.
- Bengaluru study extent, OSM road classes, cell coverage, gap vs rescue, and placeholder stores/plots/demand are labeled assumptions in the config and prepared data files.
