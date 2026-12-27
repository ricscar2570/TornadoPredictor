# Model card · report-start-v1

## Intended use

Study geographic and seasonal variation in historical NOAA tornado records. The label is one if a cell-month contains at least one reported tornado start. This is a retrospective climatology exercise with no atmospheric inputs or real-time validation. A score is unsuitable for emergency decisions, alerts or near-term forecasting.

## Experimental design

The grid is specified before examining labels. Assign 56 cells with centre longitude in [−98°, −94°) to the spatial holdout. Exclude these cells entirely from fitting and selection. There is no buffer at the boundary, so nearby cells can remain spatially correlated. The spatial result combines geographic and temporal change.

| Split | Years | Cells | Rows | Occupied |
| --- | --- | ---: | ---: | ---: |
| Fit | 2015–2020 | 278 | 20,016 | 2,124 |
| Select | 2021–2022 | 278 | 6,672 | 701 |
| Future in known cells | 2023–2024 | 278 | 6,672 | 838 |
| Future in unseen cells | 2023–2024 | 56 | 1,344 | 188 |

The first eight years in held-out cells account for the unused 5,376 rows. The design represents later years in a revised archive. It cannot reconstruct which reports were available at a historical issue date.

A regularized logistic regression uses normalized H3 centre coordinates, their quadratic terms, annual and semiannual harmonics and four location-season interactions. No event counts, damage, injuries, rating, track length or future observations are predictors. Select C from 0.01, 0.1 and 1 by validation Brier score. There is no refit on the validation years. A test inverts every test label and checks that model choice and parameters remain unchanged.

## Comparison

The baseline is the training fraction of occupied cells for each calendar month. Higher average precision (AP) and lower Brier score are preferred. AP is a ranking metric, not the percentage of storms correctly predicted.

| Holdout | Monthly AP | Model AP | Monthly Brier | Model Brier | Model ROC AUC |
| --- | ---: | ---: | ---: | ---: | ---: |
| Known cells, later years | 0.2120 | 0.2768 | 0.1059 | 0.1012 | 0.7367 |
| Unseen cells, later years | 0.3259 | 0.3762 | 0.1109 | 0.1020 | 0.8049 |

See [full results](../evidence/scores.json). Differences are descriptive, with no significance claim. A more demanding evaluation would use multiple disjoint geographic blocks and independent later years. Data collection intensity, population, season and geography may influence the label. This benchmark does not establish operational skill.

## Release protocol

The candidate must beat the monthly baseline on both metrics in validation and both holdouts. It must also have a score population stability index below 0.2 on every comparison. PSI uses ten equal-width probability bins and a 0.5 pseudocount. It measures the score distribution against training and cannot detect changes in outcome quality by itself. The threshold is an engineering choice. Use fresh independent data before drawing conclusions about future models after repeated use of these holdouts.

Serialize coefficients and intercept at eight decimal places, then require maximum absolute probability change at most 2e-8 versus the fitted estimator across the full panel. JSON includes feature order, monthly baseline, software versions, source and label fingerprints, metrics and parameters. Three CI jobs compare the resulting [model digest](../evidence/version.txt) with the locked release. Review numeric library changes before accepting a new fingerprint.

Local packages are addressed by SHA-256. Activation verifies the file, applies gates and atomically replaces a pointer. Replays of the active version preserve rollback history. This detects accidental corruption within a trusted local directory. It does not authenticate a publisher or protect against an attacker who controls that directory.
