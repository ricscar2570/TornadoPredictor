import copy
import json
from pathlib import Path
import numpy as np
import pytest
from geo.model import fit, panel, passes, psi, metrics, predict
from geo.pipeline import train, expand
from geo.registry import read, rollback, publish, activate
from geo.map import render

ROOT = Path("evidence")
ROWS, MANIFEST, SCORES = [json.loads((ROOT/(key+".json")).read_text())
                          for key in ["counts", "manifest", "scores"]]
LABELS = expand(ROWS)


def test_partitions_and_no_test_leakage():
    x, y, year, month, cells, masks = panel(LABELS)
    assert len(y) == 40080 and y.sum() == 4524 and sum(LABELS.values()) == 12430
    assert max(sum(v.astype(int) for v in masks.values())) == 1
    assert year[masks["train"]].max() < year[masks["validation"]].min()
    assert year[masks["validation"]].max() < year[masks["temporal"]].min()
    assert not set(cells[masks["spatial_future"]]) & set(cells[masks["train"] | masks["validation"]])
    # Permute every test label, refit and prove the same estimator is selected.
    altered = {key: n for key, n in LABELS.items() if key[0] < 2023}
    for i in np.flatnonzero(year >= 2023):
        if y[i] == 0:
            altered[year[i], month[i], cells[i]] = 1
    a, scores = fit(LABELS)
    b, _ = fit(altered)
    assert a == b and passes(scores)
    for group in SCORES:
        for metric in ("monthly", "candidate"):
            assert scores[group][metric] == pytest.approx(SCORES[group][metric], abs=1e-5)


@pytest.mark.parametrize("key", ["validation", "temporal", "spatial_future"])
@pytest.mark.parametrize("metric", ["brier", "average_precision", "drift"])
def test_promotion_gates(key, metric):
    r = copy.deepcopy(SCORES)
    if metric == "drift":
        r[key]["score_psi"] = 0.2
    else:
        r[key]["candidate"][metric] = r[key]["monthly"][metric]
    assert not passes(r)


def test_registry(tmp_path):
    v, _ = train(tmp_path, MANIFEST, ROWS)
    assert train(tmp_path, MANIFEST, ROWS)[0] == v
    with pytest.raises(ValueError):
        rollback(tmp_path)
    old = read(tmp_path, v)
    manifest = tmp_path/"active.json"
    changed = copy.deepcopy(old)
    changed["contract"] = "test"
    v2 = publish(tmp_path, changed)
    assert v != v2
    rollback(tmp_path)
    assert json.loads(manifest.read_text()) == dict(active=v, previous=v2)
    before = manifest.read_bytes()
    changed["scores"]["validation"]["score_psi"] = 1
    with pytest.raises(ValueError):
        publish(tmp_path, changed)
    (tmp_path/(v2+".json")).write_text("{}")
    with pytest.raises(ValueError):
        rollback(tmp_path)
    with pytest.raises(ValueError):
        activate(tmp_path, "../test")
    assert manifest.read_bytes() == before


def test_model_errors():
    assert psi(np.array([0]), np.array([1])) > 0.2
    for sample in [[], [np.nan], [1.01], [-1]]:
        with pytest.raises(ValueError):
            psi(np.array(sample), np.array([0]))
    with pytest.raises(ValueError):
        metrics(np.array([0]), np.array([.5]))
    model, _ = fit(LABELS)
    with pytest.raises(ValueError):
        predict(dict(model, features=[]), np.zeros((1, 13)))
    with pytest.raises(ValueError):
        predict(model, np.full((1, 13), np.nan))


def test_lineage_and_map(tmp_path):
    with pytest.raises(ValueError):
        train(tmp_path, MANIFEST, ROWS[:-1])
    bad = copy.deepcopy(MANIFEST)
    bad["annual"]["2015"]["input"] += 1
    with pytest.raises(ValueError):
        train(tmp_path, bad, ROWS)
    path = tmp_path/"map.html"
    render(path, ROWS)
    assert path.read_text().count("<polygon ") == 334


def test_failed_pointer_swap(tmp_path, monkeypatch):
    from geo import registry
    v, _ = train(tmp_path, MANIFEST, ROWS)
    modified = read(tmp_path, v)
    modified["contract"] = "fault-injection"
    replace = registry.os.replace

    def fail(source, dest):
        if dest.name == "active.json":
            raise OSError("simulated disk failure")
        replace(source, dest)

    monkeypatch.setattr(registry.os, "replace", fail)
    with pytest.raises(OSError):
        publish(tmp_path, modified)
    assert json.loads((tmp_path/"active.json").read_text())["active"] == v


@pytest.mark.parametrize("year", [2015, 2020, 2022, 2024])
def test_deleted_partition(tmp_path, year):
    incomplete = [row for row in ROWS if 2015+row[0]//12 != year]
    with pytest.raises(ValueError):
        train(tmp_path, MANIFEST, incomplete)
    assert not (tmp_path/"active.json").exists()


def test_version_corruption(tmp_path):
    with pytest.raises(ValueError):
        publish(tmp_path, {"metric": float("nan")})
    assert not (tmp_path/"active.json").exists()
