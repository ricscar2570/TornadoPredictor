# TornadoPredictor · Geospatial Data Engineering & MLOps

**Can a model trained on earlier years rank historical tornado report frequency in places excluded from training?** This offline research project uses ten NOAA Storm Events annual files to test that question. It does not predict the path or timing of a storm and must never be used for warnings.

[CI runs](https://github.com/ricscar2570/TornadoPredictor/actions/workflows/verify.yml) · [Data contract](docs/data.md) · [Model card](docs/model.md) · [Benchmark](evidence/README.md)

| Measured outcome | Result |
| --- | ---: |
| Historical detail records reconciled, 2015–2024 | 639,467 |
| In-scope tornado report starts | 12,430 |
| H3 cells × months | 334 × 120 |
| Average precision in 56 unseen cells, 2023–2024 | 0.3762 vs 0.3259 monthly baseline |
| Synthetic Parquet benchmark, median of three 10M runs | 3.08M observations/s |

## Reproduce the research release

Use Linux with Python 3.12. All paths below are relative to the project root. No API key, account or cloud infrastructure is needed.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r tests/requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m geo replay
python -m pytest -q
python -m geo.benchmark
```

Open `.local/map.html` in a browser to explore recorded counts by month. The atlas is self-contained and uses no online tiles. A verified HTML file and preview are also available in the **historical-atlas** artifact of successful CI runs.

Replay works from the compact aggregate snapshot. To reconstruct it from scratch, run the following with network access for the initial NOAA download (about 104 MiB).

```bash
python -m geo verify
python -m tests.check_reference
```

The first command verifies each source digest, checks annual totals and every aggregate, then trains the model. The second uses a separate Pandas reader and integer H3 API to recompute the full result.

## Architecture

```mermaid
flowchart TD
    A["NOAA annual archives"] --> B["Checksum and schema checks"]
    B --> C["Tornado start points · GeoParquet"]
    B --> D["Rejected and excluded row counts"]
    C --> E["H3 cell-month panel"]
    D --> F["Annual reconciliation"]
    E --> F
    F --> G["Offline atlas"]
    F --> H["Earlier years · model selection"]
    H --> I["Future and unseen-region evaluation"]
    I --> J["Quality and drift gates"]
    J --> K["Local versioned registry"]
    J --> L["Rejected candidate · previous pointer preserved"]
```

The [model card](docs/model.md) defines split membership, metrics, monitoring and rollback. The [operating notes](docs/data.md) document source replacement, counting rules and recovery. CI publishes test artifacts only. No AWS integration, deployment, notification or schedule is enabled.

## Original prototype

The [original exercise](https://github.com/ricscar2570/TornadoPredictor/tree/d69cbe5cad906a0f337bb8c0789242006955f255) remains in the root Python files and src directory. Its weather collector, XGBoost sample, notifications and Streamlit dashboard use separate example inputs. They do not form the research pipeline. The historical collector uses HTTP and the example notification functions contact external providers. Do not enter credentials or run them for this demo. Tests stub network, email and UI integrations, and compare the original files with their Git blob IDs.
