"""Calendar and location only. No issuance-time weather or outcome-derived features."""
import h3
import numpy as np
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from .spatial import region

FEATURES = ["lat", "lon", "lat2", "lon2", "lat_lon", "sin", "cos", "sin2", "cos2",
            "lat_sin", "lat_cos", "lon_sin", "lon_cos"]


def panel(labels):
    cells = region()
    lat, lon = np.array([h3.cell_to_latlng(c) for c in cells]).T
    year = np.repeat(np.arange(2015, 2025), len(cells)*12)
    month = np.tile(np.repeat(np.arange(1, 13), len(cells)), 10)
    ids = np.tile(cells, 120)
    target = np.array([int(labels.get(key, 0) > 0) for key in zip(year, month, ids)])
    held = np.tile((lon >= -98) & (lon < -94), 120)
    north, east = np.tile((lat-37)/10, 120), np.tile((lon+91)/12, 120)
    phase = (month-1)*np.pi/6
    s, c = np.sin(phase), np.cos(phase)
    x = np.column_stack([north, east, north**2, east**2, north*east, s, c,
                         np.sin(2*phase), np.cos(2*phase), north*s, north*c, east*s, east*c])
    masks = {"train": (year <= 2020) & ~held,
             "validation": (year >= 2021) & (year <= 2022) & ~held,
             "temporal": (year >= 2023) & ~held,
             "spatial_future": (year >= 2023) & held}
    return x, target, year, month, ids, masks


def metrics(y, probability):
    if (len(np.unique(y)) != 2 or not np.isfinite(probability).all()
            or np.any((probability < 0) | (probability > 1))):
        raise ValueError("unscorable holdout")
    return {"average_precision": round(float(average_precision_score(y, probability)), 7),
            "brier": round(float(brier_score_loss(y, probability)), 7),
            "roc_auc": round(float(roc_auc_score(y, probability)), 7)}


def psi(reference, sample):
    edges = np.linspace(0, 1, 11)
    def density(a):
        if not len(a) or not np.all((a >= 0) & (a <= 1)):
            raise ValueError("invalid score population")
        counts = np.histogram(a, bins=edges)[0]+0.5
        return counts/counts.sum()
    p, q = density(reference), density(sample)
    return round(float(np.sum((p-q)*np.log(p/q))), 7)


def passes(report):
    return all(r["candidate"]["average_precision"] > r["monthly"]["average_precision"]
               and r["candidate"]["brier"] < r["monthly"]["brier"]
               and r["score_psi"] < 0.2
               for r in (report[k] for k in ("validation", "temporal", "spatial_future")))


def predict(model, x):
    if model["features"] != FEATURES or len(model["weights"]) != len(FEATURES):
        raise ValueError("model schema mismatch")
    scores = expit(x @ model["weights"] + model["intercept"])
    if not np.all(np.isfinite(scores)):
        raise ValueError("nonfinite model")
    return scores


def fit(labels):
    x, y, year, month, ids, masks = panel(labels)
    train, val = masks["train"], masks["validation"]
    means = [float(y[train & (month == m)].mean()) for m in range(1, 13)]
    baseline = np.array(means)[month-1]
    contenders = []
    for strength in [0.01, 0.1, 1.0]:
        estimator = LogisticRegression(C=strength, max_iter=500, tol=1e-8).fit(x[train], y[train])
        prob = estimator.predict_proba(x[val])[:, 1]
        contenders.append((brier_score_loss(y[val], prob), strength, estimator))
    _, best, classifier = min(contenders, key=lambda a: a[:2])
    model = {"features": FEATURES, "weights": classifier.coef_[0].round(8).tolist(),
             "intercept": round(float(classifier.intercept_[0]), 8), "C": best, "monthly": means}
    p = predict(model, x)
    np.testing.assert_allclose(p, classifier.predict_proba(x)[:, 1], atol=2e-8, rtol=0)
    report = {}
    for name, mask in masks.items():
        report[name] = dict(rows=int(mask.sum()), positives=int(y[mask].sum()),
                            cells=len(set(ids[mask])), monthly=metrics(y[mask], baseline[mask]),
                            candidate=metrics(y[mask], p[mask]), score_psi=psi(p[train], p[mask]))
    return model, report
