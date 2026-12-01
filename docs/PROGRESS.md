# Progress

Read this first when resuming. Requirements: [REQUIREMENTS.md](REQUIREMENTS.md).

| milestone | state |
|---|---|
| M1 repo, CI, download, pairing audit, contracts, database | done |
| M2 pipelines, frozen splits, leakage guard, baselines | done |
| M3 gate on development tools | passed (`results/gate.json`) |
| M4 high wear, calibration, forecasting, disagreement | losses compared (squared kept); tables running |
| M5 look policy, replay, API, monitoring, rollback | policy and replay done; API next |
| M6 design system, findings, tool story, landing | next |
| M7 screens, security, accessibility, performance | |
| M8 final tools, Nonastreda | |
| M9 polish, docs, demo, v1.0 | |

## How to work here

- `engine/`: `python -m uv sync`, then `.venv/Scripts/secondlook ...`. `web/`: `npm ci`, `npm run dev`.
- This PC has very little free memory. Run gate and evaluation on GitHub Actions:
  `gh workflow run evaluate.yml -f command=gate` (or `evaluate`), then download the `results` artifact.
- Raw zips are in `data/zips` (verified), processed sets in `data/processed/matwi` (not in git).
- Packed features for development tools are in git. Final tools (7, 9, 10, 14, 15) are packed only for
  the one final run.

## Exact next step

1. Download the `results` artifact of the latest `evaluate` run into `results/development.json`.
2. Export stories (`secondlook export`), then build the web app against `web/public/data`.
