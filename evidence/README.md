# Measurements and reproducibility

## Real archive

[Source digests](../geo/sources.json) → [yearly totals](manifest.json) → [sparse cell-month counts](counts.json) → [evaluation](scores.json) → [release digest](version.txt).

The full job replays ten NOAA annual files, checks all 4,524 occupied cell-months and independently reconstructs the same 12,430 starts using Pandas. The second reader shares the H3 library and grid definition. It tests parsing, filtering and aggregation rather than independently establishing geodetic correctness.

## Synthetic load

[Raw run records](benchmark.jsonl) on shared Linux x86-64, Python 3.12.16, PyArrow 20.0.0, H3 4.2.2. Fresh processes and temporary directories. The synthetic integer signal has no meteorological meaning.

| Observations | Stations | Cells | Elapsed seconds | Observations/s |
| ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | 100,000 | 305 | 1.1910 | 839,649 |
| 10,000,000 | 100,000 | 305 | 3.2458 | 3,080,894 |
| 10,000,000 | 100,000 | 305 | 3.1620 | 3,162,519 |
| 10,000,000 | 100,000 | 305 | 3.5624 | 2,807,078 |

Median at 10 million rows was 3.2458 seconds. Each full run wrote 33,252,593 bytes and recovered a signal sum of 5,490,000,000. Run after installing the dependencies in the root guide.

```bash
for rounds in 10 100 100 100; do python -m geo.benchmark --rounds "$rounds"; done
```

The clock starts after synthetic coordinates are generated. It includes a GeoParquet station dimension, H3 assignment and a second integer-API lookup for verification, fact generation, Zstandard Parquet writing, readback, equality checks and per-cell aggregation. Each station index is reused across hours. The benchmark does not perform 10 million independent geocoding calls. It excludes process startup, directory cleanup, NOAA download, model fitting and cloud I/O. Results depend on filesystem cache, hardware and the simple compressible input. No throughput guarantee is implied.
