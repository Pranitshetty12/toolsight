# Model card

## What it is for

Decision support for one laboratory milling setup: given the sensors of the cuts so far and the photos taken
so far, estimate tool wear as a range and price three actions. It never controls a machine and never says a
tool is safe. It has not been used in a factory.

## Parts

| part | model | input |
|---|---|---|
| sensors | XGBoost, 220 small trees, each tool weighted equally | 284 features of force, vibration and sound, each as a change from the tool's own first three usable cuts |
| photo | ridge regression | frozen ResNet-18 stage 3 over the edge, background removed, plus OpenCV measurements in pixels |
| together (kept) | plain average; an older photo is moved on by how far the sensor estimate moved | the two estimates |
| ranges | quantiles of out-of-fold errors, by kind of photo | eight training tools in each fold |
| policy | expected cost of keep, look, change; one caution factor | the state table |

Tried and not kept: XGBoost late fusion, a gated network, weighted, quantile and asymmetric losses, DINOv2-small,
a reference photo. See DECISIONS.

## Measured

Mean absolute error in µm, 95% interval from resampling tools.

| | development, nine tools held out in turn, 5 seeds | final, five locked tools, opened once |
|---|---|---|
| cut number alone | 74.9 (51.2 to 101.9) | 96.6 (66.0 to 118.4) |
| sensors alone | 50.7 (36.3 to 67.9) | 72.0 (52.3 to 91.8) |
| photo alone | 61.4 (42.7 to 83.8) | 56.4 (39.6 to 75.1) |
| **average (kept)** | **50.0 (35.3 to 68.6)** | **62.8 (48.4 to 77.0)** |
| XGBoost late fusion | 47.7 (32.5 to 66.4) | 51.7 (29.1 to 73.5) |
| average minus sensors | -0.7 (-6.5 to 4.7) | -9.2 (-22.0 to 3.4) |
| average minus cut number | -24.9 (-38.9 to -9.9) | -33.8 (-55.6 to -5.1) |
| worn tools (≥ 200 µm), average | 75.8 (8 tools) | 122.6 (2 tools) |
| 90% range held the reading | 93% | **63%** |
| same, worn tools | 90% | 36% |

Cost per tool (assumed costs: photo 1, worn cut 4, useful cut thrown away 0.5):

| rule | development | final |
|---|---|---|
| sensor alarm | 13.0 | 16.9 |
| look policy | 24.0 | 27.0 |
| look policy without caution | 47.1 | 18.0 |
| photo every 10th cut | 21.1 | 30.2 |
| never look | 23.2 | 23.8 |
| always look | 57.8 | 101.6 |
| fixed cut number | 44.4 | 39.6 |

Warning target (85% recall at 70% precision within 10 cuts): **missed**. Development recall 0.84, precision
0.24 (0.14 to 0.37). On the final tools one tool crossed and the alarm caught almost none of its last ten cuts.

## Known failures

- **Ranges do not transfer.** 93% coverage in development fell to 63% on the locked tools. Nine tools are too few
  to say how wrong a tenth can be. Treat every range as too narrow on a new tool.
- **Worn tools are underestimated**, by 74 µm in development and 123 µm on the final tools.
- **Forecasts of remaining cuts** cover the truth only by being about 41 cuts wide. Not useful for planning.
- **Looking did not pay** at any swept cost against a tuned sensor alarm.
- **Patch maps failed** their sanity test after the background was removed, and are hidden.
- **Untuned**: default tree settings. Tuning would have helped (DECISIONS 28) and was checked too late to use.
- **Unfamiliar material**: trained on steel and tested on stainless, 41.7 µm (26.6 to 57.2); the other way, 58.8 µm (38.2 to
  83.6). CAN'T TELL is said for 22% and 14% of states.
- **Out-of-scope sets**: Set 1 (a different insert) triggers CAN'T TELL on 99% of states, Set 17 on 3%.

## Safety

Models are loaded from JSON and safetensors whose hash is their name. A new version must pass frozen checks, and
`secondlook rollback` goes back one version after checking it.
