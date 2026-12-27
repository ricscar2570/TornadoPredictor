"""Generate repeated observations over a fixed station dimension, never forecast."""
import argparse
import json
from pathlib import Path
import resource
import tempfile
from time import perf_counter

import h3.api.numpy_int as h3i
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .spatial import locate, META


def benchmark(root, stations=100000, rounds=100):
    if not (1 <= stations <= 100000 and 1 <= rounds <= 100):
        raise ValueError("invalid load")
    coords = [(28+(i//400)*0.07, -103+(i%400)*0.05) for i in range(stations)]
    start = perf_counter()
    keys, points = zip(*(locate(lat, lon) for lat, lon in coords))
    # Compute H3 once per station and store geometry separately.
    dimension = pa.table({"station": np.arange(stations), "cell": keys,
                          "geometry": points}).replace_schema_metadata(
                              {b"geo": json.dumps(META).encode()})
    pq.write_table(dimension, root/"stations.parquet", compression="zstd")
    dim = pq.read_table(root/"stations.parquet")
    if not dimension.equals(dim, check_metadata=True):
        raise ValueError("station mismatch")
    codes = np.array([int(k, 16) for k in dim["cell"].to_pylist()], dtype=np.uint64)
    expected_codes = np.array([h3i.latlng_to_cell(a, b, 3) for a, b in coords], dtype=np.uint64)
    cells, inverse = np.unique(codes, return_inverse=True)
    station = np.arange(stations, dtype=np.int64)
    count = np.zeros(len(cells), dtype=np.int64)
    sums = np.zeros_like(count)
    built = perf_counter()
    for hour in range(rounds):
        value = (station%1000 + hour).astype(np.int32)
        table = pa.table({"id": station+hour*stations, "cell": codes, "signal": value})
        path = root/f"hour-{hour}.parquet"
        pq.write_table(table, path, compression="zstd")
        batch = pq.read_table(path)
        if not (np.array_equal(batch["id"].to_numpy(), station+hour*stations)
                and np.array_equal(batch["cell"].to_numpy(), expected_codes)
                and np.array_equal(batch["signal"].to_numpy(), value)):
            raise ValueError("fact mismatch")
        idx = np.searchsorted(cells, batch["cell"].to_numpy())
        count += np.bincount(idx, minlength=len(cells))
        sums += np.bincount(idx, weights=batch["signal"].to_numpy(), minlength=len(cells)).astype(np.int64)
    expected = (station%1000)*rounds + rounds*(rounds-1)//2
    if not (np.array_equal(count, np.bincount(inverse)*rounds) and
            np.array_equal(sums, np.bincount(inverse, weights=expected))):
        raise ValueError("aggregate mismatch")
    seconds = perf_counter()-start
    return dict(stations=stations, observations=int(count.sum()), cells=len(cells),
                signal_sum=int(sums.sum()), dimension_seconds=round(built-start, 4),
                total_seconds=round(seconds, 4), rows_per_second=round(stations*rounds/seconds),
                bytes=sum(f.stat().st_size for f in root.glob("*.parquet")),
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=100)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as root:
        print(json.dumps(benchmark(Path(root), rounds=args.rounds), sort_keys=True))
