# Progress

Read this first when resuming. Requirements: [REQUIREMENTS.md](REQUIREMENTS.md).

| milestone | state |
|---|---|
| M1 repo, CI, download, pairing audit, contracts, database | done |
| M2 pipelines, frozen splits, leakage guard, baselines | done |
| M3 gate on development tools | passed (`results/gate.json`) |
| M4 high wear, calibration, forecasting, disagreement | done |
| M5 look policy, replay, API, monitoring, rollback | done |
| M6 design system, findings, tool story, landing | done |
| M7 screens, security, accessibility, performance | done |
| M8 final tools and Nonastreda | done; the final tools were opened once and must not be tuned on |
| M9 polish, docs, demo, v1.0 | done |

## How to work here

- `engine/`: `python -m uv sync`, then `.venv/Scripts/secondlook ...`. `web/`: `npm ci`, `npm run dev`.
- This PC has very little free memory. Run gate and evaluation on GitHub Actions:
  `gh workflow run evaluate.yml -f command=gate` (or `evaluate`, `shift`), then download the `results` artifact.
- After changing any result file: `secondlook report` and `secondlook export index`, or a test fails.
- Raw zips are in `data/zips` (verified), processed sets in `data/processed/matwi` (neither is in git).

## Exact next step

None required. Asking the owner first: public release, deployment, deleting the 19 GB of downloaded zips.
