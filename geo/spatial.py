"""NOAA detail rows -> reconciled report starts in GeoParquet."""
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct
from urllib.request import urlopen

import h3
import pyarrow as pa
import pyarrow.parquet as pq

INDEX = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
SOURCES = json.loads(Path(__file__).with_name("sources.json").read_text())
FIELDS = ("EVENT_TYPE", "EVENT_ID", "BEGIN_YEARMONTH", "BEGIN_LAT", "BEGIN_LON")
META = {"version": "1.1.0", "primary_column": "geometry",
        "columns": {"geometry": {"encoding": "WKB", "geometry_types": ["Point"]}}}
SCHEMA = pa.schema([("year", pa.int16()), ("month", pa.int8()), ("event", pa.int64()),
                    ("cell", pa.string()), ("geometry", pa.binary())],
                   metadata={b"geo": json.dumps(META).encode()})


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def acquire(root, download=False):
    root.mkdir(exist_ok=True, parents=True)
    for name, checksum in SOURCES.items():
        path = root/name
        if not path.exists() and download:
            with urlopen(INDEX+name, timeout=90) as response:
                data = response.read(32_000_001)
            if hashlib.sha256(data).hexdigest() != checksum:
                raise ValueError(f"source changed: {name}")
            path.write_bytes(data)
        if digest(path) != checksum:
            raise ValueError(f"checksum mismatch: {name}")
        yield path


def region():
    box = h3.LatLngPoly([(28, -103), (28, -80), (47, -80), (47, -103)])
    return sorted(h3.polygon_to_cells(box, 3))


def locate(lat, lon):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("invalid point")
    return h3.latlng_to_cell(lat, lon, 3), struct.pack("<BIdd", 1, 1, lon, lat)


def consume(rows, year, domain):
    counts, records = Counter(), {}
    for row in rows:
        counts["input"] += 1
        if row["EVENT_TYPE"] != "Tornado":
            counts["other"] += 1
            continue
        try:
            event = int(row["EVENT_ID"])
            y, month = divmod(int(row["BEGIN_YEARMONTH"]), 100)
            if not (0 < event < 2**63 and y == year and 1 <= month <= 12):
                raise ValueError
            cell, point = locate(float(row["BEGIN_LAT"]), float(row["BEGIN_LON"]))
        except (ValueError, TypeError):
            counts["invalid"] += 1
            continue
        record = dict(year=year, month=month, event=event, cell=cell, geometry=point)
        if event in records:
            if records[event] != record:
                raise ValueError("conflicting event key")
            counts["duplicate"] += 1
            continue
        records[event] = record
        counts["accepted" if cell in domain else "outside"] += 1
    selected = [r for r in records.values() if r["cell"] in domain]
    if counts["input"]*2 != sum(counts.values()) or counts["accepted"] != len(selected):
        raise ValueError("accounting mismatch")
    return selected, counts


def ingest(paths, output):
    cells, totals, labels = set(region()), {}, Counter()
    output.mkdir(parents=True, exist_ok=True)
    for path in paths:
        year = int(path.name.split("_d")[-1][:4])
        if year in totals:
            raise ValueError("duplicate annual file")
        with gzip.open(path, "rt", encoding="cp1252", errors="replace", newline="") as stream:
            reader = csv.DictReader(stream)
            if any(reader.fieldnames.count(f) != 1 for f in FIELDS):
                raise ValueError("schema drift")
            rows, counts = consume(reader, year, cells)
        if not rows:
            raise ValueError("empty annual partition")
        table = pa.Table.from_pylist(rows, schema=SCHEMA)
        target = output/f"reports-{year}.parquet"
        pq.write_table(table, target, compression="zstd")
        restored = pq.read_table(target)
        if not table.equals(restored, check_metadata=True):
            raise ValueError("GeoParquet readback")
        totals[year] = counts
        labels.update((r["year"], r["month"], r["cell"]) for r in restored.to_pylist())
    if sorted(totals) != list(range(2015, 2025)):
        raise ValueError("incomplete decade")
    return labels, totals
