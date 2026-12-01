# Evaluation log

| when | what | command | note |
|---|---|---|---|
| 2026-12-01 | Gate on development tools (before the background fix) | `gh workflow run evaluate.yml -f command=gate` | controls passed |
| 2026-12-01 | Gate, tables and shift on development tools, background removed | `evaluate.yml` with `gate`, `evaluate`, `shift` | `results/gate.json`, `development.json`, `shift.json` |
| 2026-12-01 | Nonastreda, ten tools left out in turn, five seeds | `secondlook nonastreda` | `results/nonastreda.json` |
| 2026-12-01 | **Final tools opened, once** | `gh workflow run evaluate.yml -f command=evaluate -f args=--final` | code frozen by hash in `results/final.json` |
