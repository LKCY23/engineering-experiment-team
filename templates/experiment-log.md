# Experiment log

Written only by the Coordinator. The section of an experiment is opened before its first run. The row of a run is completed when the run ends. Sections and rows are added; nothing is rewritten, and a correction is a new line.

The form of a section:

```
## E-1 · stage 1 · what the experiment tests

Plan:        version and section
Hypotheses:  the ones this experiment bears on
Opened:      2026-12-01

| Run | Configuration | Seed | Started | Ended | Outcome |
|---|---|---|---|---|---|
| r-0001 | configs/e1.toml, with its hash | 1 | 2026-12-01 10:00 | 2026-12-01 10:40 | finished |

Results:     where the stage note and its audit are, once they exist
Problems:    each problem found, its possible causes, the options, the decision, and any change
             to a hypothesis, with the numbers of the decision-log entries
```

Every run has a row, failed and repeated runs included.

## Experiments
