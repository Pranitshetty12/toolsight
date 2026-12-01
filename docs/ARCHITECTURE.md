# Architecture

```mermaid
flowchart LR
  Z[17 zips, checksummed] --> P[process: parquet signals, half-size photos, quarantine]
  L[labels.csv] --> PA[pair by time, audit]
  P --> S[sensors: air removed, features, dead channels]
  P --> V[vision: corner, edge, quality, isolate, encode]
  S --> F[packed features, 0.5 MB a tool]
  V --> F
  PA --> F
  F --> LAB[Lab: every model memoised by the exact set of tools it may see]
  LAB --> B[bands: ranges and probabilities from out-of-fold tools]
  B --> T[state table: every cut x last photo]
  T --> POL[look policy, replay, evaluation]
  T --> ST[stories as JSON]
  ST --> WEB[web app, re-prices in the browser]
  ST --> API[FastAPI + PostgreSQL]
```

| part | where | note |
|---|---|---|
| download | `engine/src/secondlook/ingest/download.py` | resumable, checksummed, stops before filling the disk |
| processing | `ingest/process.py` | zip members are read in memory and stored by content hash |
| pairing | `ingest/pairing.py` | latest recording before the photo, reason stored |
| sensors | `sensors/` | rate from physics, cutting region, features against the tool's own early cuts |
| vision | `vision/` | corner and edge line, straightened edge, pixels only, frozen ResNet-18 |
| splits, truth, guard | `splits.py`, `truth.py`, `leakage.py` | one place each |
| models | `models.py`, `gated.py` | nested so each fold is blind to its tool |
| calibration | `calibrate.py` | one object: the spread of truth minus estimate on out-of-fold tools |
| policy | `policy.py` | preposterior price of a photo, replay with photos hidden |
| evaluation | `gate.py`, `evaluate.py`, `stats.py` | shards are plain JSON, merged into tables |
| export | `story.py`, `export.py`, `heat.py` | what the interface reads |
| service | `api.py`, `explain.py`, `uploads.py`, `registry.py`, `monitor.py` | |
| database | `db/`, `engine/migrations/` | schema, indexes, least-privilege role |
| web | `web/src` | `policy.ts` repeats the decision rule; unit tests require identical logs |

## Why the nesting is memoised by tool set

`base(S)`, `oof(S)`, `fusion(S)` and `bands(S)` are keyed by the frozen set of tools they were allowed to
learn from. A fold for tool *a* asks for `S = dev - a`; its calibration asks for `S - b`. Asking a model about
a tool in its own key raises `LeakError`. So a leak needs a wrong key, and a wrong key is an error.

## State table

A tool with *n* cuts has about *n²/2* states: which cut it is, and which photo was the last one taken. All are
computed once. A replay only walks the table, so a hidden photo cannot reach a decision: there is no row to
read it from. The same table goes to the browser, rounded first, so both sides decide on the same numbers.

## Query plans

Story lookup, one tool with 20 301 predictions, PostgreSQL 17 (`tests/test_db.py::test_story_index_is_used`):

| | plan | time |
|---|---|---|
| before migration 0002 | `Seq Scan on prediction`, 20 300 rows removed by filter, cost 725 | 3.19 ms |
| after | `Index Scan using ix_prediction_story`, cost 8.3 | 0.08 ms |

## Commands

`secondlook ingest | reencode | pack | audit | gate | evaluate | shift | nonastreda | export | train | predict |
explain | replay | monitor | rollback | seed | serve`. JSON on stdout. Exit code 0 fine, 1 a check failed,
2 bad input.

Regenerate every table from the packed features with one command per table, as CI does:

```
gh workflow run evaluate.yml -f command=gate       # or evaluate, shift
```

or locally, `secondlook gate && secondlook evaluate && secondlook shift` (on Actions the three take about seven minutes in shards;
a full local run was not timed). `secondlook track` logs the results to a local MLflow store.
