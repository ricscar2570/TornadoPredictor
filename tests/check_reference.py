"""Independent aggregation using Pandas and the integer H3 API."""
from collections import Counter
import json
from pathlib import Path
import h3.api.basic_int as h3
import pandas as pd
from geo.spatial import SOURCES, region
from geo.pipeline import expand

cells = set(map(lambda x: int(x, 16), region()))
expected = expand(json.loads(Path("evidence/counts.json").read_text()))
result = Counter()
for name in SOURCES:
    frame = pd.read_csv(Path(".local/raw")/name, encoding="latin1",
                        usecols=["EVENT_TYPE", "BEGIN_YEARMONTH", "BEGIN_LAT", "BEGIN_LON", "EVENT_ID"])
    points = frame[frame.EVENT_TYPE == "Tornado"].dropna()
    assert points.EVENT_ID.is_unique
    for row in points.itertuples():
        cell = h3.latlng_to_cell(row.BEGIN_LAT, row.BEGIN_LON, 3)
        if cell in cells:
            year, month = divmod(row.BEGIN_YEARMONTH, 100)
            result[year, month, format(cell, "x")] += 1
assert result == expected
print("REFERENCE PASS", len(result), sum(result.values()))
