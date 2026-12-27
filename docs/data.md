# Data contract and recovery

Source: [NOAA National Centers for Environmental Information, Storm Events Database](https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/). The [input lock](../geo/sources.json) lists exact filenames and SHA-256 digests. Source revisions can change the historical record. The selected snapshots cover event years 2015 through 2024. The repository distributes derived counts and metadata only.

## Accounting

Each annual gzip file must supply exactly one column of each required name. The reader projects EVENT_TYPE, EVENT_ID, BEGIN_YEARMONTH, BEGIN_LAT and BEGIN_LON. It uses the reported local calendar month without UTC conversion. Exclude other event types, then validate positive integer event IDs, year, month and finite geographic bounds. Count invalid records, collapse identical normalized year/event keys and fail the run on conflicting keys. An annual partition with no accepted records fails closed.

| Decision | Rows |
| --- | ---: |
| Other event type | 624,569 |
| Invalid tornado record | 9 |
| Valid tornado start outside selected cells | 2,459 |
| Accepted start | 12,430 |
| Total | 639,467 |

The [annual manifest](../evidence/manifest.json) records nonzero categories. All nine rejected rows belong to 2021. Multiple records may describe parts of one physical tornado. A missing report is not evidence that an event did not occur.

## Spatial units and storage

Select H3 resolution 3 cells whose centres fall within the rectangle from 28° to 47° N and 103° to 80° W. Assignment depends on the containing cell, so starts near an edge may lie outside the rectangle. Sites and cells vary in exposure and land area. The grid crosses water and jurisdictional boundaries. It is not a US coverage mask.

The H3 API receives latitude then longitude. Temporary annual GeoParquet partitions encode little-endian WKB Point with longitude then latitude (default CRS84). The reader compares values and schema metadata after the write. Geometry refers to the reported beginning only. The temporary lake is removed when verification exits.

The [sparse snapshot](../evidence/counts.json) stores triples of zero-based month since January 2015, index in the sorted H3 cell list, and count. The manifest binds both grid order and triples to checksums. Missing cell-months become zero after all ten annual totals reconcile. The full panel has 40,080 entries, including 4,524 occupied cell-months.

## Runbook

* Keep input downloads in .local/raw. If verification fails, check the exact pinned file and checksum. Remove a damaged local cache entry only after preserving it for diagnosis. A changed upstream version requires a reviewed refresh of the lock, aggregates, metrics and model card. Do not silently substitute the newest year.
* For a source outage run offline replay. It does not prove that the source is currently reachable. Failures before promotion leave the previous registry pointer intact. The optional atlas is regenerated after activation.
* For a failed model gate inspect .local/registry and the candidate scores. To restore a prior validated local model, run `python -m geo rollback` only when active.json names a previous version. The first release has no predecessor. Verify the selected digest before consumption.
* Run one writer per directory. There is no distributed lock, retention daemon, online inference endpoint or cloud billing dependency.
