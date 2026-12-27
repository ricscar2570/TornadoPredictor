"""Full NOAA ingestion or offline replay of the aggregate label snapshot."""
import json
from pathlib import Path
import tempfile

import h3
import numpy as np
import pyarrow
import sklearn

from .model import fit
from .registry import fingerprint, publish
from .spatial import acquire, ingest, region, SOURCES


def compact(labels):
    cells = {key: i for i, key in enumerate(region())}
    return [[(y-2015)*12+m-1, cells[cell], n] for (y, m, cell), n in sorted(labels.items())]


def expand(records):
    cells, result = region(), {}
    for tick, index, n in records:
        if (any(type(i) is not int for i in [tick, index, n]) or
                not (0 <= tick < 120 and 0 <= index < len(cells) and n > 0)):
            raise ValueError("invalid aggregate")
        key = (2015+tick//12, 1+tick%12, cells[index])
        if key in result:
            raise ValueError("duplicate aggregate")
        result[key] = n
    return result


def snapshot(raw, download=False):
    with tempfile.TemporaryDirectory() as work:
        labels, counts = ingest(acquire(raw, download), Path(work))
    rows = compact(labels)
    return dict(sources=fingerprint(SOURCES), region=fingerprint(region()),
                labels=fingerprint(rows), annual={str(k): dict(v) for k, v in counts.items()}), rows


def train(root, manifest, rows):
    if (fingerprint(SOURCES) != manifest["sources"] or fingerprint(region()) != manifest["region"]
            or fingerprint(rows) != manifest["labels"]):
        raise ValueError("lineage mismatch")
    labels = expand(rows)
    for year in range(2015, 2025):
        counts = manifest["annual"][str(year)]
        if (sum(n for (y, _, _), n in labels.items() if y == year) != counts["accepted"]
                or sum(counts.values()) != 2*counts["input"]):
            raise ValueError("annual totals mismatch")
    model, report = fit(labels)
    package = dict(model=model, scores=report, provenance=manifest, contract="report-start-v1",
                   versions=dict(h3=h3.__version__, numpy=np.__version__, arrow=pyarrow.__version__,
                                 sklearn=sklearn.__version__))
    version = publish(root, package)
    return version, report
