from datetime import date
import gzip
import json
from pathlib import Path
import struct

import h3
from hypothesis import given, strategies as st
import pytest

from geo import spatial as s
from geo.benchmark import benchmark
from geo.pipeline import expand, compact

ROW = dict(zip(s.FIELDS, ["Tornado", "13", "202005", "35", "-95"]))
GRID = set(s.region())


@given(st.floats(-90, 90), st.floats(-180, 180))
def test_wkb_and_cell(lat, lon):
    cell, geometry = s.locate(lat, lon)
    assert h3.is_valid_cell(cell) and h3.get_resolution(cell) == 3
    assert struct.unpack("<BIdd", geometry) == (1, 1, lon, lat)


@pytest.mark.parametrize("field,bad", [(k, v) for k in s.FIELDS[1:]
                                     for v in [None, "", "nan", "?", "inf", "-inf", "1e90"]] +
                         [("EVENT_ID", "0"), ("EVENT_ID", "-1"), ("EVENT_ID", str(2**63)),
                          ("BEGIN_YEARMONTH", "202000"), ("BEGIN_YEARMONTH", "202013"),
                          ("BEGIN_YEARMONTH", "201905"), ("BEGIN_LAT", "91"), ("BEGIN_LAT", "-91"),
                          ("BEGIN_LON", "181"), ("BEGIN_LON", "-181")])
def test_bad_row(field, bad):
    items, counts = s.consume([{**ROW, field: bad}], 2020, GRID)
    assert not items and counts == dict(input=1, invalid=1)


def test_categories():
    rows, counts = s.consume([ROW, ROW, dict(ROW, EVENT_TYPE="Rain"),
                              dict(ROW, EVENT_ID="4", BEGIN_LAT="0")], 2020, GRID)
    assert counts == dict(input=4, accepted=1, duplicate=1, outside=1, other=1)
    assert len(rows) == 1
    with pytest.raises(ValueError, match="conflicting"):
        s.consume([ROW, dict(ROW, BEGIN_LAT="36")], 2020, GRID)


def files(root):
    for year in range(2015, 2025):
        path = root/f"x_d{year}_a.csv.gz"
        with gzip.open(path, "wt") as f:
            print(*s.FIELDS, sep=",", file=f)
            print("Tornado", 3, year*100+5, 35, -95, sep=",", file=f)
        yield path


def test_decade(tmp_path):
    paths = list(files(tmp_path))
    labels, totals = s.ingest(paths, tmp_path)
    assert len(labels) == len(totals) == 10
    assert expand(compact(labels)) == labels
    for invalid in [paths[:1], paths[:1]*2]:
        with pytest.raises(ValueError):
            s.ingest(invalid, tmp_path)
    for header in ["bad", ",".join(s.FIELDS)]:
        with gzip.open(paths[0], "wt") as f:
            print(header, file=f)
        with pytest.raises(ValueError):
            s.ingest(paths, tmp_path)


def test_cache(tmp_path, monkeypatch):
    from io import BytesIO
    path = next(files(tmp_path))
    data = path.read_bytes()
    monkeypatch.setattr(s, "SOURCES", {path.name: s.digest(path)})
    assert list(s.acquire(tmp_path)) == [path]
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="checksum"):
        list(s.acquire(tmp_path))
    path.unlink()
    for payload in [b"bad", data]:
        monkeypatch.setattr(s, "urlopen", lambda *a, **k: BytesIO(payload))
        if payload != data:
            with pytest.raises(ValueError, match="changed"):
                list(s.acquire(tmp_path, True))
        else:
            assert list(s.acquire(tmp_path, True)) == [path]


@pytest.mark.parametrize("index,limit", [(0, 120), (1, 334), (2, 0)])
@pytest.mark.parametrize("value", [-1, None, 1.0, False, "1", "boundary"])
def test_corrupt_snapshot(index, limit, value):
    row = [0, 0, 1]
    row[index] = limit if value == "boundary" else value
    with pytest.raises(ValueError):
        expand([row])


def test_duplicates():
    with pytest.raises(ValueError):
        expand([[0, 1, 1]]*2)


@pytest.mark.parametrize("stations,rounds", [(1, 1), (12, 3), (1500, 12), (100, 100)])
def test_benchmark(tmp_path, stations, rounds):
    result = benchmark(tmp_path, stations, rounds)
    assert result["observations"] == stations*rounds
    assert result["signal_sum"] == sum(s%1000+t for s in range(stations) for t in range(rounds))


@pytest.mark.parametrize("stations,rounds", [(0, 1), (1, 0), (1, 101), (100001, 1)])
def test_limit(tmp_path, stations, rounds):
    with pytest.raises(ValueError):
        benchmark(tmp_path, stations, rounds)


def test_snapshot(tmp_path, monkeypatch):
    from geo import pipeline
    paths = list(files(tmp_path))
    monkeypatch.setattr(pipeline, "acquire", lambda *a: paths)
    manifest, rows = pipeline.snapshot(tmp_path)
    assert len(rows) == 10 and manifest["annual"]["2020"]["accepted"] == 1


@pytest.mark.parametrize("stage", ["station", "fact"])
def test_corrupt_readback(tmp_path, monkeypatch, stage):
    from geo import benchmark as bench
    load = bench.pq.read_table

    def corrupt(path):
        result = load(path)
        if path.name.startswith(stage if stage == "station" else "hour"):
            return result.slice(1)
        return result

    monkeypatch.setattr(bench.pq, "read_table", corrupt)
    with pytest.raises(ValueError, match="mismatch"):
        bench.benchmark(tmp_path, 20, 2)


def test_wrong_geometry(tmp_path, monkeypatch):
    from geo import spatial
    read = spatial.pq.read_table
    monkeypatch.setattr(spatial.pq, "read_table", lambda path: read(path).slice(1))
    with pytest.raises(ValueError, match="readback"):
        s.ingest(files(tmp_path), tmp_path)
