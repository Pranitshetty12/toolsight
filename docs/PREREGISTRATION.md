# Preregistration

Written and committed before any model was trained. What was already known at this point: the label
files (wear per photo), the pairing audit, the sensor health audit, and rank correlations of a few
OpenCV measurements with wear on ten tools, used to design the measurement. Those ten included tools
9, 10 and 15, which later became final tools, so the design of the OpenCV measurement is not blind to
them. No model of any kind had been fitted.

## Tools

Written rules, in `engine/src/secondlook/splits.py`, reading only `sets.csv`:

1. Exclude a set if its cutting settings are unknown (Set 1), its feed was changed during the run
   (Set 6), its insert coating is recorded as different (Set 6 as well), or it has more than one
   insert (Set 17: a photo shows one, the sensors hear both). Excluded sets are used only as
   unfamiliar-tool tests.
2. In each workpiece material, order the remaining sets by SHA-256 of `second-look:<number>` and lock
   away the first quarter, rounded up. This was drawn once.

| role | tools |
|---|---|
| development (nested leave-one-tool-out) | 2, 3, 4, 5, 8, 11 (CK45); 12, 13, 16 (RVS304) |
| final (opened once) | 7, 9, 10 (CK45); 14, 15 (RVS304) |
| excluded, unfamiliar-tool tests only | 1, 6, 17 |

Split digest: `33ca6d67c8b5c6b03b24b7a59c9cd38c1e15513869d87fd1a015ab470ebe2424`.

**A known weakness, kept on purpose.** The label files show that of the final tools only Set 15 clearly
stays above 200 µm. The final test can therefore say a lot about false alarms and average error, and
very little about catching worn tools. Redrawing after seeing that would have been choosing the test
by its labels, so it was not redrawn. The leave-one-tool-out results on development tools are the main
evidence about worn tools; they are cross-validated, not untouched.

Sets with dead force channels are *not* excluded. A dead channel is a real fault and becomes missing
data.

## Truth

- Wear error is measured against the expert's number for that photo, as published, in micrometers.
- **Wear limit: 200 µm (main)**; 150 and 300 µm as sensitivity. 300 µm is the usual flank wear limit
  in tool-life tests, but too few tools reach it here for it to be the main one.
- A tool has *crossed* at the first labelled photo at or above the limit whose next labelled photo is
  also at or above it, or that is the last one. From then on it counts as worn.
- **Horizon: 10 cuts (main)**; 5 and 20 as sensitivity.
- "Worn" rows in error tables are photos labelled at or above the limit.

## Models compared

Cut number only (mandatory baseline), sensors only, photo only, average of the two, late fusion
(XGBoost), gated network; each trained on the training tools of its fold only. Fusion models are
reported with and without cut number as an input. Cutting settings, tool identity, file names, times,
crop position and image index are banned inputs. Hyperparameters are chosen inside the training tools
(inner leave-one-tool-out); at most 12 Optuna trials per model family.

Seeds: 0, 1, 2, 3, 4. All runs are reported.

**Which model is kept:** the simplest whose paired-by-tool error is not clearly worse than the best
(clearly worse: the 95% interval of the paired difference, resampled by tool, excludes zero).

## Primary comparison

Mean absolute error per tool of late fusion against the better of sensors-only and photo-only, paired by
tool, with a 95% interval from resampling tools. Fusion is allowed to lose.

## Warning target

For tools that cross, at each cut up to the crossing the question is "will it cross within 10 cuts?".
Target: 85% recall at 70% precision. The alarm threshold is chosen inside training tools. The target
may be missed; the numbers are reported either way. Also reported: tools caught at least once in the
10 cuts before the crossing, tools missed, and false alarms per tool.

## Costs (assumptions, not measured)

| event | cost |
|---|---|
| stopping for a photo | 1 |
| each cut made after the tool crossed the limit | 4 |
| each remaining cut thrown away by changing early | 0.5 |

Tool change itself costs the same under every policy and is left out. Replays end when the policy
changes the tool or the recording ends. A tool that never crossed is charged for the cuts it could
still have made up to its last recording, which understates the waste. Costs are swept: photo 0.25–8, worn cut 1–16,
early cut 0.1–2.

Policies: never look, always look, every 10th cut, random looks at the same rate, sensor threshold, cut
number, the look policy, and perfect hindsight.

## Controls (must pass at the gate)

| control | must happen |
|---|---|
| photo of another tool | fusion error rises |
| photo from another stage of the same tool | fusion error rises |
| photo blanked | fusion error rises, and does not exceed sensors only by much |
| sensors silenced | reported |
| labels shuffled across training rows | no skill left against predicting the training mean |
| planted leak | the guard stops training |

## Final run

Code and models are frozen by hash, then `secondlook evaluate --final` is run once and logged in
`docs/EVALUATION.md`. Nonastreda is a second test of the method, retrained there with one tool left out
at a time, and its scores are never mixed with MATWI's.
